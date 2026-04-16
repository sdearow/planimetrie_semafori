"""Estrazione tempi semaforici dal testo con regex e analisi spaziale.

Analizza i testi estratti dai DXF per trovare:
- Tempo di ciclo
- Numero e durata delle fasi
- Tempi di verde, giallo, tutto rosso
- Gruppi segnale (V1, V2, P1, ...)
- Informazioni dalle note
"""

from __future__ import annotations

import logging
import re

from planimetrie_semafori.config import (
    ALL_RED_PATTERNS,
    CYCLE_TIME_PATTERNS,
    GREEN_TIME_PATTERNS,
    PHASE_PATTERNS,
    SIGNAL_GROUP_PATTERN,
    YELLOW_TIME_PATTERNS,
)
from planimetrie_semafori.models.entities import ExtractedText, LayoutEntities
from planimetrie_semafori.models.signal_plan import Phase, SignalPlan

logger = logging.getLogger(__name__)


def parse_timing_from_texts(texts: list[str]) -> SignalPlan:
    """Analizza una lista di testi per estrarre informazioni sul piano semaforico.

    Args:
        texts: Lista di stringhe testuali estratte dal DXF.

    Returns:
        SignalPlan con i dati trovati (campi None se non trovati).
    """
    full_text = "\n".join(texts)

    cycle_time = _find_cycle_time(full_text)
    phases = _find_phases(texts)
    signal_groups = _find_signal_groups(full_text)
    all_red = _find_all_red_time(full_text)

    plan = SignalPlan(
        cycle_time=cycle_time,
        num_phases=len(phases) if phases else None,
        phases=phases,
        all_red_time=all_red,
    )

    logger.info(
        "Timing estratto (testo): ciclo=%s, fasi=%d, gruppi=%s, TR=%s",
        cycle_time,
        len(phases),
        signal_groups,
        all_red,
    )

    return plan


def parse_timing_spatial(layouts: dict[str, LayoutEntities]) -> SignalPlan:
    """Estrae tempi semaforici usando l'analisi spaziale dei testi.

    Cerca l'etichetta "CICLO" nel layer del diagramma e trova i valori
    numerici adiacenti. Ricostruisce la tabella degli intervalli.

    Args:
        layouts: Dizionario layout_name -> LayoutEntities.

    Returns:
        SignalPlan con i dati trovati.
    """
    cycle_time = None
    interval_durations = []
    interval_labels = []
    phases = []
    all_red = None
    notes_text = ""

    for layout_name, entities in layouts.items():
        diagram_texts = [
            t for t in entities.texts
            if "DIAGRAMMA" in t.layer.upper() or "FASATURA" in t.layer.upper()
        ]

        if not diagram_texts:
            continue

        # Trova etichetta CICLO
        ciclo_label = _find_label(diagram_texts, "CICLO")

        if ciclo_label:
            # Trova numeri sulla stessa riga Y a destra di CICLO
            cycle_time, interval_durations = _find_row_values(
                diagram_texts, ciclo_label, search_right=True
            )

        # Trova etichetta TEMPI
        tempi_label = _find_label(diagram_texts, "TEMPI")
        if tempi_label and not interval_durations:
            _, interval_durations = _find_row_values(
                diagram_texts, tempi_label, search_right=True
            )

        # Trova etichette INTERVALLI per i numeri di colonna
        intervalli_label = _find_label(diagram_texts, "INTERVALLI")
        if intervalli_label:
            _, interval_labels_raw = _find_row_values(
                diagram_texts, intervalli_label, search_right=False, search_below=True
            )

        # Cerca fasi
        for t in diagram_texts:
            phase_match = re.match(r"FASE\s+(\d+\w*)", t.content.strip(), re.IGNORECASE)
            if phase_match:
                phase_label = phase_match.group(1)
                phase_id_match = re.match(r"(\d+)", phase_label)
                if phase_id_match:
                    pid = int(phase_id_match.group(1))
                    if not any(p.id == pid for p in phases):
                        phases.append(Phase(
                            id=pid,
                            name=f"Fase {phase_label}",
                            duration=0,
                        ))

        # Cerca note
        for t in diagram_texts:
            if t.content.strip().lower().startswith("note"):
                notes_text = t.content.strip()

        # Cerca ciclo nelle note
        if not cycle_time and notes_text:
            cycle_time = _find_cycle_time(notes_text)

    phases.sort(key=lambda p: p.id)

    # Se abbiamo intervalli, il ciclo e' la somma
    if not cycle_time and interval_durations:
        cycle_time = sum(interval_durations)

    plan = SignalPlan(
        cycle_time=cycle_time,
        num_phases=len(phases) if phases else None,
        phases=phases,
        all_red_time=all_red,
    )

    logger.info(
        "Timing estratto (spaziale): ciclo=%s, intervalli=%s, fasi=%d",
        cycle_time,
        interval_durations,
        len(phases),
    )

    return plan


def _find_label(texts: list[ExtractedText], keyword: str) -> ExtractedText | None:
    """Trova un'etichetta testuale contenente il keyword."""
    for t in texts:
        if t.content.strip().upper() == keyword.upper():
            return t
    for t in texts:
        if keyword.upper() in t.content.strip().upper():
            return t
    return None


def _find_row_values(
    texts: list[ExtractedText],
    label: ExtractedText,
    search_right: bool = True,
    search_below: bool = False,
    y_tolerance: float = 3.0,
    max_distance: float = 60.0,
) -> tuple[float | None, list[float]]:
    """Trova valori numerici sulla stessa riga o sotto un'etichetta.

    Returns:
        (valore_piu_grande, lista_tutti_valori) - il valore piu' grande
        e' candidato per il ciclo.
    """
    values_with_pos = []

    for t in texts:
        content = t.content.strip()
        # Rimuovi apici/secondi (44'', 83", etc.)
        content = content.rstrip("'\"'' ")
        try:
            val = float(content)
        except ValueError:
            continue

        dx = t.insertion_point.x - label.insertion_point.x
        dy = t.insertion_point.y - label.insertion_point.y

        # Check direction
        if search_right and dx <= 0:
            continue
        if search_below and dy >= 0:
            continue

        # Check alignment
        if search_right and abs(dy) > y_tolerance:
            continue
        if search_below and abs(dx) > y_tolerance:
            continue

        dist = (dx**2 + dy**2) ** 0.5
        if dist > max_distance:
            continue

        values_with_pos.append((val, dist, t.insertion_point.x))

    if not values_with_pos:
        return None, []

    # Sort by X position (left to right)
    values_with_pos.sort(key=lambda v: v[2])
    values = [v[0] for v in values_with_pos]

    # Il valore piu' grande potrebbe essere il ciclo, oppure l'ultimo
    max_val = max(values) if values else None

    return max_val, values


def _find_cycle_time(text: str) -> float | None:
    """Cerca il tempo di ciclo nel testo con regex."""
    # Pattern aggiuntivo: "Ciclo 100" senza separatore
    all_patterns = CYCLE_TIME_PATTERNS + [
        r"[Cc]iclo\s+(\d+)",  # "Ciclo 100" senza = o :
    ]

    for pattern in all_patterns:
        match = re.search(pattern, text)
        if match:
            try:
                value = float(match.group(1))
                if value > 10:  # Ciclo < 10s non ha senso
                    logger.debug("Tempo ciclo trovato: %s (pattern: %s)", value, pattern)
                    return value
            except (ValueError, IndexError):
                continue
    return None


def _find_phases(texts: list[str]) -> list[Phase]:
    """Cerca le fasi nel testo."""
    phases = []
    seen_ids = set()

    for text in texts:
        for pattern in PHASE_PATTERNS:
            for match in re.finditer(pattern, text):
                try:
                    phase_str = match.group(1)
                    phase_id = int(re.match(r"(\d+)", phase_str).group(1))
                    if phase_id in seen_ids:
                        continue
                    seen_ids.add(phase_id)

                    duration = None
                    if match.lastindex and match.lastindex >= 2:
                        try:
                            duration = float(match.group(2))
                        except (ValueError, IndexError):
                            pass

                    phases.append(Phase(
                        id=phase_id,
                        duration=duration or 0,
                        name=f"Fase {phase_str}",
                    ))
                except (ValueError, IndexError, AttributeError):
                    continue

    phases.sort(key=lambda p: p.id)
    return phases


def _find_signal_groups(text: str) -> list[str]:
    """Trova i gruppi segnale (V1, V2, P1, P2, ...) nel testo."""
    groups = set()
    for match in re.finditer(SIGNAL_GROUP_PATTERN, text):
        groups.add(match.group(1).upper())
    return sorted(groups)


def _find_all_red_time(text: str) -> float | None:
    """Cerca il tempo di tutto rosso nel testo."""
    for pattern in ALL_RED_PATTERNS:
        match = re.search(pattern, text)
        if match:
            try:
                return float(match.group(1))
            except (ValueError, IndexError):
                continue
    return None
