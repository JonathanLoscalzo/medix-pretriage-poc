"""
Tools Strands para el agente de triage Medix.
Envuelve las funciones puras de tools_core con @tool de strands.
"""

from strands import tool as _st_tool
from medix.agent.tools_core import (
    resolve_drug as _resolve_drug,
    check_drug_interaction as _check_drug_interaction,
    get_drug_label as _get_drug_label,
    get_drug_class as _get_drug_class,
    get_drug_indications as _get_drug_indications,
    get_patient_info as _get_patient_info,
    get_drug_page_medlineplus as _get_drug_page_medlineplus,
)

resolve_drug = _st_tool(_resolve_drug)
check_drug_interaction = _st_tool(_check_drug_interaction)
get_drug_label = _st_tool(_get_drug_label)
get_drug_class = _st_tool(_get_drug_class)
get_drug_indications = _st_tool(_get_drug_indications)
get_patient_info = _st_tool(_get_patient_info)
get_drug_page_medlineplus = _st_tool(_get_drug_page_medlineplus)

TRIAGE_TOOLS = [
    resolve_drug,
    check_drug_interaction,
    get_drug_label,
    get_drug_class,
    get_drug_indications,
    get_patient_info,
    get_drug_page_medlineplus,
]
