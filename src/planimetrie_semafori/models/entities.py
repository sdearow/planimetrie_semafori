"""Modelli dati per le entita' estratte dai file DXF."""

from __future__ import annotations

from pydantic import BaseModel


class Point2D(BaseModel):
    x: float
    y: float


class BoundingBox(BaseModel):
    min_point: Point2D
    max_point: Point2D

    @property
    def width(self) -> float:
        return self.max_point.x - self.min_point.x

    @property
    def height(self) -> float:
        return self.max_point.y - self.min_point.y

    @property
    def center(self) -> Point2D:
        return Point2D(
            x=(self.min_point.x + self.max_point.x) / 2,
            y=(self.min_point.y + self.max_point.y) / 2,
        )

    @property
    def aspect_ratio(self) -> float:
        if self.height == 0:
            return float("inf")
        return self.width / self.height


class ExtractedText(BaseModel):
    content: str
    insertion_point: Point2D
    height: float
    rotation: float = 0.0
    layer: str = ""
    style: str = ""
    bounding_box: BoundingBox | None = None


class LineSegment(BaseModel):
    start: Point2D
    end: Point2D
    layer: str = ""
    color: int | None = None

    @property
    def is_horizontal(self) -> bool:
        return abs(self.end.y - self.start.y) < abs(self.end.x - self.start.x) * 0.01 + 0.001

    @property
    def is_vertical(self) -> bool:
        return abs(self.end.x - self.start.x) < abs(self.end.y - self.start.y) * 0.01 + 0.001

    @property
    def length(self) -> float:
        return ((self.end.x - self.start.x) ** 2 + (self.end.y - self.start.y) ** 2) ** 0.5


class PolylineEntity(BaseModel):
    vertices: list[Point2D]
    closed: bool = False
    layer: str = ""
    color: int | None = None
    bounding_box: BoundingBox | None = None


class CircleEntity(BaseModel):
    center: Point2D
    radius: float
    layer: str = ""
    color: int | None = None


class ArcEntity(BaseModel):
    center: Point2D
    radius: float
    start_angle: float
    end_angle: float
    layer: str = ""
    color: int | None = None


class HatchEntity(BaseModel):
    pattern_name: str
    layer: str = ""
    color: int | None = None
    bounding_box: BoundingBox | None = None
    boundary_paths: list[list[Point2D]] = []


class BlockInsert(BaseModel):
    block_name: str
    insertion_point: Point2D
    x_scale: float = 1.0
    y_scale: float = 1.0
    rotation: float = 0.0
    layer: str = ""


class LayoutEntities(BaseModel):
    """Tutte le entita' estratte da un singolo layout."""
    layout_name: str
    texts: list[ExtractedText] = []
    lines: list[LineSegment] = []
    polylines: list[PolylineEntity] = []
    circles: list[CircleEntity] = []
    arcs: list[ArcEntity] = []
    hatches: list[HatchEntity] = []
    block_inserts: list[BlockInsert] = []


class DrawingEntities(BaseModel):
    """Tutte le entita' estratte da un file DXF, organizzate per layout."""
    source_file: str
    layouts: dict[str, LayoutEntities] = {}
    layer_names: list[str] = []
