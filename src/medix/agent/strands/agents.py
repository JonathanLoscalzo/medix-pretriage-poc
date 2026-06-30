"""
Agentes Strands para el flujo de triage Medix.

Ambos agentes usan el mismo patrón:
  - El agente produce output estructurado.
  - El CLI chequea un flag (complete / needs_clarification).
  - Si necesita más info, el CLI pregunta al usuario y llama al agente de nuevo
    con la respuesta en el mensaje (el agente recuerda el historial via session).

interview_agent — loop hasta InterviewOutput(complete=True).
triage_agent    — loop hasta TriageOutput(needs_clarification=False).
                  Usa tools médicas (OpenFDA, RxNorm, ChEMBL).
                  FileSessionManager persiste el historial entre llamadas.
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from strands import Agent
from strands.interventions import Guide, Proceed
from strands.interventions.handler import (
    InterventionHandler,
    AfterModelCallEvent,
    AfterToolCallEvent,
    BeforeInvocationEvent,
)
from strands.models import BedrockModel
from strands.session import FileSessionManager

from medix.agent.langgraph.prompts import INTERVIEW_SYSTEM, TRIAGE_SYSTEM, TRIAGE_FORMAT_SYSTEM
from medix.agent.langgraph.schemas import InterviewOutput, TriageOutput
from medix.agent.strands.tools import TRIAGE_TOOLS

_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-3-5-haiku-20241022-v1:0")

# ── Logging JSONL ─────────────────────────────────────────────────────────────

_LOG_DIR = Path(os.environ.get("MEDIX_LOG_DIR", "logs"))
_LOG_DIR.mkdir(exist_ok=True)

_session_ts = datetime.now().strftime("%Y%m%d_%H%M%S")
_log_file = _LOG_DIR / f"strands_session_{_session_ts}.jsonl"

log = logging.getLogger("medix.strands.agents")


def _log_event(event_type: str, data: dict) -> None:
    record = {"ts": datetime.now().isoformat(), "event": event_type, **data}
    with open(_log_file, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ── Callback handler para logging ─────────────────────────────────────────────


def _make_callback(agent_name: str):
    def handler(**kwargs: Any) -> None:
        if "tool_name" in kwargs and "tool_input" in kwargs:
            _log_event(
                "tool_start",
                {
                    "agent": agent_name,
                    "tool": kwargs["tool_name"],
                    "input": str(kwargs.get("tool_input", ""))[:500],
                },
            )
        elif "tool_name" in kwargs and "tool_result" in kwargs:
            _log_event(
                "tool_end",
                {
                    "agent": agent_name,
                    "tool": kwargs["tool_name"],
                    "output": str(kwargs.get("tool_result", ""))[:2000],
                },
            )
        elif "data" in kwargs and isinstance(kwargs["data"], str) and kwargs.get("complete"):
            _log_event("model_response", {"agent": agent_name, "text": kwargs["data"][:500]})

    return handler


# ── Intervention: fuerza al triage a llamar tools médicas ─────────────────────


class _ForceToolsIntervention(InterventionHandler):
    """
    Garantiza que el triage agent llame resolve_drug y check_drug_interaction
    antes de producir TriageOutput.
    """

    name = "force-triage-tools"
    REQUIRED: frozenset[str] = frozenset({"resolve_drug", "check_drug_interaction"})
    MAX_GUIDES = 2

    def __init__(self) -> None:
        self._called: set[str] = set()
        self._guides = 0

    def before_invocation(self, event: BeforeInvocationEvent, **kwargs: Any) -> Proceed:
        self._called.clear()
        self._guides = 0
        return Proceed()

    def after_tool_call(self, event: AfterToolCallEvent, **kwargs: Any) -> Proceed:
        tool_name: str = event.tool_use.get("name", "")
        if tool_name in self.REQUIRED or tool_name in {
            "get_drug_label",
            "get_drug_class",
            "get_drug_indications",
            "get_patient_info",
        }:
            self._called.add(tool_name)
            _log_event("triage_tool_called", {"tool": tool_name})
        return Proceed()

    def after_model_call(self, event: AfterModelCallEvent, **kwargs: Any) -> Guide | Proceed:
        if event.stop_response is None:
            return Proceed()
        if event.stop_response.stop_reason != "end_turn":
            return Proceed()
        missing = self.REQUIRED - self._called
        if not missing or self._guides >= self.MAX_GUIDES:
            if missing:
                log.warning("ForceTools: max retries alcanzado, tools faltantes: %s", missing)
            return Proceed()
        self._guides += 1
        tools_str = " y ".join(sorted(missing))
        _log_event("force_tools_guide", {"missing": list(missing), "retry": self._guides})
        return Guide(
            feedback=(
                f"Todavía no llamaste las tools obligatorias: {tools_str}. "
                "Llamalas ahora. NO produzcas el output final hasta haber verificado "
                "cada medicamento con resolve_drug y cada par con check_drug_interaction."
            )
        )


# ── Session manager ────────────────────────────────────────────────────────────

_SESSION_DIR = Path(os.environ.get("MEDIX_SESSION_DIR", "sessions"))


def _make_session_manager(session_id: str) -> FileSessionManager:
    _SESSION_DIR.mkdir(exist_ok=True)
    return FileSessionManager(session_id=session_id, storage_dir=str(_SESSION_DIR))


# ── Factories ──────────────────────────────────────────────────────────────────


def _model() -> BedrockModel:
    return BedrockModel(model_id=_MODEL_ID)


def make_interview_agent(session_id: str | None = None) -> Agent:
    """
    Agente entrevistador. Loop conversacional en el CLI:
    el agente devuelve InterviewOutput(message=..., complete=False/True).
    El CLI muestra message, lee input del usuario, llama al agente de nuevo.
    """
    kwargs: dict[str, Any] = dict(
        model=_model(),
        system_prompt=INTERVIEW_SYSTEM,
        structured_output_model=InterviewOutput,
        agent_id="interview",
        name="Enfermero/a de triage",
        callback_handler=_make_callback("interview"),
    )
    if session_id:
        kwargs["session_manager"] = _make_session_manager(session_id)
    return Agent(**kwargs)


def make_triage_research_agent(session_id: str | None = None) -> Agent:
    """
    Fase 2a: investiga el caso con tools (sin structured output).
    Produce texto libre con el análisis completo.
    Al separar la investigación del formateo, el LLM puede llamar
    las tools médicas sin que StructuredOutputContext interfiera.
    Si necesita info → needs_clarification=True en texto: el CLI lo detecta.
    """
    kwargs: dict[str, Any] = dict(
        model=_model(),
        system_prompt=TRIAGE_SYSTEM,
        tools=TRIAGE_TOOLS,
        agent_id="triage",
        name="Médico de guardia",
        callback_handler=_make_callback("triage"),
    )
    if session_id:
        kwargs["session_manager"] = _make_session_manager(session_id)
    return Agent(**kwargs)


def make_triage_format_agent() -> Agent:
    """
    Fase 2b: toma el análisis de texto y lo convierte a TriageOutput estructurado.
    Sin tools, sin session — solo formateo determinístico.
    """
    return Agent(
        model=_model(),
        system_prompt=TRIAGE_FORMAT_SYSTEM,
        structured_output_model=TriageOutput,
        agent_id="triage_format",
        name="Formateador",
        callback_handler=None,
    )
