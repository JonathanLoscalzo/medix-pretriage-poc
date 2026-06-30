"""
Medix Agent CLI — Triage conversacional
Uso: uv run medix-agent

El agente conduce la entrevista (SAMPLE + OPQRST) y hace el triage
cuando tiene suficiente contexto.
"""

import sys
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent.parent / ".env")

from langchain_core.messages import HumanMessage, AIMessage
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich import box

from medix.agent.langgraph.graph import medix_graph
from medix.agent.langgraph.state import MedixState

console = Console()

URGENCY_STYLE = {
    "EMERGENCY": ("red bold", "🚨 EMERGENCIA"),
    "URGENT": ("yellow bold", "⚠️  URGENTE"),
    "ROUTINE": ("green", "✅ RUTINA"),
}


def print_agent(text: str) -> None:
    console.print(Panel(text, title="[cyan]Medix[/cyan]", box=box.ROUNDED, border_style="cyan"))


def print_triage(summary: str, urgency: str) -> None:
    style, label = URGENCY_STYLE.get(urgency, ("white", urgency or "—"))
    console.print()
    console.print(Rule("[bold]Resultado del triage[/bold]"))
    console.print()
    console.print(
        Panel(
            summary,
            title=f"[{style}]{label}[/{style}]",
            box=box.HEAVY,
            border_style=style.split()[0],
        )
    )
    console.print()
    console.print("[dim]Este informe es informativo. No reemplaza la evaluación médica profesional.[/dim]")


def run() -> None:
    console.print()
    console.print(
        Panel(
            "[bold cyan]Medix — Asistente de pre-triage[/bold cyan]\n"
            "[dim]Contame qué te pasa. Voy a hacerte algunas preguntas para entender mejor tu situación.\n"
            "Escribí 'salir' para terminar.[/dim]",
            box=box.ROUNDED,
        )
    )
    console.print()

    # Estado inicial
    state: MedixState = {
        "messages": [],
        "patient": {},
        "interview_complete": False,
        "needs_clarification": False,
        "urgency": None,
        "triage_summary": None,
        "triage_output": None,
    }

    # Mensaje de apertura del agente
    result = medix_graph.invoke(state)
    state = result

    # Mostrar primera pregunta del agente
    last_ai = next(
        (m.content for m in reversed(state["messages"]) if isinstance(m, AIMessage)),
        "Hola, ¿en qué te puedo ayudar hoy?",
    )
    print_agent(last_ai)

    # Loop conversacional
    while True:
        # Si ya terminó el triage
        if state.get("triage_summary") and not state.get("needs_clarification"):
            print_triage(state["triage_summary"], state.get("urgency", "ROUTINE"))
            break

        # Input del usuario
        try:
            user_input = console.input("[bold green]Vos:[/bold green] ").strip()
        except KeyboardInterrupt, EOFError:
            console.print("\n[dim]Sesión terminada.[/dim]")
            sys.exit(0)

        if user_input.lower() in ("salir", "exit", "quit"):
            console.print("[dim]Hasta luego.[/dim]")
            sys.exit(0)

        if not user_input:
            continue

        # Agregar mensaje del usuario al estado
        state["messages"] = list(state["messages"]) + [HumanMessage(content=user_input)]

        # Invocar el grafo con el estado actualizado
        with console.status("[dim]Procesando…[/dim]", spinner="dots"):
            result = medix_graph.invoke(state)
        state = result

        # Mostrar respuesta del agente
        last_ai = next(
            (m.content for m in reversed(state["messages"]) if isinstance(m, AIMessage)),
            None,
        )
        if last_ai:
            print_agent(last_ai)


def main() -> None:
    # Verificar credenciales AWS
    if not os.environ.get("AWS_ACCESS_KEY_ID") and not os.environ.get("AWS_PROFILE"):
        console.print("[red]Error: credenciales AWS no configuradas.[/red]")
        console.print("[dim]Completá el archivo .env con AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY.[/dim]")
        sys.exit(1)
    run()


if __name__ == "__main__":
    main()
