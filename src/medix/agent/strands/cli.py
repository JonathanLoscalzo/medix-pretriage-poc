"""
Medix Agent CLI — Strands edition
Uso: uv run medix-agent-st [--session-id ID]

Flujo de dos agentes directos (mismo patrón en ambos):
  interview_agent — loop: agente devuelve message + complete=False/True
                    CLI muestra message, lee input, llama de nuevo.
  triage_agent    — loop: agente llama tools, devuelve TriageOutput.
                    Si needs_clarification=True → CLI pregunta y llama de nuevo
                    (el agente recuerda historial y tools ya llamadas via session).
"""

import sys
import os
import uuid
import argparse
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent.parent.parent / ".env")

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich import box

from medix.agent.langgraph.schemas import InterviewOutput, TriageOutput
from medix.agent.strands.agents import (
    make_interview_agent,
    make_triage_research_agent,
    make_triage_format_agent,
)

console = Console()

URGENCY_STYLE = {
    "EMERGENCY": ("red bold", "🚨 EMERGENCIA"),
    "URGENT": ("yellow bold", "⚠️  URGENTE"),
    "ROUTINE": ("green", "✅ RUTINA"),
}


def _get_input(prompt: str = "[bold green]Vos:[/bold green] ") -> str | None:
    try:
        text = console.input(prompt).strip()
    except KeyboardInterrupt, EOFError:
        console.print("\n[dim]Sesión terminada.[/dim]")
        sys.exit(0)
    if text.lower() in ("salir", "exit", "quit"):
        console.print("[dim]Hasta luego.[/dim]")
        sys.exit(0)
    return text or None


def _sanitize_message(text: str) -> str:
    """Elimina artefactos XML/structured-output que el LLM a veces mete en el message."""
    # Si el LLM incluyó tags de structured output en el mensaje, cortamos antes
    for marker in ("<parameter", "<tool", '",\n<', '",\r\n<'):
        idx = text.find(marker)
        if idx != -1:
            text = text[:idx]
    return text.strip().rstrip('",').strip()


def print_agent(text: str, agent: str = "Enfermería") -> None:
    console.print(Panel(_sanitize_message(text), title=f"[cyan]{agent}[/cyan]", box=box.ROUNDED, border_style="cyan"))


def print_triage(output: TriageOutput, reasoning: str | None = None) -> None:
    style, label = URGENCY_STYLE.get(output.urgency, ("white", output.urgency or "—"))

    flag_lines = []
    for f in output.flags:
        emoji = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(f.severity, "•")
        source = f"\n  [dim]Fuente: {f.source}[/dim]" if getattr(f, "source", None) else ""
        flag_lines.append(f"{emoji} **{f.title}**: {f.detail}{source}")

    steps = "\n".join(f"→ {s}" for s in output.next_steps)
    flags_text = "\n".join(flag_lines) + "\n\n" if flag_lines else ""
    body = f"{flags_text}{output.summary}\n\n**Pasos sugeridos:**\n{steps}"

    console.print()
    console.print(Rule("[bold]Resultado del triage[/bold]"))
    console.print()

    if reasoning:
        console.print(
            Panel(
                f"[dim]{reasoning.strip()}[/dim]",
                title="[dim]Análisis del médico[/dim]",
                box=box.MINIMAL,
                border_style="dim",
            )
        )
        console.print()

    console.print(Panel(body, title=f"[{style}]{label}[/{style}]", box=box.HEAVY, border_style=style.split()[0]))
    console.print()
    console.print("[dim]Este informe es informativo. No reemplaza la evaluación médica profesional.[/dim]")


def _extract_reasoning(agent_result) -> str | None:
    try:
        content = agent_result.message.get("content", [])
        text_blocks = [b["text"] for b in content if "text" in b]
        return "\n".join(text_blocks) if text_blocks else None
    except Exception:
        return None


def _extract_tool_input(agent_result, tool_name: str) -> dict:
    """
    Extrae el input del tool call `tool_name` desde result.message.content.
    Más confiable que result.structured_output cuando el LLM mezcla campos.
    """
    try:
        content = agent_result.message.get("content", [])
        for block in content:
            tool_use = block.get("toolUse", {})
            if tool_use.get("name") == tool_name:
                return tool_use.get("input", {})
    except Exception:
        pass
    return {}


def run_interview(interview_agent) -> str:
    """
    Fase 1: entrevista conversacional.
    El agente devuelve InterviewOutput(message, complete).
    El CLI muestra message, lee input, repite hasta complete=True.
    """
    with console.status("[dim]Iniciando…[/dim]", spinner="dots"):
        result = interview_agent("Hola, iniciá la entrevista presentándote brevemente.")

    def _get_output(res) -> InterviewOutput | None:
        # Primero intentamos structured_output, si patient_summary está vacío
        # lo completamos desde el tool call directo en el mensaje.
        out: InterviewOutput | None = res.structured_output
        if out is not None and not out.patient_summary:
            tool_input = _extract_tool_input(res, "InterviewOutput")
            if tool_input.get("patient_summary"):
                out = out.model_copy(update={"patient_summary": tool_input["patient_summary"]})
            if not out.message and tool_input.get("message"):
                out = out.model_copy(update={"message": tool_input["message"]})
        return out

    output = _get_output(result)
    if output and output.message:
        print_agent(output.message, agent="Enfermería")

    while not (output and output.complete):
        user_input = _get_input()
        if not user_input:
            continue
        with console.status("[dim]Procesando…[/dim]", spinner="dots"):
            result = interview_agent(user_input)
        output = _get_output(result)
        if output and output.message:
            print_agent(output.message, agent="Enfermería")

    return output.patient_summary if (output and output.patient_summary) else ""


_NEEDS_CLARIFICATION_MARKERS = [
    "needs_clarification: true",
    "needs_clarification=true",
    "NEEDS_CLARIFICATION: TRUE",
    "necesito más información",
    "necesito saber",
]


def _research_needs_clarification(text: str) -> str | None:
    """
    Detecta si el agente de investigación necesita más datos del paciente.
    Devuelve la pregunta si la encontró, None si el análisis está completo.
    """
    lower = text.lower()
    if not any(m.lower() in lower for m in _NEEDS_CLARIFICATION_MARKERS):
        return None
    # Intentar extraer la pregunta de las últimas líneas del análisis
    for line in reversed(text.splitlines()):
        line = line.strip()
        if "?" in line and len(line) > 10:
            return line
    return "¿Podés darme más información?"


def run_triage(research_agent, format_agent, patient_summary: str) -> None:
    """
    Fase 2: triage en dos pasos.

    2a — Investigación (sin structured output):
         El agente llama tools médicas libremente y produce un análisis en texto.
         Si falta info crítica, el análisis lo indica y el CLI pregunta al paciente.
         El agente recuerda el historial via FileSessionManager.

    2b — Formateo (structured output, sin tools):
         Un agente separado convierte el análisis de texto a TriageOutput.
         Al estar separado, no hay conflicto con StructuredOutputContext.
    """
    initial_prompt = (
        f"PERFIL DEL PACIENTE:\n{patient_summary}\n\n"
        "Investigá el caso con las tools disponibles. SECUENCIA OBLIGATORIA:\n"
        "1. resolve_drug(nombre) para CADA medicamento mencionado.\n"
        "2. check_drug_interaction(drug1, drug2) para CADA par.\n"
        "3. get_drug_label(nombre) para contraindicaciones.\n"
        "4. get_drug_class(nombre) para duplicación terapéutica.\n"
        "Llamá TODAS estas tools antes de escribir tu análisis final. "
        "Si necesitás un dato crítico faltante, indicalo explícitamente con "
        "'NEEDS_CLARIFICATION: TRUE' seguido de tu pregunta."
    )

    with console.status("[dim]Analizando caso…[/dim]", spinner="dots"):
        result = research_agent(initial_prompt)

    # Loop: si el análisis necesita más info, preguntar al paciente y continuar
    while True:
        research_text = str(result)
        clarification_q = _research_needs_clarification(research_text)

        if clarification_q:
            print_agent(clarification_q, agent="Médico de guardia")
            user_answer = _get_input()
            if not user_answer:
                user_answer = "(sin respuesta)"
            with console.status("[dim]Continuando análisis…[/dim]", spinner="dots"):
                result = research_agent(f"Respuesta del paciente: {user_answer}")
            continue
        break

    # Paso 2b: formatear el análisis como TriageOutput estructurado
    with console.status("[dim]Generando informe…[/dim]", spinner="dots"):
        format_result = format_agent(
            f"Convertí el siguiente análisis médico al formato TriageOutput estructurado:\n\n{research_text}"
        )

    triage_out: TriageOutput | None = format_result.structured_output
    if isinstance(triage_out, TriageOutput):
        print_triage(triage_out, reasoning=research_text)
    else:
        console.print("[red]Error: no se pudo formatear el resultado del triage.[/red]")


def run(session_id: str | None = None) -> None:
    session_id = session_id or os.environ.get("MEDIX_SESSION_ID") or str(uuid.uuid4())

    console.print()
    console.print(
        Panel(
            "[bold cyan]Medix — Asistente de pre-triage (Strands)[/bold cyan]\n"
            "[dim]Contame qué te pasa. Voy a hacerte algunas preguntas para entender mejor tu situación.\n"
            "Escribí 'salir' para terminar.[/dim]",
            box=box.ROUNDED,
        )
    )
    console.print(f"[dim]Sesión: {session_id}[/dim]")
    console.print()

    interview_agent = make_interview_agent(session_id=session_id)
    research_agent = make_triage_research_agent(session_id=session_id)
    format_agent = make_triage_format_agent()

    patient_summary = run_interview(interview_agent)
    run_triage(research_agent, format_agent, patient_summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="Medix — pre-triage conversacional (Strands)")
    parser.add_argument("--session-id", metavar="ID", help="ID de sesión para identificar la ejecución.")
    args = parser.parse_args()

    if not os.environ.get("AWS_ACCESS_KEY_ID") and not os.environ.get("AWS_PROFILE"):
        console.print("[red]Error: credenciales AWS no configuradas.[/red]")
        console.print("[dim]Completá el archivo .env con AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY.[/dim]")
        sys.exit(1)
    run(session_id=args.session_id)


if __name__ == "__main__":
    main()
