"""Conversione DWG/DXF -> PDF tramite ezdxf + matplotlib."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def convert_to_pdf(
    input_path: Path,
    output_path: Path | None = None,
    dpi: int = 150,
) -> Path:
    """Converte un file DWG o DXF in PDF.

    Per i file DWG, richiede che esista il corrispondente DXF nella cache
    (generato dalla pipeline di estrazione) oppure lo converte al volo.

    Args:
        input_path: File DWG o DXF sorgente.
        output_path: Percorso PDF di output. Se None, usa lo stesso nome
                     nella stessa directory con estensione .pdf.
        dpi: Risoluzione rendering (default 150).

    Returns:
        Percorso del file PDF generato.
    """
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing import matplotlib as mpl_backend
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    input_path = Path(input_path).resolve()

    # Se e' un DWG, cerca il DXF nella cache o convertilo
    if input_path.suffix.lower() == ".dwg":
        dxf_path = _resolve_dxf(input_path)
    else:
        dxf_path = input_path

    if output_path is None:
        output_path = input_path.with_suffix(".pdf")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Rendering PDF: %s -> %s", dxf_path.name, output_path.name)

    doc = ezdxf.readfile(str(dxf_path))

    # Attiva tutti i layer (spesso sono OFF nel DXF convertito)
    for layer in doc.layers:
        layer.dxf.color = abs(layer.dxf.color)
        layer.dxf.flags = layer.dxf.flags & ~1  # clear frozen bit

    msp = doc.modelspace()

    fig, ax = plt.subplots(figsize=(20, 14))
    ctx = RenderContext(doc)
    backend = mpl_backend.MatplotlibBackend(ax)
    Frontend(ctx, backend).draw_layout(msp, finalize=True)

    fig.savefig(str(output_path), bbox_inches="tight", dpi=dpi)
    plt.close(fig)

    logger.info("PDF generato: %s (%d bytes)", output_path, output_path.stat().st_size)
    return output_path


def convert_batch_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    dpi: int = 150,
) -> list[tuple[Path, Path | None, str | None]]:
    """Converte un batch di file DWG/DXF in PDF.

    Args:
        input_paths: Lista di file DWG/DXF.
        output_dir: Directory di output per i PDF.
        dpi: Risoluzione rendering.

    Returns:
        Lista di tuple (input_path, pdf_path_o_None, errore_o_None).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for input_path in input_paths:
        pdf_path = output_dir / input_path.with_suffix(".pdf").name
        try:
            result = convert_to_pdf(input_path, pdf_path, dpi)
            results.append((input_path, result, None))
        except Exception as e:
            logger.error("Errore conversione PDF %s: %s", input_path.name, e)
            results.append((input_path, None, str(e)))

    return results


def _resolve_dxf(dwg_path: Path) -> Path:
    """Trova o genera il DXF corrispondente a un file DWG.

    Cerca prima nella cache dxf_cache/, poi converte al volo.
    """
    # Cerca nella cache standard
    cache_candidates = [
        dwg_path.parent / "dxf_cache" / dwg_path.with_suffix(".dxf").name,
        dwg_path.parent.parent / "dxf_cache" / dwg_path.with_suffix(".dxf").name,
        dwg_path.with_suffix(".dxf"),
    ]
    for candidate in cache_candidates:
        if candidate.exists():
            logger.info("DXF trovato in cache: %s", candidate)
            return candidate

    # Conversione al volo
    from planimetrie_semafori.converter.dwg_to_dxf import convert_dwg

    cache_dir = dwg_path.parent / "dxf_cache"
    return convert_dwg(dwg_path, cache_dir)
