"""Modelli dati semantici per il piano semaforico."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel


class SignalState(str, Enum):
    GREEN = "verde"
    YELLOW = "giallo"
    RED = "rosso"
    ALL_RED = "tutto_rosso"
    FLASHING_YELLOW = "giallo_lampeggiante"
    UNKNOWN = "sconosciuto"


class PhaseInterval(BaseModel):
    state: SignalState
    start_second: float
    end_second: float

    @property
    def duration(self) -> float:
        return self.end_second - self.start_second


class SignalGroup(BaseModel):
    id: str  # es. "V1", "P2"
    label: str | None = None
    movement_description: str | None = None
    intervals: list[PhaseInterval] = []

    @property
    def total_duration(self) -> float:
        return sum(i.duration for i in self.intervals)


class Phase(BaseModel):
    id: int
    name: str | None = None
    duration: float  # secondi
    description: str | None = None


class SignalPlan(BaseModel):
    cycle_time: float | None = None
    num_phases: int | None = None
    phases: list[Phase] = []
    signal_groups: list[SignalGroup] = []
    all_red_time: float | None = None
    offset: float | None = None


class IntersectionPlan(BaseModel):
    """Modello di output principale per una singola planimetria."""
    source_file: str
    intersection_name: str | None = None
    intersection_id: str | None = None
    signal_plan: SignalPlan | None = None
    notes: list[str] = []
    raw_texts: list[str] = []
    extraction_warnings: list[str] = []
