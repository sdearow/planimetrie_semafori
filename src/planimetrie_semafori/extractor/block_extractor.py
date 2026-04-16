"""Estrazione e gestione blocchi (INSERT) dai layout DXF."""

from __future__ import annotations

import logging

from planimetrie_semafori.models.entities import BlockInsert, Point2D

logger = logging.getLogger(__name__)


def extract_block_inserts(layout) -> list[BlockInsert]:
    """Estrae tutte le INSERT (riferimenti a blocchi) da un layout."""
    inserts = []
    for entity in layout.query("INSERT"):
        try:
            insert_point = entity.dxf.insert
            inserts.append(BlockInsert(
                block_name=entity.dxf.name,
                insertion_point=Point2D(x=insert_point[0], y=insert_point[1]),
                x_scale=entity.dxf.get("xscale", 1.0),
                y_scale=entity.dxf.get("yscale", 1.0),
                rotation=entity.dxf.get("rotation", 0.0),
                layer=entity.dxf.get("layer", ""),
            ))
        except Exception as e:
            logger.debug("Errore estrazione INSERT: %s", e)

    logger.debug("Estratti %d blocchi dal layout '%s'", len(inserts), layout.name)
    return inserts


def explode_blocks(layout, doc) -> list:
    """Esplode tutti i blocchi in un layout, restituendo le entita' primitive.

    Usa virtual_entities() di ezdxf per ottenere le entita' contenute
    nei blocchi come se fossero esplosi, con le coordinate trasformate
    nello spazio del layout.

    Returns:
        Lista di entita' ezdxf (primitive) risultanti dall'esplosione.
    """
    exploded = []
    for entity in layout.query("INSERT"):
        try:
            for virtual in entity.virtual_entities():
                exploded.append(virtual)
        except Exception as e:
            logger.debug("Errore esplosione blocco '%s': %s", entity.dxf.name, e)

    logger.debug("Esplose %d entita' dai blocchi nel layout '%s'", len(exploded), layout.name)
    return exploded
