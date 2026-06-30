"""
Lógica pura de las tools de triage — sin decorator de ningún framework.
Cada implementación (langgraph/, strands/) importa estas funciones
y las envuelve con su propio @tool.
"""

from medix.vendors.rxnorm import RxNormClient
from medix.vendors.openfda import OpenFDAClient
from medix.vendors.chembl import ChEMBLClient
from medix.vendors.medlineplus import MedlinePlusClient, MedlinePlusConnectClient

_rxnorm = RxNormClient()
_openfda = OpenFDAClient()
_chembl = ChEMBLClient()
_medlineplus = MedlinePlusClient()
_mlp_connect = MedlinePlusConnectClient()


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
    return name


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


def get_drug_indications(drug_name: str) -> str:
    """
    Obtiene las indicaciones clínicas aprobadas para un medicamento.
    """
    compound = _chembl.resolve(drug_name)
    if not compound:
        return f"No se encontró información de indicaciones para {drug_name}."
    indications = _chembl.get_indications(compound.chembl_id, limit=5)
    if not indications:
        return f"No se encontraron indicaciones aprobadas para {compound.pref_name}."
    lines = [f"- {i.mesh_term or i.efo_term} (fase {i.max_phase})" for i in indications if i.mesh_term or i.efo_term]
    return f"{compound.pref_name} — indicaciones aprobadas:\n" + "\n".join(lines)


def get_patient_info(topic: str) -> str:
    """
    Busca información educativa sobre una condición médica o medicamento en MedlinePlus.
    Retorna resumen en español si está disponible, inglés como fallback.
    Incluye la URL del artículo para compartir con el paciente.

    Para condiciones: buscar por nombre (ej: "diabetes", "hypertension").
    Para medicamentos: busca en health topics — para la página específica del
    medicamento (dosis, efectos, etc.) usar get_drug_page_medlineplus.
    """
    # Intentar primero en español
    results = _medlineplus.search(topic, lang="es", retmax=3)
    if not results:
        results = _medlineplus.search(topic, lang="en", retmax=3)
    if not results:
        return f"No se encontró información en MedlinePlus para '{topic}'."
    first = results[0]
    out = f"{first.title}\nURL: {first.url}"
    text = first.summary or first.snippet
    if text:
        # strip HTML tags simply
        import re

        clean = re.sub(r"<[^>]+>", "", text)[:400]
        out += f"\nResumen: {clean}"
    return out


def get_drug_page_medlineplus(drug_name: str) -> str:
    """
    Busca la página oficial de información de un medicamento en MedlinePlus.

    Usa MedlinePlus Connect con el nombre del medicamento para obtener la página
    de información para pacientes (ASHP), que incluye: usos, efectos secundarios,
    precauciones especiales, dosificación e instrucciones de almacenamiento.

    Llamar para CADA medicamento mencionado en el caso (actual y nuevo solicitado).
    También llamar cuando el paciente pregunta sobre un medicamento específico.

    Args:
        drug_name: Nombre del medicamento (genérico o de marca, en inglés o español)

    Returns:
        Página(s) de MedlinePlus con título, URL y descripción breve.
        La URL es el recurso principal para compartir con el paciente.
    """
    # Primero intentar en inglés (mejor cobertura por nombre de texto)
    pages = _mlp_connect.get_drug_info(drug_name, lang="en")

    # URL del Web Application para compartir con el paciente (HTML legible)
    patient_url = _mlp_connect.patient_url_drug(drug_name=drug_name, lang="es")

    if not pages:
        return (
            f"No se encontró página específica de '{drug_name}' en MedlinePlus.\nPágina para el paciente: {patient_url}"
        )

    # Filtrar solo páginas de druginfo (no health topics genéricos)
    drug_pages = [p for p in pages if "druginfo" in p.url]
    display = drug_pages if drug_pages else pages[:2]

    lines = [f"Información de '{drug_name}' en MedlinePlus:"]
    for p in display[:2]:
        lines.append(f"\n  📄 {p.title}")
        lines.append(f"     URL artículo: {p.url}")
        if p.summary:
            lines.append(f"     Resumen: {p.summary[:300]}")
    lines.append(f"\n  🔗 Página para el paciente (español): {patient_url}")
    return "\n".join(lines)
