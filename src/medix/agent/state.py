"""
Estado compartido del grafo de triage.
Fluye entre todos los nodos.
"""

from typing import Annotated, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages


class PatientContext(TypedDict, total=False):
    """Datos clínicos acumulados durante la entrevista."""

    # Demografía básica
    age: str  # edad
    sex: str  # sexo biológico (relevante para dosificación y riesgo)
    weight_kg: str  # peso en kg
    height_cm: str  # talla en cm
    pregnant: bool  # embarazo (cambia contraindicaciones completamente)
    smoker: str  # fumador: "no" | "ex" | "sí, N cigarrillos/día"
    exercise: str  # actividad física habitual

    # SAMPLE — Medicación e historia
    medications: list[str]  # medicamentos actuales
    new_medication: str  # medicamento que quiere agregar
    conditions: list[str]  # enfermedades crónicas
    allergies: list[str]  # alergias a medicamentos
    last_meal: str  # SAMPLE — L: última ingesta
    events_before: str  # SAMPLE — E: qué estaba haciendo

    # OPQRST — Caracterización del síntoma
    symptoms: list[str]  # síntomas reportados
    pain_onset: str  # O: cuándo empezó, súbito o gradual
    pain_provocation: str  # P: qué lo mejora o empeora
    pain_quality: str  # Q: cómo lo describe (opresivo, punzante, etc.)
    pain_radiation: str  # R: irradia a dónde
    pain_severity: str  # S: escala 0-10
    pain_timing: str  # T: duración, constante o intermitente


class MedixState(TypedDict):
    # Historial de mensajes (reduce con add_messages para no pisar)
    messages: Annotated[list, add_messages]

    # Datos clínicos acumulados
    patient: PatientContext

    # Control de flujo
    interview_complete: bool  # el agente decidió que tiene suficiente info
    needs_clarification: bool  # el triage pidió datos adicionales
    urgency: Optional[str]  # "EMERGENCY" | "URGENT" | "ROUTINE" | None

    # Output final
    triage_summary: Optional[str]
    triage_output: Optional[dict]  # TriageOutput.model_dump() — para Telegram, etc.
