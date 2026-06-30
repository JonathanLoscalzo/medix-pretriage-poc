"""
Medix CLI — Triage de medicamentos
Uso: uv run medix
"""

import sys
import questionary
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box
from rich.text import Text

from medix.triage import TriageEngine, PatientProfile, TriageFlag

console = Console()

SEVERITY_STYLE = {
    "HIGH": ("red bold", "🔴"),
    "MEDIUM": ("yellow bold", "🟡"),
    "LOW": ("green", "🟢"),
    "INFO": ("dim", "ℹ️ "),
}

CATEGORY_LABEL = {
    "DDI": "Interacción",
    "CONTRAINDICATION": "Contraindicación",
    "ADVERSE": "Efecto adverso",
    "ALLERGY": "Alergia",
    "DUPLICATE": "Duplicación terapéutica",
}


def ask_list(prompt: str, hint: str = "separados por coma, Enter para omitir") -> list[str]:
    """Pregunta por una lista de ítems separados por coma."""
    raw = questionary.text(f"{prompt} ({hint}):").ask()
    if not raw or not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def collect_profile() -> PatientProfile:
    console.print()
    console.print(
        Panel(
            "[bold cyan]Medix — Pre-triage de medicamentos[/bold cyan]\n"
            "[dim]Respondé las preguntas sobre tu medicación.\n"
            "Este sistema no reemplaza la consulta médica.[/dim]",
            box=box.ROUNDED,
        )
    )
    console.print()

    medications = ask_list("💊 Medicamentos que tomás actualmente")
    if not medications:
        console.print("[yellow]Necesitás ingresar al menos un medicamento.[/yellow]")
        sys.exit(0)

    new_med_raw = questionary.text("➕ ¿Querés agregar un medicamento nuevo? (Enter para omitir):").ask()
    new_medication = new_med_raw.strip() if new_med_raw and new_med_raw.strip() else None

    conditions = ask_list("🏥 Enfermedades crónicas o condiciones")
    allergies = ask_list("⚠️  Alergias a medicamentos")
    symptoms = ask_list("🤒 Síntomas actuales")

    return PatientProfile(
        medications=medications,
        new_medication=new_medication,
        conditions=conditions,
        allergies=allergies,
        symptoms=symptoms,
    )


def print_resolved(resolved: dict) -> None:
    if not resolved:
        return
    table = Table(title="Medicamentos reconocidos", box=box.SIMPLE, show_header=True)
    table.add_column("Ingresado", style="cyan")
    table.add_column("Normalizado", style="green")
    for original, normalized in resolved.items():
        table.add_row(original, normalized or "[red]no reconocido[/red]")
    console.print(table)
    console.print()


def print_flag(flag: TriageFlag) -> None:
    style, emoji = SEVERITY_STYLE.get(flag.severity, ("white", "•"))
    category = CATEGORY_LABEL.get(flag.category, flag.category)

    title = Text()
    title.append(f"{emoji} [{flag.severity}] ", style=style)
    title.append(f"{category}: ", style="bold")
    title.append(flag.title)

    console.print(
        Panel(
            f"[dim]{flag.detail}[/dim]",
            title=title,
            box=box.ROUNDED,
            border_style=style.split()[0],  # solo el color, sin bold
        )
    )


def print_result(result) -> None:
    console.print()
    console.rule("[bold]Resultado del triage[/bold]")
    console.print()

    print_resolved(result.resolved)

    if not result.flags:
        console.print(
            Panel(
                "✅ No se detectaron interacciones ni alertas con los datos disponibles.\n"
                "[dim]Esto no garantiza ausencia de riesgo. Consultá a tu médico o farmacéutico.[/dim]",
                border_style="green",
            )
        )
        return

    if result.has_critical:
        console.print(
            Panel(
                "[red bold]⚠ Se encontraron alertas de riesgo alto. "
                "Consultá a tu médico antes de continuar con esta medicación.[/red bold]",
                border_style="red",
            )
        )
        console.print()

    for flag in result.flags:
        print_flag(flag)

    console.print()
    console.print(
        "[dim]Los datos provienen de etiquetas oficiales FDA (OpenFDA) y bases de datos de referencia.\n"
        "Este sistema es informativo — no reemplaza la evaluación médica profesional.[/dim]"
    )


def main() -> None:
    try:
        profile = collect_profile()
    except KeyboardInterrupt:
        console.print("\n[dim]Cancelado.[/dim]")
        sys.exit(0)

    console.print()
    with console.status("[bold green]Consultando bases de datos…[/bold green]"):
        engine = TriageEngine()
        result = engine.run(profile)

    print_result(result)


if __name__ == "__main__":
    main()
