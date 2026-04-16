"""Interfaccia a riga di comando per il parser di planimetrie semaforiche."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import click

from planimetrie_semafori.pipeline import process_file, process_batch
from planimetrie_semafori.exporter.json_exporter import (
    export_json,
    export_batch_json,
    export_summary_json,
)
from planimetrie_semafori.exporter.report_generator import export_report


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)-8s %(name)s: %(message)s",
        stream=sys.stderr,
    )


@click.group()
@click.option("-v", "--verbose", is_flag=True, help="Output dettagliato (debug)")
def main(verbose: bool):
    """Parser di planimetrie semaforiche DWG/DXF.

    Estrae informazioni sui cicli semaforici, fasi, tempi e note
    dalle planimetrie di intersezioni semaforizzate.
    """
    _setup_logging(verbose)


@main.command()
@click.argument("input_paths", nargs=-1, type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), default="./output",
              help="Directory di output per i file JSON")
@click.option("--text-only", is_flag=True,
              help="Solo estrazione testo, salta analisi geometrica")
@click.option("--oda-path", type=click.Path(),
              help="Percorso di ODA File Converter")
@click.option("--summary/--no-summary", default=True,
              help="Genera file di riepilogo")
@click.option("--report/--no-report", default=True,
              help="Genera report testuale Markdown")
def extract(input_paths, output, text_only, oda_path, summary, report):
    """Estrae dati semaforici da file DWG/DXF.

    Accetta uno o piu' file o directory come input.
    """
    if not input_paths:
        click.echo("Errore: specificare almeno un file o directory.", err=True)
        sys.exit(1)

    # Raccogli tutti i file
    files = _collect_files(input_paths)
    if not files:
        click.echo("Nessun file DWG/DXF trovato.", err=True)
        sys.exit(1)

    click.echo(f"Elaborazione di {len(files)} file...")

    output_dir = Path(output)
    oda = Path(oda_path) if oda_path else None

    results = process_batch(files, output_dir, oda, text_only)

    # Esporta risultati JSON
    exported = export_batch_json(results, output_dir)

    if summary:
        summary_path = export_summary_json(results, output_dir / "summary.json")
        click.echo(f"Riepilogo: {summary_path}")

    # Genera report Markdown
    if report:
        report_path = export_report(results, output_dir / "report.md")
        click.echo(f"Report: {report_path}")

    # Stampa riepilogo
    click.echo(f"\n{'=' * 60}")
    click.echo(f"Elaborati {len(results)} file")
    for plan in results:
        name = Path(plan.source_file).stem
        cycle = plan.signal_plan.cycle_time if plan.signal_plan else None
        phases = plan.signal_plan.num_phases if plan.signal_plan else None
        warnings = len(plan.extraction_warnings)

        status = "OK" if not warnings else f"WARN ({warnings})"
        cycle_str = f"ciclo={cycle:.0f}s" if cycle else "ciclo=?"
        phase_str = f"fasi={phases}" if phases else "fasi=?"

        click.echo(f"  {name}: {status} | {cycle_str} | {phase_str}")

    click.echo(f"Output: {output_dir}")


@main.command()
@click.argument("input_path", type=click.Path(exists=True))
@click.option("--layout", help="Nome del layout da ispezionare (default: tutti)")
def inspect(input_path, layout):
    """Ispeziona un file DWG/DXF mostrando tutte le entita' e i layer.

    Utile per capire la struttura del disegno e calibrare i parametri.
    """
    from planimetrie_semafori.converter.dwg_to_dxf import convert_dwg
    from planimetrie_semafori.extractor.dxf_reader import read_dxf

    input_path = Path(input_path)

    # Converte se DWG
    if input_path.suffix.lower() == ".dwg":
        try:
            dxf_path = convert_dwg(input_path)
        except Exception as e:
            click.echo(f"Errore conversione: {e}", err=True)
            sys.exit(1)
    else:
        dxf_path = input_path

    drawing = read_dxf(dxf_path)

    click.echo(f"\nFile: {input_path}")
    click.echo(f"Layer ({len(drawing.layer_names)}): {', '.join(drawing.layer_names)}")

    layouts_to_show = [layout] if layout else list(drawing.layouts.keys())

    for layout_name in layouts_to_show:
        if layout_name not in drawing.layouts:
            click.echo(f"\nLayout '{layout_name}' non trovato!", err=True)
            continue

        entities = drawing.layouts[layout_name]
        click.echo(f"\n--- Layout: {layout_name} ---")
        click.echo(f"  Testi:      {len(entities.texts)}")
        click.echo(f"  Linee:      {len(entities.lines)}")
        click.echo(f"  Polilinee:  {len(entities.polylines)}")
        click.echo(f"  Cerchi:     {len(entities.circles)}")
        click.echo(f"  Archi:      {len(entities.arcs)}")
        click.echo(f"  Hatch:      {len(entities.hatches)}")
        click.echo(f"  Blocchi:    {len(entities.block_inserts)}")

        if entities.texts:
            click.echo(f"\n  Testi estratti:")
            for t in entities.texts:
                click.echo(f"    [{t.layer}] ({t.insertion_point.x:.1f}, {t.insertion_point.y:.1f}) "
                          f"h={t.height:.1f}: \"{t.content}\"")

        if entities.hatches:
            click.echo(f"\n  Hatch (campiture):")
            for h in entities.hatches:
                bbox_str = ""
                if h.bounding_box:
                    bb = h.bounding_box
                    bbox_str = (f" bbox=({bb.min_point.x:.1f},{bb.min_point.y:.1f})"
                               f"-({bb.max_point.x:.1f},{bb.max_point.y:.1f})"
                               f" AR={bb.aspect_ratio:.1f}")
                click.echo(f"    [{h.layer}] pattern='{h.pattern_name}' color={h.color}{bbox_str}")

        if entities.block_inserts:
            click.echo(f"\n  Blocchi:")
            block_counts: dict[str, int] = {}
            for b in entities.block_inserts:
                block_counts[b.block_name] = block_counts.get(b.block_name, 0) + 1
            for name, count in sorted(block_counts.items()):
                click.echo(f"    {name}: {count}x")


@main.command()
@click.argument("input_path", type=click.Path(exists=True))
def texts(input_path):
    """Estrae e stampa tutti i testi da un file DWG/DXF."""
    from planimetrie_semafori.converter.dwg_to_dxf import convert_dwg
    from planimetrie_semafori.extractor.dxf_reader import read_dxf
    from planimetrie_semafori.extractor.text_extractor import get_all_text_contents

    input_path = Path(input_path)

    if input_path.suffix.lower() == ".dwg":
        try:
            dxf_path = convert_dwg(input_path)
        except Exception as e:
            click.echo(f"Errore conversione: {e}", err=True)
            sys.exit(1)
    else:
        dxf_path = input_path

    drawing = read_dxf(dxf_path)
    all_texts = get_all_text_contents(drawing)

    click.echo(f"\nFile: {input_path}")
    click.echo(f"Testi trovati: {len(all_texts)}\n")

    for i, text in enumerate(all_texts, 1):
        click.echo(f"  {i:3d}. {text}")


@main.command()
@click.argument("input_paths", nargs=-1, type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), default="./output",
              help="Directory di output per i file JSON e il report")
@click.option("--oda-path", type=click.Path(),
              help="Percorso di ODA File Converter")
def report(input_paths, output, oda_path):
    """Genera un report testuale Markdown dai file DWG/DXF.

    Esegue l'estrazione e produce un report leggibile in formato Markdown.
    """
    if not input_paths:
        click.echo("Errore: specificare almeno un file o directory.", err=True)
        sys.exit(1)

    files = _collect_files(input_paths)
    if not files:
        click.echo("Nessun file DWG/DXF trovato.", err=True)
        sys.exit(1)

    click.echo(f"Generazione report per {len(files)} file...")

    output_dir = Path(output)
    oda = Path(oda_path) if oda_path else None

    results = process_batch(files, output_dir, oda, text_only=False)
    report_path = export_report(results, output_dir / "report.md")

    click.echo(f"Report generato: {report_path}")


@main.command()
@click.argument("input_paths", nargs=-1, type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), default="./pdf_output",
              help="Directory di output per i file PDF")
@click.option("--dpi", type=int, default=150,
              help="Risoluzione rendering (default: 150)")
def pdf(input_paths, output, dpi):
    """Converte file DWG/DXF in PDF.

    Renderizza il contenuto completo del disegno (planimetria + diagramma)
    in formato PDF vettoriale.
    """
    from planimetrie_semafori.converter.dwg_to_pdf import convert_batch_to_pdf

    if not input_paths:
        click.echo("Errore: specificare almeno un file o directory.", err=True)
        sys.exit(1)

    files = _collect_files(input_paths)
    if not files:
        click.echo("Nessun file DWG/DXF trovato.", err=True)
        sys.exit(1)

    click.echo(f"Conversione in PDF di {len(files)} file...")

    output_dir = Path(output)
    results = convert_batch_to_pdf(files, output_dir, dpi)

    click.echo(f"\n{'=' * 60}")
    ok_count = sum(1 for _, p, _ in results if p is not None)
    fail_count = sum(1 for _, _, e in results if e is not None)

    for input_path, pdf_path, error in results:
        name = input_path.stem
        if pdf_path:
            size_kb = pdf_path.stat().st_size / 1024
            click.echo(f"  {name}: OK ({size_kb:.0f} KB)")
        else:
            click.echo(f"  {name}: ERRORE - {error}")

    click.echo(f"\nConvertiti: {ok_count}/{len(results)} | Output: {output_dir}")
    if fail_count:
        click.echo(f"Errori: {fail_count}", err=True)


def _collect_files(paths: tuple[str, ...]) -> list[Path]:
    """Raccoglie tutti i file DWG/DXF da percorsi e directory."""
    files = []
    valid_extensions = {".dwg", ".dxf"}

    for path_str in paths:
        path = Path(path_str)
        if path.is_file() and path.suffix.lower() in valid_extensions:
            files.append(path)
        elif path.is_dir():
            for ext in valid_extensions:
                files.extend(sorted(path.glob(f"*{ext}")))

    return files


if __name__ == "__main__":
    main()
