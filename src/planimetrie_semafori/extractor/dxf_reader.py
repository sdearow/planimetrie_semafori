"""Apertura file DXF e orchestrazione estrazione entita' da tutti i layout."""

from __future__ import annotations

import logging
from pathlib import Path

import ezdxf

from planimetrie_semafori.extractor.text_extractor import extract_texts
from planimetrie_semafori.extractor.geometry_extractor import (
    extract_lines,
    extract_polylines,
    extract_circles,
    extract_arcs,
    extract_hatches,
)
from planimetrie_semafori.extractor.block_extractor import extract_block_inserts
from planimetrie_semafori.models.entities import DrawingEntities, LayoutEntities

logger = logging.getLogger(__name__)


def read_dxf(dxf_path: Path) -> DrawingEntities:
    """Legge un file DXF e restituisce tutte le entita' organizzate per layout.

    Args:
        dxf_path: Percorso del file DXF.

    Returns:
        DrawingEntities con tutte le entita' estratte.
    """
    dxf_path = Path(dxf_path)
    logger.info("Lettura DXF: %s", dxf_path)

    doc = ezdxf.readfile(str(dxf_path))

    # Estrai nomi dei layer
    layer_names = [layer.dxf.name for layer in doc.layers]
    logger.info("Layer trovati: %d - %s", len(layer_names), layer_names)

    drawing = DrawingEntities(
        source_file=str(dxf_path),
        layer_names=layer_names,
    )

    # Processa tutti i layout (model space + paper space)
    for layout_name in doc.layout_names():
        layout = doc.layout(layout_name)
        layout_entities = _extract_from_layout(layout, doc)
        drawing.layouts[layout_name] = layout_entities
        _log_layout_stats(layout_name, layout_entities)

    return drawing


def _extract_from_layout(layout, doc) -> LayoutEntities:
    """Estrae tutte le entita' da un singolo layout."""
    entities = LayoutEntities(layout_name=layout.name)

    entities.texts = extract_texts(layout)
    entities.lines = extract_lines(layout)
    entities.polylines = extract_polylines(layout)
    entities.circles = extract_circles(layout)
    entities.arcs = extract_arcs(layout)
    entities.hatches = extract_hatches(layout)
    entities.block_inserts = extract_block_inserts(layout)

    return entities


def _log_layout_stats(layout_name: str, entities: LayoutEntities) -> None:
    """Log statistiche delle entita' estratte da un layout."""
    stats = {
        "testi": len(entities.texts),
        "linee": len(entities.lines),
        "polilinee": len(entities.polylines),
        "cerchi": len(entities.circles),
        "archi": len(entities.arcs),
        "hatch": len(entities.hatches),
        "blocchi": len(entities.block_inserts),
    }
    total = sum(stats.values())
    logger.info(
        "Layout '%s': %d entita' totali - %s",
        layout_name,
        total,
        ", ".join(f"{k}={v}" for k, v in stats.items() if v > 0),
    )
