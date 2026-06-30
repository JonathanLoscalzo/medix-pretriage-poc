"""
Tools LangChain para el agente LangGraph.
Envuelve las funciones puras de tools_core con @tool de langchain_core.
"""

from langchain_core.tools import tool as _lc_tool
from medix.agent.tools_core import (
    resolve_drug as _resolve_drug,
    check_drug_interaction as _check_drug_interaction,
    get_drug_label as _get_drug_label,
    get_drug_class as _get_drug_class,
    get_drug_indications as _get_drug_indications,
    get_patient_info as _get_patient_info,
)

resolve_drug = _lc_tool(_resolve_drug)
check_drug_interaction = _lc_tool(_check_drug_interaction)
get_drug_label = _lc_tool(_get_drug_label)
get_drug_class = _lc_tool(_get_drug_class)
get_drug_indications = _lc_tool(_get_drug_indications)
get_patient_info = _lc_tool(_get_patient_info)

TRIAGE_TOOLS = [
    resolve_drug,
    check_drug_interaction,
    get_drug_label,
    get_drug_class,
    get_drug_indications,
    get_patient_info,
]

TOOL_MAP: dict = {t.name: t for t in TRIAGE_TOOLS}
