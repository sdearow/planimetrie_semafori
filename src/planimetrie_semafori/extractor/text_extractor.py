"""Estrazione entita' TEXT e MTEXT dai layout DXF."""

from __future__ import annotations

import logging

from planimetrie_semafori.models.entities import BoundingBox, ExtractedText, Point2D

logger = logging.getLogger(__name__)


def extract_texts(layout) -> list[ExtractedText]:
    """Estrae tutte le entita' TEXT e MTEXT da un layout.

    Args:
        layout: Layout ezdxf (modelspace o paperspace).

    Returns:
        Lista di ExtractedText con contenuto, posizione, altezza, layer.
    """
    texts = []

    for entity in layout:
        dxftype = entity.dxftype()

        if dxftype == "TEXT":
            text = _extract_text_entity(entity)
            if text:
                texts.append(text)
        elif dxftype == "MTEXT":
            text = _extract_mtext_entity(entity)
            if text:
                texts.append(text)

    logger.debug("Estratti %d testi dal layout '%s'", len(texts), layout.name)
    return texts


def _extract_text_entity(entity) -> ExtractedText | None:
    """Estrae dati da un'entita' TEXT."""
    content = entity.dxf.text.strip()
    if not content:
        return None

    insert = entity.dxf.get("insert", (0, 0, 0))
    return ExtractedText(
        content=content,
        insertion_point=Point2D(x=insert[0], y=insert[1]),
        height=entity.dxf.get("height", 0),
        rotation=entity.dxf.get("rotation", 0),
        layer=entity.dxf.get("layer", ""),
        style=entity.dxf.get("style", ""),
    )


def _extract_mtext_entity(entity) -> ExtractedText | None:
    """Estrae dati da un'entita' MTEXT.

    MTEXT puo' contenere codici di formattazione che vengono
    rimossi tramite .plain_text().
    """
    content = entity.plain_text().strip()
    if not content:
        return None

    insert = entity.dxf.get("insert", (0, 0, 0))
    return ExtractedText(
        content=content,
        insertion_point=Point2D(x=insert[0], y=insert[1]),
        height=entity.dxf.get("char_height", 0),
        rotation=entity.dxf.get("rotation", 0),
        layer=entity.dxf.get("layer", ""),
        style=entity.dxf.get("style", ""),
    )


def get_all_text_contents(drawing_entities) -> list[str]:
    """Estrae tutti i contenuti testuali da un DrawingEntities.

    Utile per l'analisi testuale aggregata.
    """
    all_texts = []
    for layout in drawing_entities.layouts.values():
        for text in layout.texts:
            all_texts.append(text.content)
    return all_texts
