"""Classificazione delle entita' per nome layer."""

from __future__ import annotations

import logging

from planimetrie_semafori.config import LAYER_PATTERNS

logger = logging.getLogger(__name__)


def classify_layer(
    layer_name: str,
    patterns: dict[str, list[str]] | None = None,
) -> str | None:
    """Classifica un nome layer in una categoria semantica.

    Args:
        layer_name: Nome del layer DXF.
        patterns: Dizionario {categoria: [pattern_substrings]}.

    Returns:
        Nome della categoria o None se non classificabile.
    """
    if patterns is None:
        patterns = LAYER_PATTERNS

    upper = layer_name.upper()

    for category, substrings in patterns.items():
        for sub in substrings:
            if sub.upper() in upper:
                return category

    return None


def classify_layers(
    layer_names: list[str],
    patterns: dict[str, list[str]] | None = None,
) -> dict[str, str]:
    """Classifica tutti i layer di un disegno.

    Returns:
        Dizionario {layer_name: categoria}.
    """
    classified = {}
    for name in layer_names:
        cat = classify_layer(name, patterns)
        if cat:
            classified[name] = cat

    logger.info(
        "Layer classificati: %d/%d - %s",
        len(classified),
        len(layer_names),
        classified,
    )
    return classified


def filter_entities_by_category(layout_entities, category: str, layer_classification: dict[str, str]):
    """Filtra le entita' di un layout per categoria layer.

    Returns:
        Un nuovo LayoutEntities contenente solo le entita' nei layer della categoria.
    """
    from planimetrie_semafori.models.entities import LayoutEntities

    target_layers = {name for name, cat in layer_classification.items() if cat == category}

    return LayoutEntities(
        layout_name=layout_entities.layout_name,
        texts=[t for t in layout_entities.texts if t.layer in target_layers],
        lines=[l for l in layout_entities.lines if l.layer in target_layers],
        polylines=[p for p in layout_entities.polylines if p.layer in target_layers],
        circles=[c for c in layout_entities.circles if c.layer in target_layers],
        arcs=[a for a in layout_entities.arcs if a.layer in target_layers],
        hatches=[h for h in layout_entities.hatches if h.layer in target_layers],
        block_inserts=[b for b in layout_entities.block_inserts if b.layer in target_layers],
    )
