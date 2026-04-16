"""Configurazione e costanti per il parser di planimetrie semaforiche."""

from __future__ import annotations

from pathlib import Path

# Percorsi di default per ODA File Converter
ODA_CONVERTER_PATHS = [
    "/usr/bin/ODAFileConverter",
    "/usr/local/bin/ODAFileConverter",
    "/opt/ODAFileConverter/ODAFileConverter",
    Path.home() / "ODAFileConverter" / "ODAFileConverter",
]

# Versione DXF target per la conversione
DXF_TARGET_VERSION = "ACAD2018"

# Pattern layer per classificazione entita'
LAYER_PATTERNS = {
    "signal": ["SEMAF", "SEGNALE", "LANTERN", "SIGNAL", "SEM"],
    "phase": ["FASI", "FASE", "DIAGRAMMA", "DIAGRAM", "PHASE"],
    "text": ["TESTO", "TEXT", "NOTE", "ANNOT", "SCRITTE"],
    "road": ["STRAD", "CARREG", "CORS", "ROAD", "LANE"],
    "timing": ["TEMPI", "CICLO", "TEMPO", "TIME", "TIMING"],
    "legend": ["LEGEND", "LEGENDA"],
    "hatch": ["CAMPIT", "HATCH", "RETINO", "PATTERN"],
}

# Pattern regex per estrazione tempi semaforici dal testo
CYCLE_TIME_PATTERNS = [
    r"[Cc]iclo\s*[=:]\s*(\d+)\s*(?:s|sec|secondi)?",
    r"[Cc]iclo\s+(\d+)(?:\s|$)",    # "Ciclo 100" senza separatore
    r"[Cc]\s*=\s*(\d+)\s*(?:s|sec)?",
    r"[Tt]empo\s+(?:di\s+)?[Cc]iclo\s*[=:]\s*(\d+)",
    r"[Dd]urata\s+[Cc]iclo\s*[=:]\s*(\d+)",
    r"[Cc]ycle\s*[=:]\s*(\d+)",
    r"TC\s*=\s*(\d+)",
]

PHASE_PATTERNS = [
    r"[Ff]ase\s+(\d+)\s*[=:]\s*(\d+)\s*(?:s|sec)?",
    r"[Ff]ase\s+n[.\s]*(\d+)",
    r"FASE\s+(\d+)",
    r"[Pp]hase\s+(\d+)",
]

GREEN_TIME_PATTERNS = [
    r"[Vv]erde\s*[=:]\s*(\d+)\s*(?:s|sec)?",
    r"[Gg](?:reen)?\s*=\s*(\d+)\s*(?:s|sec)?",
    r"[Vv]\s*=\s*(\d+)\s*(?:s|sec)?",
]

YELLOW_TIME_PATTERNS = [
    r"[Gg]iallo\s*[=:]\s*(\d+)\s*(?:s|sec)?",
    r"[Aa]mber\s*[=:]\s*(\d+)\s*(?:s|sec)?",
    r"[Gg]\s*=\s*(\d+)\s*(?:s|sec)?",
]

ALL_RED_PATTERNS = [
    r"[Tt]utto\s+[Rr]osso\s*[=:]\s*(\d+)\s*(?:s|sec)?",
    r"TR\s*=\s*(\d+)\s*(?:s|sec)?",
    r"[Aa]ll[\s-]*[Rr]ed\s*[=:]\s*(\d+)",
]

SIGNAL_GROUP_PATTERN = r"\b([VvPp]\d+)\b"

# Tolleranze geometriche
SPATIAL_TOLERANCE = 0.5  # unita' disegno
ROW_GROUPING_TOLERANCE = 1.0  # per raggruppamento barre fase
BAR_MIN_ASPECT_RATIO = 2.0  # aspect ratio minimo per barre fase
