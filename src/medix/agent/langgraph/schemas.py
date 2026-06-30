"""
Structured outputs para los nodos del agente.
El LLM devuelve estos objetos directamente — sin parsing de strings.
"""

from typing import Literal, Optional
from pydantic import BaseModel, Field


class InterviewOutput(BaseModel):
    """Output del nodo de entrevista."""

    message: str = Field(description="Respuesta o pregunta al paciente. Tono cálido, en español, máximo 2 preguntas.")
    complete: bool = Field(
        description=(
            "True SOLO cuando tenés TODOS estos datos: "
            "(1) motivo de consulta o síntoma principal, "
            "(2) edad y sexo, "
            "(3) medicación actual (aunque sea 'ninguna'), "
            "(4) alergias (aunque sea 'ninguna'), "
            "(5) condiciones crónicas o enfermedades preexistentes (aunque sea 'ninguna'). "
            "Si falta cualquiera de estos cinco, complete=False. "
            "Excepción: emergencia obvia (dolor de pecho irradiado, pérdida de consciencia, "
            "dificultad respiratoria severa) → complete=True inmediatamente."
        )
    )
    extracted: dict[str, list[str] | str | bool] = Field(
        default_factory=dict,
        description=(
            "Datos clínicos extraídos de ESTE turno de conversación. "
            "Solo incluir los que el paciente mencionó explícitamente en este turno. "
            "Claves posibles:\n"
            "  Demografía: age, sex, weight_kg, height_cm, pregnant (bool), smoker, exercise\n"
            "  Medicación: medications (list), new_medication, conditions (list), allergies (list)\n"
            "  Historia: last_meal, events_before\n"
            "  Síntomas: symptoms (list), pain_onset, pain_provocation, pain_quality, "
            "pain_radiation, pain_severity, pain_timing"
        ),
    )
    patient_summary: str = Field(
        default="",
        description=(
            "Resumen estructurado COMPLETO del paciente para el médico de triage. "
            "Completar SOLO cuando complete=True. Dejar vacío si complete=False. "
            "Incluir TODOS los datos recolectados durante la entrevista completa "
            "(no solo el turno actual): edad, sexo, peso, medicación actual, "
            "nuevo medicamento solicitado, alergias, condiciones crónicas, "
            "síntomas con caracterización OPQRST, hábitos, historia reciente. "
            "Formato legible para un médico, en español."
        ),
    )


class TriageFlag(BaseModel):
    """Un hallazgo clínico individual."""

    severity: Literal["HIGH", "MEDIUM", "LOW"] = Field(
        description="HIGH=evitar/contraindicado, MEDIUM=monitorear/precaución, LOW=informativo"
    )
    category: Literal["DDI", "CONTRAINDICATION", "ADVERSE", "ALLERGY", "DUPLICATE"] = Field(
        description="Tipo de hallazgo"
    )
    title: str = Field(description="Título corto del hallazgo")
    detail: str = Field(description="Explicación clínica en español, máximo 2 oraciones")
    drugs_involved: list[str] = Field(default_factory=list)
    source: str = Field(
        description=(
            "Fuente exacta del hallazgo: tool usada + dato clave encontrado. "
            "Ejemplos: 'check_drug_interaction(warfarin, aspirin) — texto FDA label', "
            "'get_drug_label(warfarina) — sección drug_interactions', "
            "'get_drug_class(ibuprofeno) — ATC M01AE01 misma clase que naproxeno'. "
            "OBLIGATORIO. Solo citar lo que devolvió la tool, nunca inventar referencias."
        )
    )


class TriageOutput(BaseModel):
    """Output estructurado del nodo de triage."""

    urgency: Literal["EMERGENCY", "URGENT", "ROUTINE"] = Field(
        description=(
            "EMERGENCY: requiere atención inmediata (911/EMERGENCIAS). "
            "URGENT: ir a guardia hoy. "
            "ROUTINE: puede esperar turno médico programado."
        )
    )
    flags: list[TriageFlag] = Field(
        default_factory=list, description="Hallazgos clínicos encontrados, ordenados de mayor a menor severidad."
    )
    summary: str = Field(
        description=(
            "Resumen ejecutivo para el paciente en español. "
            "Claro, directo, sin jerga médica innecesaria. Máximo 3 oraciones."
        )
    )
    next_steps: list[str] = Field(description="Pasos concretos recomendados, en orden de prioridad. Mínimo 1.")
    needs_clarification: bool = Field(
        default=False, description="True si falta información crítica para completar el triage."
    )
    clarification_question: Optional[str] = Field(
        default=None, description="Pregunta específica si needs_clarification es True."
    )
