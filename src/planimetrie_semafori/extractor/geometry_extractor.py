"""Estrazione entita' geometriche dai layout DXF.

Gestisce LINE, LWPOLYLINE, POLYLINE, CIRCLE, ARC, HATCH.
"""

from __future__ import annotations

import logging

from planimetrie_semafori.models.entities import (
    ArcEntity,
    BoundingBox,
    CircleEntity,
    HatchEntity,
    LineSegment,
    Point2D,
    PolylineEntity,
)

logger = logging.getLogger(__name__)


def extract_lines(layout) -> list[LineSegment]:
    """Estrae entita' LINE dal layout."""
    lines = []
    for entity in layout.query("LINE"):
        start = entity.dxf.start
        end = entity.dxf.end
        lines.append(LineSegment(
            start=Point2D(x=start[0], y=start[1]),
            end=Point2D(x=end[0], y=end[1]),
            layer=entity.dxf.get("layer", ""),
            color=entity.dxf.get("color", None),
        ))
    return lines


def extract_polylines(layout) -> list[PolylineEntity]:
    """Estrae entita' LWPOLYLINE e POLYLINE dal layout."""
    polylines = []

    for entity in layout:
        dxftype = entity.dxftype()

        if dxftype == "LWPOLYLINE":
            poly = _extract_lwpolyline(entity)
            if poly:
                polylines.append(poly)
        elif dxftype == "POLYLINE":
            poly = _extract_polyline(entity)
            if poly:
                polylines.append(poly)

    return polylines


def _extract_lwpolyline(entity) -> PolylineEntity | None:
    """Estrae dati da LWPOLYLINE."""
    try:
        points = list(entity.get_points(format="xy"))
    except Exception:
        return None

    if len(points) < 2:
        return None

    vertices = [Point2D(x=p[0], y=p[1]) for p in points]
    bbox = _compute_bbox(vertices)

    return PolylineEntity(
        vertices=vertices,
        closed=entity.closed,
        layer=entity.dxf.get("layer", ""),
        color=entity.dxf.get("color", None),
        bounding_box=bbox,
    )


def _extract_polyline(entity) -> PolylineEntity | None:
    """Estrae dati da POLYLINE (vecchio formato)."""
    try:
        points = [(v.dxf.location[0], v.dxf.location[1]) for v in entity.vertices]
    except Exception:
        return None

    if len(points) < 2:
        return None

    vertices = [Point2D(x=p[0], y=p[1]) for p in points]
    bbox = _compute_bbox(vertices)

    return PolylineEntity(
        vertices=vertices,
        closed=entity.is_closed,
        layer=entity.dxf.get("layer", ""),
        color=entity.dxf.get("color", None),
        bounding_box=bbox,
    )


def extract_circles(layout) -> list[CircleEntity]:
    """Estrae entita' CIRCLE dal layout."""
    circles = []
    for entity in layout.query("CIRCLE"):
        center = entity.dxf.center
        circles.append(CircleEntity(
            center=Point2D(x=center[0], y=center[1]),
            radius=entity.dxf.radius,
            layer=entity.dxf.get("layer", ""),
            color=entity.dxf.get("color", None),
        ))
    return circles


def extract_arcs(layout) -> list[ArcEntity]:
    """Estrae entita' ARC dal layout."""
    arcs = []
    for entity in layout.query("ARC"):
        center = entity.dxf.center
        arcs.append(ArcEntity(
            center=Point2D(x=center[0], y=center[1]),
            radius=entity.dxf.radius,
            start_angle=entity.dxf.start_angle,
            end_angle=entity.dxf.end_angle,
            layer=entity.dxf.get("layer", ""),
            color=entity.dxf.get("color", None),
        ))
    return arcs


def extract_hatches(layout) -> list[HatchEntity]:
    """Estrae entita' HATCH dal layout.

    Gli HATCH sono fondamentali per i diagrammi delle fasi:
    le campiture diverse indicano verde/giallo/rosso.
    """
    hatches = []
    for entity in layout.query("HATCH"):
        hatch = _extract_hatch(entity)
        if hatch:
            hatches.append(hatch)
    return hatches


def _extract_hatch(entity) -> HatchEntity | None:
    """Estrae dati da un'entita' HATCH."""
    try:
        pattern_name = entity.dxf.get("pattern_name", "SOLID")
    except Exception:
        pattern_name = "SOLID"

    boundary_paths = []
    bbox_points = []

    try:
        for path in entity.paths:
            path_points = []
            if hasattr(path, "vertices"):
                # PolylinePath
                for v in path.vertices:
                    pt = Point2D(x=v[0], y=v[1])
                    path_points.append(pt)
                    bbox_points.append(pt)
            elif hasattr(path, "edges"):
                # EdgePath
                for edge in path.edges:
                    if hasattr(edge, "start"):
                        pt = Point2D(x=edge.start[0], y=edge.start[1])
                        path_points.append(pt)
                        bbox_points.append(pt)
                    if hasattr(edge, "end"):
                        pt = Point2D(x=edge.end[0], y=edge.end[1])
                        path_points.append(pt)
                        bbox_points.append(pt)
            if path_points:
                boundary_paths.append(path_points)
    except Exception as e:
        logger.debug("Errore estrazione boundary HATCH: %s", e)

    bbox = _compute_bbox(bbox_points) if bbox_points else None

    return HatchEntity(
        pattern_name=pattern_name,
        layer=entity.dxf.get("layer", ""),
        color=entity.dxf.get("color", None),
        bounding_box=bbox,
        boundary_paths=boundary_paths,
    )


def _compute_bbox(points: list[Point2D]) -> BoundingBox | None:
    """Calcola il bounding box da una lista di punti."""
    if not points:
        return None

    xs = [p.x for p in points]
    ys = [p.y for p in points]

    return BoundingBox(
        min_point=Point2D(x=min(xs), y=min(ys)),
        max_point=Point2D(x=max(xs), y=max(ys)),
    )
