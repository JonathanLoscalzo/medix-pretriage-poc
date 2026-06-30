"""
Runner — lógica de sesión UI-agnóstica.

Expone run_interview() y run_triage() como corutinas async que reciben
callbacks de I/O. CLI y Telegram son adapters delgados que proveen esos
callbacks.

    send(text, agent_name)  → muestra un mensaje al usuario
    get_input()             → espera y devuelve texto del usuario (None = skip)

Las llamadas al agente (síncronas en Strands) se ejecutan en un
ThreadPoolExecutor para no bloquear el event loop.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

from medix.agent.langgraph.schemas import InterviewOutput, TriageOutput  # noqa: F401

SendFn = Callable[[str, str], Awaitable[None]]
GetInputFn = Callable[[], Awaitable[str | None]]


# ── Helpers compartidos ────────────────────────────────────────────────────────


def sanitize_message(text: str) -> str:
    """Elimina artefactos XML/structured-output que el LLM mete en message."""
    for marker in ("<parameter", "<tool", '",\n<', '",\r\n<'):
        idx = text.find(marker)
        if idx != -1:
            text = text[:idx]
    return text.strip().rstrip('",').strip()


def extract_tool_input(agent_result, tool_name: str) -> dict:
    """Lee el input del tool call desde result.message.content — más confiable que structured_output."""
    try:
        content = agent_result.message.get("content", [])
        for block in content:
            tool_use = block.get("toolUse", {})
            if tool_use.get("name") == tool_name:
                return tool_use.get("input", {})
    except Exception:
        pass
    return {}


def get_interview_output(result) -> InterviewOutput | None:
    """Extrae InterviewOutput; rescata patient_summary desde el toolUse si está vacío."""
    out: InterviewOutput | None = result.structured_output
    if out is not None and not out.patient_summary:
        tool_input = extract_tool_input(result, "InterviewOutput")
        updates = {}
        if tool_input.get("patient_summary"):
            updates["patient_summary"] = tool_input["patient_summary"]
        if not out.message and tool_input.get("message"):
            updates["message"] = tool_input["message"]
        if updates:
            out = out.model_copy(update=updates)
    return out


def extract_reasoning(agent_result) -> str | None:
    """Texto libre del agente antes del structured output — usado como 'análisis' en el panel."""
    try:
        content = agent_result.message.get("content", [])
        text_blocks = [b["text"] for b in content if "text" in b]
        return "\n".join(text_blocks) if text_blocks else None
    except Exception:
        return None


def agent_text(result) -> str:
    """
    Extrae el texto final del AgentResult de forma limpia.
    Usa el contenido del mensaje en lugar de str(result) para evitar
    representaciones internas con JSON/dicts.
    """
    text = extract_reasoning(result)
    if text and text.strip():
        return text.strip()
    return str(result).strip()


_CLARIFICATION_MARKERS = [
    "needs_clarification: true",
    "needs_clarification=true",
    "NEEDS_CLARIFICATION: TRUE",
    "needs_clarification: TRUE",
]


def research_needs_clarification(text: str) -> str | None:
    """Devuelve la pregunta si el análisis indica needs_clarification, sino None."""
    lower = text.lower()
    if not any(m.lower() in lower for m in _CLARIFICATION_MARKERS):
        return None
    import re

    # Primero: buscar formato explícito "PREGUNTA: ¿...?"
    pregunta_match = re.search(r"PREGUNTA:\s*(.+\?)", text, re.IGNORECASE)
    if pregunta_match:
        return pregunta_match.group(1).strip()

    # Fallback: buscar cualquier línea con ? limpiando artefactos JSON
    for line in reversed(text.splitlines()):
        line = line.strip()
        if "?" not in line or len(line) < 10:
            continue
        # Extraer texto dentro de comillas si es formato key: "value"
        match = re.search(r'["\']([^"\']*\?[^"\']*)["\']', line)
        if match:
            line = match.group(1)
        # Quitar prefijos tipo "PREGUNTA:" o "critical_question:"
        line = re.sub(r'^["\'\w_\s]+\s*:\s*["\']?', "", line).strip().strip("\"'")
        if line and "?" in line:
            return line
    return "¿Podés darme más información?"


# ── Loops de agente ────────────────────────────────────────────────────────────


async def run_interview(interview_agent, send: SendFn, get_input: GetInputFn) -> str:
    """
    Fase 1: entrevista conversacional.
    Loop: agente devuelve InterviewOutput(message, complete).
    Muestra message, espera input del usuario, repite hasta complete=True.
    Devuelve patient_summary.
    """
    loop = asyncio.get_event_loop()

    result = await loop.run_in_executor(
        None,
        lambda: interview_agent("Hola, iniciá la entrevista presentándote brevemente."),
    )
    output = get_interview_output(result)
    if output and output.message:
        await send(sanitize_message(output.message), "Enfermería")

    while not (output and output.complete):
        user_input = await get_input()
        if not user_input:
            continue
        result = await loop.run_in_executor(None, lambda: interview_agent(user_input))
        output = get_interview_output(result)
        if output and output.message:
            await send(sanitize_message(output.message), "Enfermería")

    return output.patient_summary if (output and output.patient_summary) else ""


async def run_triage(
    research_agent,
    format_agent,
    send: SendFn,
    get_input: GetInputFn,
    patient_summary: str,
) -> TriageOutput | None:
    """
    Fase 2: triage en dos pasos.

    2a — research_agent: llama tools médicas, produce análisis en texto libre.
         Si needs_clarification → pregunta al usuario y continúa.
    2b — format_agent: convierte el análisis a TriageOutput estructurado.

    Devuelve TriageOutput (o None si falló el formateo).
    """
    loop = asyncio.get_event_loop()

    initial_prompt = (
        f"PERFIL DEL PACIENTE:\n{patient_summary}\n\n"
        "Investigá el caso con las tools disponibles. SECUENCIA OBLIGATORIA:\n"
        "1. resolve_drug(nombre) para CADA medicamento mencionado.\n"
        "2. check_drug_interaction(drug1, drug2) para CADA par.\n"
        "3. get_drug_label(nombre) para contraindicaciones.\n"
        "4. get_drug_class(nombre) para duplicación terapéutica.\n"
        "Llamá TODAS estas tools antes de escribir tu análisis final. "
        "Si falta un dato crítico, indicalo con 'NEEDS_CLARIFICATION: TRUE' "
        "seguido de tu pregunta."
    )

    result = await loop.run_in_executor(None, lambda: research_agent(initial_prompt))

    while True:
        research_text = agent_text(result)
        clarification_q = research_needs_clarification(research_text)
        if clarification_q:
            await send(clarification_q, "Médico de guardia")
            user_answer = await get_input()
            if not user_answer:
                user_answer = "(sin respuesta)"
            result = await loop.run_in_executor(
                None,
                lambda: research_agent(f"Respuesta del paciente: {user_answer}"),
            )
            continue
        break

    # Paso 2b: formatear a TriageOutput
    format_prompt = f"Convertí el siguiente análisis médico al formato TriageOutput estructurado:\n\n{research_text}"
    format_result = await loop.run_in_executor(None, lambda: format_agent(format_prompt))

    triage_out: TriageOutput | None = format_result.structured_output
    return triage_out if isinstance(triage_out, TriageOutput) else None


async def run_followup(research_agent, send: SendFn, get_input: GetInputFn) -> None:
    """
    Fase 3 (opcional): preguntas de seguimiento después del triage.
    El research_agent recuerda el historial completo (tools + análisis)
    y puede responder dudas o profundizar en hallazgos.
    Se sale cuando el usuario manda None (timeout / vacío).
    """
    loop = asyncio.get_event_loop()

    await send(
        "¿Tenés alguna pregunta sobre el análisis? Podés preguntarme sobre los medicamentos, "
        "los riesgos encontrados o los pasos sugeridos. Mandá /stop para terminar.",
        "Médico de guardia",
    )

    while True:
        user_input = await get_input()
        if not user_input:
            break

        result = await loop.run_in_executor(
            None,
            lambda: research_agent(
                f"Pregunta de seguimiento del paciente: {user_input}\n"
                "Respondé basándote en el análisis que ya realizaste. "
                "Si la respuesta requiere buscar información adicional, usá las tools disponibles."
            ),
        )
        answer = agent_text(result)
        await send(answer, "Médico de guardia")
