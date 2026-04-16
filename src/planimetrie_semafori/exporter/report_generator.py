"""Generazione report testuale (Markdown) dai dati estratti."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from planimetrie_semafori.models.signal_plan import (
    IntersectionPlan,
    SignalState,
)

logger = logging.getLogger(__name__)

# Mappa stati semaforici a simboli per il report testuale
_STATE_SYMBOLS = {
    SignalState.GREEN: "VERDE",
    SignalState.YELLOW: "GIALLO",
    SignalState.RED: "ROSSO",
    SignalState.ALL_RED: "TUTTO ROSSO",
    SignalState.FLASHING_YELLOW: "GIALLO LAMP.",
    SignalState.UNKNOWN: "?",
}


def generate_report(plan: IntersectionPlan) -> str:
    """Genera un report Markdown per una singola intersezione.

    Args:
        plan: Dati dell'intersezione estratti.

    Returns:
        Stringa Markdown con il report.
    """
    lines: list[str] = []

    # Intestazione
    name = plan.intersection_name or "Intersezione sconosciuta"
    code = plan.intersection_id or "N/D"
    lines.append(f"# {name}")
    lines.append(f"**Codice:** {code}")
    lines.append(f"**File sorgente:** `{Path(plan.source_file).name}`")
    lines.append("")

    # Piano semaforico
    sp = plan.signal_plan
    if sp:
        lines.append("## Piano semaforico")
        lines.append("")

        # Dati generali
        lines.append("| Parametro | Valore |")
        lines.append("|---|---|")
        lines.append(f"| Tempo di ciclo | {_fmt_seconds(sp.cycle_time)} |")
        lines.append(f"| Numero fasi | {sp.num_phases or 'N/D'} |")
        if sp.all_red_time is not None:
            lines.append(f"| Tutto rosso | {_fmt_seconds(sp.all_red_time)} |")
        if sp.offset is not None:
            lines.append(f"| Offset | {_fmt_seconds(sp.offset)} |")
        lines.append("")

        # Fasi
        if sp.phases:
            lines.append("### Fasi")
            lines.append("")
            lines.append("| # | Nome | Durata |")
            lines.append("|---|---|---|")
            for phase in sp.phases:
                pname = phase.name or f"Fase {phase.id}"
                dur = _fmt_seconds(phase.duration) if phase.duration else "N/D"
                lines.append(f"| {phase.id} | {pname} | {dur} |")
            lines.append("")

        # Gruppi di segnale
        if sp.signal_groups:
            lines.append("### Gruppi di segnale")
            lines.append("")
            for sg in sp.signal_groups:
                label = f" ({sg.label})" if sg.label else ""
                desc = f" - {sg.movement_description}" if sg.movement_description else ""
                lines.append(f"**Gruppo {sg.id}**{label}{desc}")
                lines.append("")
                if sg.intervals:
                    lines.append("| Stato | Inizio (s) | Fine (s) | Durata (s) |")
                    lines.append("|---|---|---|---|")
                    for iv in sg.intervals:
                        state_str = _STATE_SYMBOLS.get(iv.state, str(iv.state))
                        dur = iv.duration
                        lines.append(
                            f"| {state_str} | {iv.start_second:.1f} | "
                            f"{iv.end_second:.1f} | {dur:.1f} |"
                        )
                    lines.append("")
    else:
        lines.append("## Piano semaforico")
        lines.append("")
        lines.append("*Nessun piano semaforico estratto.*")
        lines.append("")

    # Note
    if plan.notes:
        lines.append("## Note")
        lines.append("")
        for note in plan.notes:
            # Pulisci tab e spazi multipli
            clean = " ".join(note.split())
            lines.append(f"- {clean}")
        lines.append("")

    # Warning
    if plan.extraction_warnings:
        lines.append("## Avvertenze di estrazione")
        lines.append("")
        for warn in plan.extraction_warnings:
            lines.append(f"- {warn}")
        lines.append("")

    return "\n".join(lines)


def generate_batch_report(plans: list[IntersectionPlan]) -> str:
    """Genera un report Markdown riepilogativo per piu' intersezioni.

    Args:
        plans: Lista di piani di intersezione.

    Returns:
        Stringa Markdown con il report completo.
    """
    lines: list[str] = []

    lines.append("# Report Planimetrie Semaforiche")
    lines.append("")
    lines.append(f"**Data generazione:** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append(f"**Intersezioni elaborate:** {len(plans)}")
    lines.append("")

    # Tabella riepilogativa
    lines.append("## Riepilogo")
    lines.append("")
    lines.append("| Codice | Intersezione | Ciclo | Fasi | Gruppi | Note |")
    lines.append("|---|---|---|---|---|---|")
    for plan in plans:
        code = plan.intersection_id or "N/D"
        name = plan.intersection_name or "N/D"
        if len(name) > 40:
            name = name[:37] + "..."
        sp = plan.signal_plan
        cycle = _fmt_seconds(sp.cycle_time) if sp else "N/D"
        phases = str(sp.num_phases) if sp and sp.num_phases else "N/D"
        groups = str(len(sp.signal_groups)) if sp else "0"
        notes = str(len(plan.notes))
        lines.append(f"| {code} | {name} | {cycle} | {phases} | {groups} | {notes} |")
    lines.append("")

    # Dettaglio per ogni intersezione
    lines.append("---")
    lines.append("")
    for plan in plans:
        lines.append(generate_report(plan))
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def export_report(
    plans: list[IntersectionPlan],
    output_path: Path,
) -> Path:
    """Genera e salva il report Markdown su file.

    Args:
        plans: Lista di piani di intersezione.
        output_path: Percorso del file di output.

    Returns:
        Percorso del file scritto.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if len(plans) == 1:
        content = generate_report(plans[0])
    else:
        content = generate_batch_report(plans)

    output_path.write_text(content, encoding="utf-8")
    logger.info("Report esportato: %s", output_path)
    return output_path


def _fmt_seconds(value: float | None) -> str:
    """Formatta un valore in secondi per il report."""
    if value is None:
        return "N/D"
    if value == int(value):
        return f"{int(value)} s"
    return f"{value:.1f} s"
