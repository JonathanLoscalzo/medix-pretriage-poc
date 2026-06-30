"""
Medix Agent CLI — Strands edition
Uso: uv run medix-agent-st [--session-id ID]

Adapter delgado sobre runner.py: provee send/get_input para terminal rich.
"""

import asyncio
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

from medix.agent.langgraph.schemas import TriageOutput
from medix.agent.strands.agents import (
    make_interview_agent,
    make_triage_research_agent,
    make_triage_format_agent,
)
from medix.agent.strands.runner import run_interview, run_triage, run_followup

console = Console()

URGENCY_STYLE = {
    "EMERGENCY": ("red bold", "🚨 EMERGENCIA"),
    "URGENT": ("yellow bold", "⚠️  URGENTE"),
    "ROUTINE": ("green", "✅ RUTINA"),
}


# ── I/O callbacks para CLI ─────────────────────────────────────────────────────


async def _send(text: str, agent: str = "Enfermería") -> None:
    console.print(Panel(text, title=f"[cyan]{agent}[/cyan]", box=box.ROUNDED, border_style="cyan"))


async def _get_input() -> str | None:
    loop = asyncio.get_event_loop()
    try:
        text = await loop.run_in_executor(None, lambda: console.input("[bold green]Vos:[/bold green] ").strip())
    except KeyboardInterrupt, EOFError:
        console.print("\n[dim]Sesión terminada.[/dim]")
        sys.exit(0)
    if text.lower() in ("salir", "exit", "quit"):
        console.print("[dim]Hasta luego.[/dim]")
        sys.exit(0)
    return text or None


# ── Print de resultado de triage ───────────────────────────────────────────────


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


# ── Sesión completa ────────────────────────────────────────────────────────────


async def run_session(session_id: str) -> None:
    console.print()
    console.print(
        Panel(
            "[bold cyan]Medix — Asistente de pre-triage (Strands)[/bold cyan]\n"
            "[dim]Contame qué te pasa. Voy a hacerte algunas preguntas.\n"
            "Escribí 'salir' para terminar.[/dim]",
            box=box.ROUNDED,
        )
    )
    console.print(f"[dim]Sesión: {session_id}[/dim]")
    console.print()

    interview_agent = make_interview_agent(session_id=session_id)
    research_agent = make_triage_research_agent(session_id=session_id)
    format_agent = make_triage_format_agent()

    with console.status("[dim]Iniciando…[/dim]", spinner="dots"):
        pass  # status se muestra dentro de run_interview/run_triage

    patient_summary = await run_interview(interview_agent, _send, _get_input)

    if not patient_summary:
        console.print("[red]No se pudo completar la entrevista.[/red]")
        return

    with console.status("[dim]Analizando caso…[/dim]", spinner="dots"):
        triage_out = await run_triage(research_agent, format_agent, _send, _get_input, patient_summary)

    if triage_out:
        print_triage(triage_out)
        await run_followup(research_agent, _send, _get_input)
    else:
        console.print("[red]No se pudo completar el triage.[/red]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Medix — pre-triage conversacional (Strands)")
    parser.add_argument("--session-id", metavar="ID", help="ID de sesión para reanudar.")
    args = parser.parse_args()

    if not os.environ.get("AWS_ACCESS_KEY_ID") and not os.environ.get("AWS_PROFILE"):
        console.print("[red]Error: credenciales AWS no configuradas.[/red]")
        sys.exit(1)

    session_id = args.session_id or os.environ.get("MEDIX_SESSION_ID") or str(uuid.uuid4())
    asyncio.run(run_session(session_id))


if __name__ == "__main__":
    main()
