"""Ricostruzione tabelle da griglie di linee e testo nei file DXF.

Le planimetrie semaforiche spesso contengono tabelle con tempi
delle fasi costruite da linee orizzontali/verticali + entita' testo.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from planimetrie_semafori.models.entities import (
    ExtractedText,
    LineSegment,
    LayoutEntities,
)
from planimetrie_semafori.config import SPATIAL_TOLERANCE

logger = logging.getLogger(__name__)


@dataclass
class TableCell:
    row: int
    col: int
    text: str
    x_min: float
    x_max: float
    y_min: float
    y_max: float


@dataclass
class ExtractedTable:
    cells: list[TableCell]
    num_rows: int
    num_cols: int

    def to_grid(self) -> list[list[str]]:
        """Converte in griglia 2D di stringhe."""
        grid = [["" for _ in range(self.num_cols)] for _ in range(self.num_rows)]
        for cell in self.cells:
            if 0 <= cell.row < self.num_rows and 0 <= cell.col < self.num_cols:
                grid[cell.row][cell.col] = cell.text
        return grid


def extract_tables(
    entities: LayoutEntities,
    tolerance: float = SPATIAL_TOLERANCE,
) -> list[ExtractedTable]:
    """Cerca e ricostruisce tabelle da linee e testo.

    Algoritmo:
    1. Filtra linee orizzontali e verticali
    2. Raggruppa per coordinate per trovare griglie
    3. Identifica celle dalla intersezione delle linee
    4. Assegna testi alle celle per contenimento spaziale
    """
    h_lines = [l for l in entities.lines if l.is_horizontal]
    v_lines = [l for l in entities.lines if l.is_vertical]

    if len(h_lines) < 2 or len(v_lines) < 2:
        return []

    # Trova coordinate Y uniche delle linee orizzontali
    y_coords = _cluster_values([l.start.y for l in h_lines], tolerance)
    # Trova coordinate X uniche delle linee verticali
    x_coords = _cluster_values([l.start.x for l in v_lines], tolerance)

    if len(y_coords) < 2 or len(x_coords) < 2:
        return []

    y_coords.sort(reverse=True)  # dall'alto al basso
    x_coords.sort()

    # Costruisci celle
    cells = []
    for row_idx in range(len(y_coords) - 1):
        for col_idx in range(len(x_coords) - 1):
            y_max = y_coords[row_idx]
            y_min = y_coords[row_idx + 1]
            x_min = x_coords[col_idx]
            x_max = x_coords[col_idx + 1]

            # Trova testi contenuti in questa cella
            cell_texts = []
            for text in entities.texts:
                tx = text.insertion_point.x
                ty = text.insertion_point.y
                if x_min - tolerance <= tx <= x_max + tolerance and \
                   y_min - tolerance <= ty <= y_max + tolerance:
                    cell_texts.append(text.content)

            cells.append(TableCell(
                row=row_idx,
                col=col_idx,
                text=" ".join(cell_texts),
                x_min=x_min,
                x_max=x_max,
                y_min=y_min,
                y_max=y_max,
            ))

    if not cells:
        return []

    table = ExtractedTable(
        cells=[c for c in cells if c.text],
        num_rows=len(y_coords) - 1,
        num_cols=len(x_coords) - 1,
    )

    logger.info(
        "Tabella trovata: %dx%d con %d celle non vuote",
        table.num_rows,
        table.num_cols,
        len(table.cells),
    )

    return [table] if table.cells else []


def _cluster_values(values: list[float], tolerance: float) -> list[float]:
    """Raggruppa valori numerici vicini, restituendo il valore medio di ogni cluster."""
    if not values:
        return []

    sorted_vals = sorted(set(values))
    clusters = [[sorted_vals[0]]]

    for v in sorted_vals[1:]:
        if v - clusters[-1][-1] <= tolerance:
            clusters[-1].append(v)
        else:
            clusters.append([v])

    return [sum(c) / len(c) for c in clusters]
