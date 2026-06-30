"""
Tools que el agente puede llamar durante el triage.
Wrappers de los vendors existentes, con firmas simples para el LLM.
"""

from langchain_core.tools import tool
from medix.vendors.rxnorm import RxNormClient
from medix.vendors.openfda import OpenFDAClient
from medix.vendors.chembl import ChEMBLClient
from medix.vendors.medlineplus import MedlinePlusClient

_rxnorm = RxNormClient()
_openfda = OpenFDAClient()
_chembl = ChEMBLClient()
_medlineplus = MedlinePlusClient()


@tool
def resolve_drug(name: str) -> str:
    """
    Normaliza el nombre de un medicamento a su nombre canónico.
    Intenta primero con RxNorm; si no lo encuentra, con ChEMBL.
    Útil para manejar nombres en español, marcas comerciales o typos.
    """
    _, canonical = _rxnorm.normalize(name)
    if canonical:
        return canonical
    compound = _chembl.resolve(name)
    if compound:
        return compound.pref_name
    return name  # devolver como vino si no se puede normalizar


@tool
def check_drug_interaction(drug_a: str, drug_b: str) -> str:
    """
    Busca interacciones documentadas entre dos medicamentos.
    Retorna el texto oficial FDA que describe la interacción, o un mensaje vacío.
    drug_a y drug_b deben ser nombres en inglés o nombres canónicos.
    """
    mentions = _openfda.search_interactions(drug_a, drug_b)
    if not mentions:
        mentions = _openfda.search_interactions(drug_b, drug_a)
    if not mentions:
        return f"No se encontró interacción documentada entre {drug_a} y {drug_b} en OpenFDA."
    return "\n\n".join(mentions[:2])


@tool
def get_drug_label(drug_name: str) -> str:
    """
    Obtiene el label oficial FDA de un medicamento: contraindicaciones,
    advertencias, efectos adversos y black box warning si lo tiene.
    """
    label = _openfda.get_label(drug_name)
    if not label:
        return f"No se encontró label FDA para {drug_name}."

    parts = []
    if label.has_boxed_warning:
        parts.append("⚠ BLACK BOX WARNING:\n" + label.boxed_warning[0][:500])
    if label.contraindications:
        parts.append("CONTRAINDICACIONES:\n" + label.contraindications[0][:500])
    if label.warnings:
        parts.append("ADVERTENCIAS:\n" + label.warnings[0][:500])
    if label.drug_interactions:
        parts.append("INTERACCIONES:\n" + label.drug_interactions[0][:500])

    return "\n\n".join(parts) if parts else f"Label encontrado para {drug_name} pero sin secciones relevantes."


@tool
def get_drug_class(drug_name: str) -> str:
    """
    Obtiene la clasificación ATC del medicamento (clase terapéutica).
    Útil para detectar duplicación terapéutica (dos medicamentos de la misma clase).
    """
    compound = _chembl.resolve(drug_name)
    if not compound:
        return f"No se encontró clasificación ATC para {drug_name}."
    if not compound.atc_codes:
        return f"{compound.pref_name}: sin clasificación ATC disponible."
    return f"{compound.pref_name}: ATC {', '.join(compound.atc_codes)}"


@tool
def get_drug_indications(drug_name: str) -> str:
    """
    Obtiene las indicaciones clínicas aprobadas para un medicamento (para qué enfermedades está aprobado).
    """
    compound = _chembl.resolve(drug_name)
    if not compound:
        return f"No se encontró información de indicaciones para {drug_name}."
    indications = _chembl.get_indications(compound.chembl_id, limit=5)
    if not indications:
        return f"No se encontraron indicaciones aprobadas para {compound.pref_name}."
    lines = [f"- {i.mesh_term or i.efo_term} (fase {i.max_phase})" for i in indications if i.mesh_term or i.efo_term]
    return f"{compound.pref_name} — indicaciones aprobadas:\n" + "\n".join(lines)


@tool
def get_patient_info(topic: str) -> str:
    """
    Busca información educativa sobre un medicamento o condición médica en MedlinePlus.
    Retorna un resumen en español si está disponible.
    Útil para explicarle al paciente qué es un medicamento o una condición.
    """
    results = _medlineplus.search(topic, lang="Spanish")
    if not results:
        results = _medlineplus.search(topic, lang="English")
    if not results:
        return f"No se encontró información en MedlinePlus para '{topic}'."
    first = results[0]
    return f"{first.title}: {first.snippet}"


# Lista exportable para el agente
TRIAGE_TOOLS = [
    resolve_drug,
    check_drug_interaction,
    get_drug_label,
    get_drug_class,
    get_drug_indications,
    get_patient_info,
]

# Mapa nombre → función para despachar tool calls reales
TOOL_MAP: dict = {t.name: t for t in TRIAGE_TOOLS}
