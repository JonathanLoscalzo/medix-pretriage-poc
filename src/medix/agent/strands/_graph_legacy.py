"""
Grafo Strands del agente de triage Medix.

Flujo por invocación:
  interview ──(complete=True)──▶ triage
           ╰─(complete=False)──▶ END   (el CLI agrega el HumanMessage y re-invoca)

El grafo se re-invoca en cada turno. La sesión persiste el historial de cada
agente entre invocaciones vía FileSessionManager.

Edge condition:
  Strands pasa el output del nodo anterior como string al siguiente.
  interview_agent devuelve InterviewOutput.model_dump_json() → lo parseamos
  en la condición para saber si complete=True.
"""

import json
import logging

from strands.multiagent import GraphBuilder
from strands.multiagent.graph import GraphState
from strands.multiagent.base import AgentResult

from medix.agent.langgraph.schemas import InterviewOutput
from medix.agent.strands.agents import make_interview_agent, make_triage_agent

log = logging.getLogger("medix.strands.graph")


def _get_interview_output(state: GraphState) -> InterviewOutput | None:
    """Extrae el InterviewOutput del último resultado del nodo interview."""
    node_result = state.results.get("interview")
    if node_result is None:
        return None
    agent_results = node_result.get_agent_results()
    if not agent_results:
        return None
    ar: AgentResult = agent_results[-1]
    if isinstance(ar.structured_output, InterviewOutput):
        return ar.structured_output
    try:
        data = json.loads(str(ar))
        return InterviewOutput(**data)
    except Exception:
        return None


def _interview_complete(state: GraphState) -> bool:
    """Condición de edge: ¿el interview_agent marcó complete=True?"""
    out = _get_interview_output(state)
    return out.complete if out else False


def _build_triage_input(state: GraphState) -> str:
    """
    Construye el prompt de entrada para el triage agent a partir del
    InterviewOutput del nodo interview. Incluye patient_summary explícito
    y una instrucción de qué tools usar.
    """
    out = _get_interview_output(state)
    if out and out.patient_summary:
        return (
            f"PERFIL DEL PACIENTE (recolectado por enfermería):\n{out.patient_summary}\n\n"
            "Investigá el caso completo con las tools disponibles:\n"
            "- resolve_drug para identificar cada medicamento mencionado\n"
            "- check_drug_interaction para verificar interacciones entre medicamentos\n"
            "- get_drug_label para contraindicaciones según condiciones del paciente\n"
            "- get_drug_class para detectar duplicación terapéutica\n"
            "Llamá TODAS las tools necesarias antes de concluir. "
            "Cada flag debe citar la tool y el dato exacto que encontraste."
        )
    # Fallback si patient_summary no está disponible
    return "El perfil del paciente está incompleto. Marcá needs_clarification=True e indicá qué información falta."


def build_graph(session_manager=None):
    """
    Construye y compila el grafo de triage.

    Args:
        session_manager: FileSessionManager (o None para sesión efímera).

    Returns:
        Graph compilado listo para invocar.
    """
    # Agentes sin session_manager propio — el Graph es el único orquestador
    interview_agent = make_interview_agent()
    triage_agent = make_triage_agent()

    builder = GraphBuilder()
    builder.set_graph_id("medix-triage")

    builder.add_node(interview_agent, node_id="interview")
    builder.add_node(triage_agent, node_id="triage")

    # Edge condicional: interview → triage solo si complete=True
    builder.add_edge("interview", "triage", condition=_interview_complete)

    builder.set_entry_point("interview")
    # NO reset_on_revisit — el FileSessionManager persiste el historial entre invocaciones.
    # Si reseteamos, borramos el contexto acumulado de la entrevista en cada turno.

    # Persistencia a nivel del Graph orquestador (no de los agentes individuales)
    if session_manager:
        builder.set_session_manager(session_manager)

    return builder.build()
