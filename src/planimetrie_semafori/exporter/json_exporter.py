"""Esportazione dei risultati in formato JSON."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from planimetrie_semafori.models.signal_plan import IntersectionPlan

logger = logging.getLogger(__name__)


def export_json(
    plan: IntersectionPlan,
    output_path: Path,
    indent: int = 2,
) -> Path:
    """Esporta un IntersectionPlan in formato JSON.

    Args:
        plan: Piano dell'intersezione da esportare.
        output_path: Percorso del file JSON di output.
        indent: Indentazione JSON.

    Returns:
        Percorso del file scritto.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    data = plan.model_dump(mode="json")

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)

    logger.info("JSON esportato: %s", output_path)
    return output_path


def export_batch_json(
    plans: list[IntersectionPlan],
    output_dir: Path,
) -> list[Path]:
    """Esporta una lista di piani in file JSON separati."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    for plan in plans:
        name = Path(plan.source_file).stem
        output_path = output_dir / f"{name}.json"
        export_json(plan, output_path)
        paths.append(output_path)

    return paths


def export_summary_json(
    plans: list[IntersectionPlan],
    output_path: Path,
) -> Path:
    """Esporta un riepilogo di tutti i piani in un unico JSON."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    summary = {
        "total_files": len(plans),
        "intersections": [],
    }

    for plan in plans:
        entry = {
            "source_file": plan.source_file,
            "intersection_name": plan.intersection_name,
            "intersection_id": plan.intersection_id,
            "cycle_time": plan.signal_plan.cycle_time if plan.signal_plan else None,
            "num_phases": plan.signal_plan.num_phases if plan.signal_plan else None,
            "num_signal_groups": len(plan.signal_plan.signal_groups) if plan.signal_plan else 0,
            "notes_count": len(plan.notes),
            "warnings_count": len(plan.extraction_warnings),
        }
        summary["intersections"].append(entry)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    logger.info("Riepilogo JSON esportato: %s", output_path)
    return output_path
