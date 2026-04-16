"""Pipeline di elaborazione: DWG -> DXF -> Entita' -> Analisi -> JSON."""

from __future__ import annotations

import logging
from pathlib import Path

from planimetrie_semafori.converter.dwg_to_dxf import convert_dwg
from planimetrie_semafori.extractor.dxf_reader import read_dxf
from planimetrie_semafori.extractor.text_extractor import get_all_text_contents
from planimetrie_semafori.extractor.layer_classifier import classify_layers
from planimetrie_semafori.analyzer.timing_parser import parse_timing_from_texts, parse_timing_spatial
from planimetrie_semafori.analyzer.phase_diagram import analyze_phase_diagram
from planimetrie_semafori.models.signal_plan import IntersectionPlan, SignalPlan

logger = logging.getLogger(__name__)


def process_file(
    input_path: Path,
    output_dir: Path | None = None,
    oda_path: Path | None = None,
    text_only: bool = False,
) -> IntersectionPlan:
    """Processa un singolo file DWG/DXF e restituisce il piano dell'intersezione.

    Args:
        input_path: Percorso del file DWG o DXF.
        output_dir: Directory per file intermedi (DXF convertiti).
        oda_path: Percorso personalizzato di ODA File Converter.
        text_only: Se True, esegue solo estrazione testo (niente geometria).

    Returns:
        IntersectionPlan con i dati estratti.
    """
    input_path = Path(input_path).resolve()
    warnings = []

    logger.info("=== Elaborazione: %s ===", input_path.name)

    # Stage 1: Conversione DWG -> DXF (se necessario)
    if input_path.suffix.lower() == ".dwg":
        try:
            cache_dir = output_dir or input_path.parent / "dxf_cache"
            dxf_path = convert_dwg(input_path, cache_dir, oda_path)
        except Exception as e:
            logger.error("Conversione fallita per %s: %s", input_path.name, e)
            return IntersectionPlan(
                source_file=str(input_path),
                extraction_warnings=[f"Conversione DWG fallita: {e}"],
            )
    else:
        dxf_path = input_path

    # Stage 2: Estrazione entita'
    try:
        drawing = read_dxf(dxf_path)
    except Exception as e:
        logger.error("Lettura DXF fallita per %s: %s", dxf_path, e)
        return IntersectionPlan(
            source_file=str(input_path),
            extraction_warnings=[f"Lettura DXF fallita: {e}"],
        )

    # Classificazione layer
    layer_classification = classify_layers(drawing.layer_names)

    # Estrazione testi
    all_texts = get_all_text_contents(drawing)
    logger.info("Testi estratti: %d", len(all_texts))

    # Stage 3a: Analisi testuale (timing da regex)
    text_plan = parse_timing_from_texts(all_texts)

    # Stage 3b: Analisi spaziale (timing da posizione testi nel diagramma)
    spatial_plan = parse_timing_spatial(drawing.layouts)

    # Stage 3c: Analisi geometrica (diagramma fasi con campiture)
    diagram_plan = None
    if not text_only:
        for layout_name, layout_entities in drawing.layouts.items():
            diagram_plan = analyze_phase_diagram(layout_entities)
            if diagram_plan:
                logger.info("Diagramma fasi trovato nel layout '%s'", layout_name)
                break

    # Merge dei risultati (spaziale > testo > diagramma per ciclo/fasi)
    signal_plan = _merge_plans(text_plan, spatial_plan, diagram_plan)

    # Cerca nome e codice intersezione nei testi
    intersection_name = _find_intersection_name(all_texts)
    intersection_id = _find_intersection_code(all_texts) or input_path.stem

    return IntersectionPlan(
        source_file=str(input_path),
        intersection_name=intersection_name,
        intersection_id=intersection_id,
        signal_plan=signal_plan,
        notes=_extract_notes(all_texts),
        raw_texts=all_texts,
        extraction_warnings=warnings,
    )


def process_batch(
    input_paths: list[Path],
    output_dir: Path | None = None,
    oda_path: Path | None = None,
    text_only: bool = False,
) -> list[IntersectionPlan]:
    """Processa un batch di file DWG/DXF."""
    results = []
    for i, path in enumerate(input_paths, 1):
        logger.info("--- File %d/%d ---", i, len(input_paths))
        try:
            result = process_file(path, output_dir, oda_path, text_only)
            results.append(result)
        except Exception as e:
            logger.error("Errore critico per %s: %s", path.name, e)
            results.append(IntersectionPlan(
                source_file=str(path),
                extraction_warnings=[f"Errore critico: {e}"],
            ))
    return results


def _merge_plans(text_plan, spatial_plan, diagram_plan=None):
    """Unisce i risultati delle analisi testuale, spaziale e geometrica.

    Priorita':
    - Ciclo: spaziale > testo > diagramma
    - Fasi: spaziale > testo > diagramma
    - Gruppi segnale: diagramma > spaziale > testo
    """
    # Raccogli il miglior valore per ogni campo
    # Ciclo: testo (note) > spaziale > diagramma
    # Le note sono piu' affidabili perche' contengono "Ciclo 100" esplicitamente
    cycle_time = (
        text_plan.cycle_time
        or spatial_plan.cycle_time
        or (diagram_plan.cycle_time if diagram_plan else None)
    )

    # Fasi: prendi solo le fasi identificate esplicitamente (FASE 1, FASE 2, etc.)
    # Non usare fasi derivate dal diagramma se sono troppe (>10 = probabilmente errore)
    phases = spatial_plan.phases or text_plan.phases
    if diagram_plan and diagram_plan.phases:
        if not phases or (len(diagram_plan.phases) > len(phases) and len(diagram_plan.phases) <= 10):
            phases = diagram_plan.phases

    # Filtra fasi spurie (max ragionevole: 8 fasi per una intersezione)
    if len(phases) > 8:
        logger.warning("Troppe fasi trovate (%d), probabilmente falsi positivi", len(phases))
        phases = [p for p in phases if p.name and "Fase" in p.name]

    num_phases = len(phases) if phases else (
        spatial_plan.num_phases or text_plan.num_phases
        or (diagram_plan.num_phases if diagram_plan else None)
    )
    # Sanity check: num_phases non dovrebbe superare 8
    if num_phases and num_phases > 8:
        num_phases = len(phases) if phases else None

    signal_groups = (
        (diagram_plan.signal_groups if diagram_plan else [])
        or spatial_plan.signal_groups
        or text_plan.signal_groups
    )

    all_red_time = (
        text_plan.all_red_time
        or spatial_plan.all_red_time
        or (diagram_plan.all_red_time if diagram_plan else None)
    )

    return SignalPlan(
        cycle_time=cycle_time,
        num_phases=num_phases,
        phases=phases,
        signal_groups=signal_groups,
        all_red_time=all_red_time,
    )


def _find_intersection_name(texts: list[str]) -> str | None:
    """Cerca il nome dell'intersezione nei testi.

    Cerca il pattern standard "Intersezione: ... - Codice: XXXXX"
    presente nella maggior parte delle planimetrie.
    """
    import re

    # Pattern principale: "Intersezione: Via X-Via Y - Codice: XXXXX"
    for text in texts:
        match = re.search(
            r"[Ii]ntersezione:\s*(.+?)\s*-\s*[Cc]odice:",
            text,
        )
        if match:
            return match.group(1).strip().rstrip("-").strip()

    # Fallback: "Intersezione: ..."
    for text in texts:
        match = re.search(r"[Ii]ntersezione:\s*(.+?)(?:\n|$)", text)
        if match:
            name = match.group(1).strip()
            # Rimuovi "- Codice: ..." se presente
            name = re.sub(r"\s*-\s*[Cc]odice:.*", "", name)
            return name.strip()

    # Fallback: "Via/Piazza X - Via/Piazza Y"
    for text in texts:
        match = re.search(
            r"((?:Via|Viale|Corso|Piazza|Piazzale|Largo|Strada|S\.S\.|S\.P\.)[^/\n]+[-/]\s*"
            r"(?:Via|Viale|Corso|Piazza|Piazzale|Largo|Strada|S\.S\.|S\.P\.)[^/\n]+)",
            text,
            re.IGNORECASE,
        )
        if match:
            return match.group(1).strip()

    return None


def _find_intersection_code(texts: list[str]) -> str | None:
    """Cerca il codice intersezione (es. 01222) nei testi."""
    import re

    for text in texts:
        match = re.search(r"[Cc]odice:\s*(\d{4,5})", text)
        if match:
            return match.group(1)
    return None


def _extract_notes(texts: list[str]) -> list[str]:
    """Estrae le note rilevanti dai testi."""
    import re

    notes = []
    note_keywords = [
        "nota", "note", "osservazione", "attenzione",
        "avvertenza", "prescrizione", "condizione",
    ]

    for text in texts:
        text_lower = text.lower()
        for keyword in note_keywords:
            if keyword in text_lower:
                notes.append(text.strip())
                break

    return notes
