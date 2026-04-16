"""Raggruppamento spaziale di entita' per prossimita'.

Usato per identificare regioni del disegno (planimetria, diagramma fasi, legenda).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from planimetrie_semafori.models.entities import (
    BoundingBox,
    HatchEntity,
    LayoutEntities,
    Point2D,
)

logger = logging.getLogger(__name__)


@dataclass
class SpatialRegion:
    """Una regione spaziale del disegno contenente entita' raggruppate."""
    bbox: BoundingBox
    hatch_count: int = 0
    text_count: int = 0
    line_count: int = 0
    has_time_axis: bool = False
    has_signal_labels: bool = False


def find_phase_diagram_region(entities: LayoutEntities) -> BoundingBox | None:
    """Identifica la regione del disegno contenente il diagramma delle fasi.

    Euristica: cerca la zona con la maggiore concentrazione di HATCH
    rettangolari orizzontali (le barre del diagramma).
    """
    if not entities.hatches:
        return None

    # Filtra hatch con bounding box orizzontale (barre)
    bar_hatches = []
    for h in entities.hatches:
        if h.bounding_box and h.bounding_box.aspect_ratio > 1.5:
            bar_hatches.append(h)

    if len(bar_hatches) < 3:
        return None

    # Calcola il bounding box complessivo dei bar hatches
    all_x = []
    all_y = []
    for h in bar_hatches:
        bb = h.bounding_box
        all_x.extend([bb.min_point.x, bb.max_point.x])
        all_y.extend([bb.min_point.y, bb.max_point.y])

    region_bbox = BoundingBox(
        min_point=Point2D(x=min(all_x), y=min(all_y)),
        max_point=Point2D(x=max(all_x), y=max(all_y)),
    )

    logger.info(
        "Regione diagramma fasi trovata: %d hatch, bbox=(%s,%s)-(%s,%s)",
        len(bar_hatches),
        f"{region_bbox.min_point.x:.1f}",
        f"{region_bbox.min_point.y:.1f}",
        f"{region_bbox.max_point.x:.1f}",
        f"{region_bbox.max_point.y:.1f}",
    )

    return region_bbox


def find_legend_region(
    entities: LayoutEntities,
    diagram_bbox: BoundingBox | None = None,
) -> list[tuple[HatchEntity, str]]:
    """Cerca la legenda associando piccoli hatch rettangolari a testi vicini.

    La legenda contiene piccoli rettangoli campiti con testo a fianco
    che ne descrive il significato (es. "VERDE", "GIALLO", "ROSSO").

    Returns:
        Lista di tuple (hatch, testo_associato).
    """
    if not entities.hatches or not entities.texts:
        return []

    legend_pairs = []

    # Cerca hatch piccoli (potenziali campioni legenda)
    small_hatches = []
    for h in entities.hatches:
        if h.bounding_box:
            area = h.bounding_box.width * h.bounding_box.height
            # I campioni della legenda sono piccoli rettangoli
            if 0.1 < area < 500 and h.bounding_box.aspect_ratio < 5:
                small_hatches.append(h)

    for hatch in small_hatches:
        if not hatch.bounding_box:
            continue

        hatch_center = hatch.bounding_box.center

        # Cerca testo vicino a destra o sotto
        best_text = None
        best_dist = float("inf")

        for text in entities.texts:
            dx = text.insertion_point.x - hatch_center.x
            dy = text.insertion_point.y - hatch_center.y
            dist = (dx**2 + dy**2) ** 0.5

            # Il testo deve essere vicino e preferibilmente a destra
            if dist < best_dist and dist < 50:
                best_dist = dist
                best_text = text.content

        if best_text:
            legend_pairs.append((hatch, best_text))
            logger.debug(
                "Legenda: pattern='%s' -> '%s' (dist=%.1f)",
                hatch.pattern_name,
                best_text,
                best_dist,
            )

    return legend_pairs
