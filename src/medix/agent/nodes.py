"""
Nodos del grafo de triage.

Flujo:
  interview_node → (completo?) → triage_react_node → triage_output_node → output_node
                ↓ (no completo)
               END  (el CLI agrega el HumanMessage y re-invoca)
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path

from langchain_aws import ChatBedrockConverse
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain.agents import create_agent

from medix.agent.state import MedixState
from medix.agent.prompts import INTERVIEW_SYSTEM, TRIAGE_SYSTEM
from medix.agent.tools import TRIAGE_TOOLS
from medix.agent.schemas import InterviewOutput, TriageOutput

# ── Logging a archivo ────────────────────────────────────────────────────────

_LOG_DIR = Path(os.environ.get("MEDIX_LOG_DIR", "logs"))
_LOG_DIR.mkdir(exist_ok=True)

_session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
_log_file = _LOG_DIR / f"session_{_session_id}.jsonl"

log = logging.getLogger("medix.nodes")


def _log_event(event_type: str, data: dict) -> None:
    record = {
        "ts": datetime.now().isoformat(),
        "event": event_type,
        **data,
    }
    with open(_log_file, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ── LLMs ─────────────────────────────────────────────────────────────────────

_model_id = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-3-5-haiku-20241022-v1:0")

_llm = ChatBedrockConverse(model=_model_id, temperature=0.3)
_interview_llm = _llm.with_structured_output(InterviewOutput)

# ReAct prebuilt: el LLM decide cuántas veces llamar tools y cuándo parar.
# response_format=TriageOutput → el agente devuelve el structured output directo,
# sin necesitar un nodo separado de output.
_triage_agent = create_agent(
    model=_llm,
    tools=TRIAGE_TOOLS,
    system_prompt=TRIAGE_SYSTEM,
    response_format=TriageOutput,
)


# ── Helpers ──────────────────────────────────────────────────────────────────

_LIST_FIELDS = {"medications", "conditions", "allergies", "symptoms"}


def _merge_patient(patient: dict, extracted: dict) -> dict:
    patient = dict(patient)
    for key, value in extracted.items():
        if value is None or value == "" or value == []:
            continue
        if key in _LIST_FIELDS:
            existing: list = patient.get(key, [])
            items = value if isinstance(value, list) else [str(value)]
            seen: set = set(existing)
            new_unique = [i for i in items if i not in seen]
            patient[key] = existing + new_unique
        else:
            patient[key] = value
    return patient


def _build_patient_summary(patient: dict) -> str:
    lines: list[str] = []
    if patient.get("age"):
        lines.append(f"Edad: {patient['age']}")
    if patient.get("sex"):
        lines.append(f"Sexo: {patient['sex']}")
    if patient.get("weight_kg"):
        lines.append(f"Peso: {patient['weight_kg']} kg")
    if patient.get("height_cm"):
        lines.append(f"Talla: {patient['height_cm']} cm")
    if patient.get("pregnant"):
        lines.append("Embarazada: sí")
    if patient.get("smoker"):
        lines.append(f"Tabaco: {patient['smoker']}")
    if patient.get("exercise"):
        lines.append(f"Actividad física: {patient['exercise']}")
    if patient.get("medications"):
        lines.append(f"Medicamentos: {', '.join(patient['medications'])}")
    if patient.get("new_medication"):
        lines.append(f"Nuevo medicamento: {patient['new_medication']}")
    if patient.get("conditions"):
        lines.append(f"Condiciones: {', '.join(patient['conditions'])}")
    if patient.get("allergies"):
        lines.append(f"Alergias: {', '.join(patient['allergies'])}")
    if patient.get("symptoms"):
        lines.append(f"Síntomas: {', '.join(patient['symptoms'])}")
    if patient.get("pain_onset"):
        lines.append(f"Inicio: {patient['pain_onset']}")
    if patient.get("pain_provocation"):
        lines.append(f"Provoca/alivia: {patient['pain_provocation']}")
    if patient.get("pain_quality"):
        lines.append(f"Calidad: {patient['pain_quality']}")
    if patient.get("pain_radiation"):
        lines.append(f"Irradiación: {patient['pain_radiation']}")
    if patient.get("pain_severity"):
        lines.append(f"Severidad: {patient['pain_severity']}/10")
    if patient.get("pain_timing"):
        lines.append(f"Duración: {patient['pain_timing']}")
    if patient.get("last_meal"):
        lines.append(f"Última ingesta: {patient['last_meal']}")
    if patient.get("events_before"):
        lines.append(f"Evento previo: {patient['events_before']}")
    return "\n".join(lines) if lines else "Sin datos estructurados aún."


# ── Nodos ────────────────────────────────────────────────────────────────────


def interview_node(state: MedixState) -> dict:
    """Entrevista clínica SAMPLE + OPQRST. Devuelve hasta que interview_complete=True."""
    messages = [SystemMessage(content=INTERVIEW_SYSTEM)] + state["messages"]
    output: InterviewOutput = _interview_llm.invoke(messages)

    patient = _merge_patient(state.get("patient") or {}, output.extracted)

    _log_event(
        "interview_turn",
        {
            "complete": output.complete,
            "extracted": output.extracted,
            "patient_snapshot": patient,
        },
    )

    return {
        "messages": [AIMessage(content=output.message)],
        "patient": patient,
        "interview_complete": output.complete,
        "needs_clarification": False,
    }


def triage_react_node(state: MedixState) -> dict:
    """
    Invoca create_agent con system_prompt + response_format=TriageOutput.
    El agente corre su loop ReAct internamente y devuelve TriageOutput
    directamente en result["structured_response"] — sin nodo de output extra.
    """
    patient = state.get("patient", {})

    history_lines = []
    for m in state["messages"]:
        if isinstance(m, HumanMessage):
            history_lines.append(f"Paciente: {m.content}")
        elif isinstance(m, AIMessage) and isinstance(m.content, str):
            history_lines.append(f"Enfermero/a: {m.content}")

    triage_prompt = (
        f"PERFIL DEL PACIENTE (estructurado):\n{_build_patient_summary(patient)}\n\n"
        f"ENTREVISTA COMPLETA:\n{chr(10).join(history_lines)}\n\n"
        "Investigá el caso con las tools disponibles. "
        "Llamá todas las que sean necesarias antes de concluir."
    )

    result = _triage_agent.invoke({"messages": [HumanMessage(content=triage_prompt)]})

    # Loguear tool calls
    tools_used: list[str] = []
    for msg in result.get("messages", []):
        if isinstance(msg, AIMessage):
            for tc in getattr(msg, "tool_calls", None) or []:
                tools_used.append(tc["name"])
                _log_event("tool_call", {"tool": tc["name"], "args": tc.get("args", {})})

    output: TriageOutput = result["structured_response"]
    _log_event("triage_react_complete", {"tools_used": tools_used, **output.model_dump()})

    # Formatear para el usuario
    flag_lines = []
    for f in output.flags:
        emoji = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(f.severity, "•")
        flag_lines.append(f"{emoji} **{f.title}**: {f.detail}")
    flags_text = "\n".join(flag_lines) + "\n\n" if flag_lines else ""
    steps_text = "\n".join(f"→ {s}" for s in output.next_steps)
    visible = f"{flags_text}{output.summary}\n\n**Pasos sugeridos:**\n{steps_text}"

    new_messages: list = [AIMessage(content=visible)]
    if output.needs_clarification and output.clarification_question:
        new_messages.append(AIMessage(content=output.clarification_question))

    return {
        "messages": new_messages,
        "needs_clarification": output.needs_clarification,
        "urgency": output.urgency,
        "triage_summary": visible,
        "interview_complete": not output.needs_clarification,
        "triage_output": output.model_dump(),
    }


def output_node(state: MedixState) -> dict:
    """Nodo terminal — registra el fin de sesión."""
    _log_event(
        "session_end",
        {
            "urgency": state.get("urgency"),
            "log_file": str(_log_file),
        },
    )
    return {}
