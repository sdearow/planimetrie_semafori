"""Rilevamento e interpretazione dei diagrammi delle fasi semaforiche.

Il diagramma delle fasi e' composto da barre orizzontali con campiture
(hatch pattern) diverse che indicano lo stato del segnale (verde, giallo,
rosso, tutto rosso). Una legenda associa ogni campitura al suo significato.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict

from planimetrie_semafori.config import BAR_MIN_ASPECT_RATIO, ROW_GROUPING_TOLERANCE
from planimetrie_semafori.models.entities import (
    BoundingBox,
    ExtractedText,
    HatchEntity,
    LayoutEntities,
    Point2D,
)
from planimetrie_semafori.models.signal_plan import (
    Phase,
    PhaseInterval,
    SignalGroup,
    SignalPlan,
    SignalState,
)
from planimetrie_semafori.analyzer.spatial_cluster import (
    find_legend_region,
    find_phase_diagram_region,
)

logger = logging.getLogger(__name__)

# Mapping parole chiave legenda -> stato semaforico
LEGEND_KEYWORDS = {
    SignalState.GREEN: ["verde", "green", "v"],
    SignalState.YELLOW: ["giallo", "amber", "yellow", "g"],
    SignalState.RED: ["rosso", "red", "r"],
    SignalState.ALL_RED: ["tutto rosso", "all red", "tr", "tutto_rosso", "t.r."],
    SignalState.FLASHING_YELLOW: ["lampeggiante", "flashing", "giallo lamp", "gl"],
}


def analyze_phase_diagram(entities: LayoutEntities) -> SignalPlan | None:
    """Analizza il diagramma delle fasi da un layout.

    Args:
        entities: Entita' estratte da un layout.

    Returns:
        SignalPlan se il diagramma e' stato interpretato, None altrimenti.
    """
    # 1. Trova la regione del diagramma
    diagram_bbox = find_phase_diagram_region(entities)
    if not diagram_bbox:
        logger.info("Nessun diagramma fasi rilevato")
        return None

    # 2. Costruisci la mappa campiture -> stati dalla legenda
    hatch_to_state = _build_legend_map(entities, diagram_bbox)

    # 3. Filtra le barre del diagramma
    bars = _find_diagram_bars(entities.hatches, diagram_bbox)
    if not bars:
        logger.warning("Nessuna barra trovata nel diagramma")
        return None

    # 4. Trova l'asse temporale
    time_scale = _find_time_axis(entities.texts, diagram_bbox)

    # 5. Raggruppa le barre per riga (= gruppo segnale)
    row_groups = _group_bars_by_row(bars)

    # 6. Associa etichette ai gruppi
    signal_groups = []
    for row_y, row_bars in sorted(row_groups.items(), reverse=True):
        label = _find_row_label(entities.texts, row_y, row_bars, diagram_bbox)
        intervals = _bars_to_intervals(row_bars, time_scale, hatch_to_state)

        sg = SignalGroup(
            id=label or f"SG_{len(signal_groups) + 1}",
            intervals=intervals,
        )
        signal_groups.append(sg)

    # 7. Calcola tempo ciclo dall'asse temporale o dalle barre
    cycle_time = None
    if time_scale:
        cycle_time = time_scale.get("max_time")
    if not cycle_time and signal_groups:
        # Stima dal gruppo con la durata massima
        max_dur = max(sg.total_duration for sg in signal_groups)
        if max_dur > 0:
            cycle_time = max_dur

    # 8. Deriva le fasi dai cambio-stato
    phases = _derive_phases(signal_groups, cycle_time)

    plan = SignalPlan(
        cycle_time=cycle_time,
        num_phases=len(phases),
        phases=phases,
        signal_groups=signal_groups,
    )

    logger.info(
        "Diagramma fasi analizzato: ciclo=%.0f, %d gruppi, %d fasi",
        cycle_time or 0,
        len(signal_groups),
        len(phases),
    )

    return plan


def _build_legend_map(
    entities: LayoutEntities,
    diagram_bbox: BoundingBox,
) -> dict[str, SignalState]:
    """Costruisce la mappa pattern_name -> SignalState dalla legenda."""
    legend_pairs = find_legend_region(entities, diagram_bbox)
    mapping = {}

    for hatch, text in legend_pairs:
        state = _text_to_signal_state(text)
        if state:
            mapping[hatch.pattern_name] = state
            logger.info("Legenda: '%s' -> %s (testo: '%s')", hatch.pattern_name, state.value, text)

    if not mapping:
        logger.warning(
            "Legenda non trovata o non interpretabile. "
            "Si usera' il nome del pattern come fallback."
        )

    return mapping


def _text_to_signal_state(text: str) -> SignalState | None:
    """Converte un testo della legenda in SignalState."""
    text_lower = text.lower().strip()

    for state, keywords in LEGEND_KEYWORDS.items():
        for kw in keywords:
            if kw in text_lower:
                return state

    return None


def _find_diagram_bars(
    hatches: list[HatchEntity],
    diagram_bbox: BoundingBox,
) -> list[HatchEntity]:
    """Filtra gli hatch che sono barre del diagramma."""
    bars = []
    for h in hatches:
        if not h.bounding_box:
            continue

        # Deve essere dentro la regione del diagramma (con margine)
        margin = 5.0
        hc = h.bounding_box.center
        if not (
            diagram_bbox.min_point.x - margin <= hc.x <= diagram_bbox.max_point.x + margin
            and diagram_bbox.min_point.y - margin <= hc.y <= diagram_bbox.max_point.y + margin
        ):
            continue

        # Deve essere una barra orizzontale
        if h.bounding_box.aspect_ratio >= BAR_MIN_ASPECT_RATIO:
            bars.append(h)

    logger.debug("Barre diagramma trovate: %d", len(bars))
    return bars


def _find_time_axis(
    texts: list[ExtractedText],
    diagram_bbox: BoundingBox,
) -> dict | None:
    """Cerca l'asse temporale (numeri equidistanti sopra o sotto le barre).

    Returns:
        Dizionario con chiavi: x_min, x_max, min_time, max_time, scale
        dove scale = secondi/unita_disegno.
    """
    # Cerca testi numerici nella zona del diagramma
    number_texts = []
    for t in texts:
        # Il testo deve essere un numero
        stripped = t.content.strip().replace(",", ".")
        try:
            value = float(stripped)
        except ValueError:
            continue

        # Deve essere vicino al diagramma (sopra o sotto)
        if (
            diagram_bbox.min_point.x - 10 <= t.insertion_point.x <= diagram_bbox.max_point.x + 10
        ):
            number_texts.append((t, value))

    if len(number_texts) < 2:
        return None

    # Ordina per posizione X
    number_texts.sort(key=lambda tv: tv[0].insertion_point.x)

    # Verifica che i numeri siano crescenti (asse temporale)
    values = [v for _, v in number_texts]
    if not all(values[i] <= values[i + 1] for i in range(len(values) - 1)):
        # Prova a filtrare outlier
        return None

    x_min = number_texts[0][0].insertion_point.x
    x_max = number_texts[-1][0].insertion_point.x
    min_time = values[0]
    max_time = values[-1]

    if x_max - x_min < 1 or max_time - min_time < 1:
        return None

    scale = (max_time - min_time) / (x_max - x_min)

    result = {
        "x_min": x_min,
        "x_max": x_max,
        "min_time": min_time,
        "max_time": max_time,
        "scale": scale,
    }

    logger.info(
        "Asse temporale: %.0f-%.0f s, scala=%.4f s/u",
        min_time,
        max_time,
        scale,
    )

    return result


def _group_bars_by_row(
    bars: list[HatchEntity],
    tolerance: float = ROW_GROUPING_TOLERANCE,
) -> dict[float, list[HatchEntity]]:
    """Raggruppa le barre per coordinata Y (= riga del diagramma)."""
    if not bars:
        return {}

    # Ordina per Y del centro
    sorted_bars = sorted(bars, key=lambda h: h.bounding_box.center.y, reverse=True)

    groups: dict[float, list[HatchEntity]] = {}
    for bar in sorted_bars:
        center_y = bar.bounding_box.center.y

        # Cerca un gruppo esistente con Y simile
        matched = False
        for group_y in list(groups.keys()):
            if abs(center_y - group_y) <= tolerance:
                groups[group_y].append(bar)
                matched = True
                break

        if not matched:
            groups[center_y] = [bar]

    logger.debug("Righe diagramma: %d", len(groups))
    return groups


def _find_row_label(
    texts: list[ExtractedText],
    row_y: float,
    row_bars: list[HatchEntity],
    diagram_bbox: BoundingBox,
) -> str | None:
    """Trova l'etichetta (V1, P2, ...) associata a una riga del diagramma."""
    if not row_bars:
        return None

    # Cerca testo a sinistra delle barre, alla stessa altezza Y
    min_x = min(h.bounding_box.min_point.x for h in row_bars)

    best_label = None
    best_dist = float("inf")

    pattern = re.compile(r"^[VvPp]\d+$")

    for t in texts:
        # Deve essere a sinistra delle barre
        if t.insertion_point.x >= min_x:
            continue

        # Deve essere alla stessa altezza
        dy = abs(t.insertion_point.y - row_y)
        dx = min_x - t.insertion_point.x

        if dy < 3 and dx < 50:
            dist = (dx**2 + dy**2) ** 0.5
            if dist < best_dist:
                # Preferisci pattern V1/P1
                if pattern.match(t.content.strip()):
                    best_dist = dist
                    best_label = t.content.strip().upper()
                elif best_label is None:
                    best_dist = dist
                    best_label = t.content.strip()

    return best_label


def _bars_to_intervals(
    bars: list[HatchEntity],
    time_scale: dict | None,
    hatch_to_state: dict[str, SignalState],
) -> list[PhaseInterval]:
    """Converte le barre di una riga in intervalli temporali."""
    if not bars:
        return []

    # Ordina per posizione X
    sorted_bars = sorted(bars, key=lambda h: h.bounding_box.min_point.x)

    intervals = []
    for bar in sorted_bars:
        bb = bar.bounding_box

        if time_scale:
            start = time_scale["min_time"] + (bb.min_point.x - time_scale["x_min"]) * time_scale["scale"]
            end = time_scale["min_time"] + (bb.max_point.x - time_scale["x_min"]) * time_scale["scale"]
        else:
            start = bb.min_point.x
            end = bb.max_point.x

        # Determina lo stato dal pattern
        state = hatch_to_state.get(bar.pattern_name, SignalState.UNKNOWN)

        intervals.append(PhaseInterval(
            state=state,
            start_second=round(start, 1),
            end_second=round(end, 1),
        ))

    return intervals


def _derive_phases(
    signal_groups: list[SignalGroup],
    cycle_time: float | None,
) -> list[Phase]:
    """Deriva le fasi dai punti di transizione dei gruppi segnale."""
    if not signal_groups:
        return []

    # Raccogli tutti i tempi di transizione
    boundaries = set()
    for sg in signal_groups:
        for interval in sg.intervals:
            boundaries.add(interval.start_second)
            boundaries.add(interval.end_second)

    if not boundaries:
        return []

    sorted_bounds = sorted(boundaries)
    phases = []
    for i in range(len(sorted_bounds) - 1):
        duration = sorted_bounds[i + 1] - sorted_bounds[i]
        if duration > 0.1:  # Ignora micro-intervalli
            phases.append(Phase(
                id=len(phases) + 1,
                duration=round(duration, 1),
            ))

    return phases
