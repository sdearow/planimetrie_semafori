"""Conversione DWG -> DXF tramite ODA File Converter."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from planimetrie_semafori.config import DXF_TARGET_VERSION, ODA_CONVERTER_PATHS

logger = logging.getLogger(__name__)


def find_oda_converter(custom_path: Path | None = None) -> Path | None:
    """Cerca ODA File Converter nel sistema."""
    if custom_path and custom_path.exists():
        return custom_path

    for candidate in ODA_CONVERTER_PATHS:
        candidate = Path(candidate)
        if candidate.exists() and candidate.is_file():
            return candidate

    # Cerca nel PATH di sistema
    found = shutil.which("ODAFileConverter")
    if found:
        return Path(found)

    return None


def convert_dwg(
    dwg_path: Path,
    output_dir: Path | None = None,
    oda_path: Path | None = None,
    target_version: str = DXF_TARGET_VERSION,
) -> Path:
    """Converte un file DWG in DXF.

    Prova prima con ODA File Converter, poi con ezdxf.addons.odafc,
    infine con lettura diretta ezdxf (sperimentale).

    Args:
        dwg_path: Percorso del file DWG sorgente.
        output_dir: Directory di output per il DXF. Se None, usa la stessa del DWG.
        oda_path: Percorso personalizzato di ODA File Converter.
        target_version: Versione DXF target (default: ACAD2018).

    Returns:
        Percorso del file DXF risultante.

    Raises:
        RuntimeError: Se la conversione fallisce con tutti i metodi.
    """
    dwg_path = Path(dwg_path).resolve()
    if not dwg_path.exists():
        raise FileNotFoundError(f"File DWG non trovato: {dwg_path}")

    if output_dir is None:
        output_dir = dwg_path.parent
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    dxf_path = output_dir / dwg_path.with_suffix(".dxf").name

    # Se il DXF esiste gia', riusalo (cache)
    if dxf_path.exists():
        logger.info("DXF gia' presente (cache): %s", dxf_path)
        return dxf_path

    # Metodo 1: LibreDWG dwg2dxf (open source, compilato localmente)
    dwg2dxf = shutil.which("dwg2dxf")
    if dwg2dxf:
        try:
            return _convert_with_libredwg(dwg_path, dxf_path, dwg2dxf)
        except Exception as e:
            logger.warning("Conversione LibreDWG fallita: %s. Provo ODA.", e)

    # Metodo 2: ODA File Converter diretto
    converter = find_oda_converter(oda_path)
    if converter:
        try:
            return _convert_with_oda(dwg_path, dxf_path, converter, target_version)
        except Exception as e:
            logger.warning("Conversione ODA fallita: %s. Provo ezdxf odafc.", e)

    # Metodo 3: ezdxf.addons.odafc
    try:
        return _convert_with_ezdxf_odafc(dwg_path, dxf_path, target_version)
    except Exception as e:
        logger.warning("Conversione ezdxf odafc fallita: %s. Provo lettura diretta.", e)

    # Metodo 4: Lettura diretta ezdxf (sperimentale)
    try:
        return _convert_with_ezdxf_direct(dwg_path, dxf_path)
    except Exception as e:
        raise RuntimeError(
            f"Impossibile convertire {dwg_path}. "
            f"Installa dwg2dxf (LibreDWG) o ODA File Converter.\n"
            f"Errore: {e}"
        ) from e


def _convert_with_libredwg(
    dwg_path: Path, dxf_path: Path, dwg2dxf_path: str
) -> Path:
    """Conversione usando LibreDWG dwg2dxf."""
    logger.info("Conversione con LibreDWG dwg2dxf: %s", dwg_path.name)

    result = subprocess.run(
        [dwg2dxf_path, "-o", str(dxf_path), str(dwg_path)],
        capture_output=True,
        text=True,
        timeout=120,
    )

    if not dxf_path.exists():
        raise RuntimeError(
            f"dwg2dxf non ha generato il file DXF. stderr: {result.stderr[:500]}"
        )

    logger.info("Conversione completata: %s", dxf_path)
    return dxf_path


def _convert_with_oda(
    dwg_path: Path, dxf_path: Path, converter_path: Path, target_version: str
) -> Path:
    """Conversione usando ODA File Converter CLI."""
    logger.info("Conversione con ODA File Converter: %s", dwg_path.name)

    # ODA File Converter opera su directory intere
    with tempfile.TemporaryDirectory() as tmp_input, tempfile.TemporaryDirectory() as tmp_output:
        # Copia il file DWG nella directory temporanea di input
        tmp_dwg = Path(tmp_input) / dwg_path.name
        shutil.copy2(dwg_path, tmp_dwg)

        # ODA File Converter: source_dir output_dir version type recurse audit filter
        cmd = [
            str(converter_path),
            tmp_input,
            tmp_output,
            target_version,
            "DXF",
            "0",  # non ricorsivo
            "1",  # audit
            f"*.dwg",
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )

        if result.returncode != 0:
            raise RuntimeError(f"ODA File Converter errore: {result.stderr}")

        # Trova il file DXF generato
        tmp_dxf = Path(tmp_output) / dwg_path.with_suffix(".dxf").name
        if not tmp_dxf.exists():
            raise RuntimeError(f"File DXF non generato da ODA: {tmp_dxf}")

        shutil.copy2(tmp_dxf, dxf_path)

    logger.info("Conversione completata: %s", dxf_path)
    return dxf_path


def _convert_with_ezdxf_odafc(
    dwg_path: Path, dxf_path: Path, target_version: str
) -> Path:
    """Conversione usando ezdxf.addons.odafc."""
    from ezdxf.addons import odafc

    logger.info("Conversione con ezdxf odafc: %s", dwg_path.name)
    odafc.convert(str(dwg_path), str(dxf_path), version=target_version)
    logger.info("Conversione completata: %s", dxf_path)
    return dxf_path


def _convert_with_ezdxf_direct(dwg_path: Path, dxf_path: Path) -> Path:
    """Lettura diretta DWG con ezdxf (supporto sperimentale)."""
    import ezdxf

    logger.warning(
        "Tentativo di lettura diretta DWG con ezdxf (sperimentale): %s",
        dwg_path.name,
    )
    doc = ezdxf.readfile(str(dwg_path))
    doc.saveas(str(dxf_path))
    logger.info("Lettura diretta completata: %s", dxf_path)
    return dxf_path


def convert_batch(
    dwg_paths: list[Path],
    output_dir: Path,
    oda_path: Path | None = None,
) -> list[tuple[Path, Path | None, str | None]]:
    """Converte un batch di file DWG.

    Returns:
        Lista di tuple (dwg_path, dxf_path_o_None, errore_o_None).
    """
    results = []
    for dwg_path in dwg_paths:
        try:
            dxf_path = convert_dwg(dwg_path, output_dir, oda_path)
            results.append((dwg_path, dxf_path, None))
        except Exception as e:
            logger.error("Errore conversione %s: %s", dwg_path.name, e)
            results.append((dwg_path, None, str(e)))
    return results
