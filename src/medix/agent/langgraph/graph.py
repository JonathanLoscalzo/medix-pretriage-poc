"""
Grafo LangGraph del agente de triage Medix.

Flujo por invocación:
  START → interview → (completo?) → triage_react → output → END
                    ↓ (no completo)
                   END   ← el CLI agrega el HumanMessage y re-invoca

triage_react usa create_agent (langchain.agents):
  - system_prompt: TRIAGE_SYSTEM
  - response_format: TriageOutput  →  structured output integrado

Si el triage pide clarificación (needs_clarification=True), la pregunta queda
en los mensajes. El CLI la muestra y el usuario responde en la próxima invocación.
No se hace loop dentro del grafo porque necesitaría input del usuario.
"""

from langgraph.graph import StateGraph, START, END

from medix.agent.langgraph.state import MedixState
from medix.agent.langgraph.nodes import (
    interview_node,
    triage_react_node,
    output_node,
)


def _route_start(state: MedixState) -> str:
    """
    Si ya corrió el triage y espera clarificación, el CLI agregó el HumanMessage
    de respuesta — ir directo a triage_react, no pasar por interview.
    En cualquier otro caso, empezar por interview.
    """
    if state.get("triage_output") and state.get("needs_clarification"):
        return "triage_react"
    return "interview"


def _after_interview(state: MedixState) -> str:
    return "triage_react" if state.get("interview_complete") else END


def build_graph() -> StateGraph:
    graph = StateGraph(MedixState)

    graph.add_node("interview", interview_node)
    graph.add_node("triage_react", triage_react_node)
    graph.add_node("output", output_node)

    graph.add_conditional_edges(START, _route_start, {"interview": "interview", "triage_react": "triage_react"})
    graph.add_conditional_edges(
        "interview",
        _after_interview,
        {"triage_react": "triage_react", END: END},
    )
    graph.add_edge("triage_react", "output")

    return graph.compile()


medix_graph = build_graph()
