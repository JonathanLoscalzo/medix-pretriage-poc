"""
RxNorm API client (NLM)
https://lhncbc.nlm.nih.gov/RxNav/APIs/

Rol en medix:
  Normalizar el nombre que escribe el usuario → RxCUI estándar.
  Ese RxCUI se usa luego para buscar en MEDI-C (drug_indications).

  Ejemplo:
    "aspirina" | "Aspirin 500mg" | "aspirin" → RxCUI 1191
    RxCUI 1191 → MEDI-C → enfermedades tratadas

Sin auth, sin API key. Rate limit: 20 req/seg por IP.
"""

import requests
from dataclasses import dataclass, field
from typing import Optional


BASE_URL = "https://rxnav.nlm.nih.gov/REST"

# RxNorm Term Types (TTY)
# Fuente: https://www.nlm.nih.gov/research/umls/rxnorm/docs/appendix5.html
TTY = {
    # ── Ingredientes ───────────────────────────────────────────────────────
    "IN": "Ingredient",  # Fluoxetine
    "PIN": "Precise Ingredient",  # Fluoxetine Hydrochloride (sal/isómero)
    "MIN": "Multiple Ingredients",  # Fluoxetine / Olanzapine
    # ── Clinical drugs (genéricos) ─────────────────────────────────────────
    "SCDC": "Semantic Clinical Drug Component",  # Fluoxetine 4 MG/ML
    "SCDF": "Semantic Clinical Drug Form",  # Fluoxetine Oral Solution
    "SCDFP": "Semantic Clinical Drug Form Precise",
    "SCDG": "Semantic Clinical Drug Group",  # Fluoxetine Oral Product
    "SCDGP": "Semantic Clinical Drug Form Group Precise",
    "SCD": "Semantic Clinical Drug",  # Fluoxetine 4 MG/ML Oral Solution
    "GPCK": "Generic Pack",
    # ── Branded drugs ──────────────────────────────────────────────────────
    "BN": "Brand Name",  # Prozac
    "SBDC": "Semantic Branded Drug Component",  # Fluoxetine 4 MG/ML [Prozac]
    "SBDF": "Semantic Branded Drug Form",  # Fluoxetine Oral Solution [Prozac]
    "SBDFP": "Semantic Branded Drug Form Precise",
    "SBDG": "Semantic Branded Drug Group",  # Prozac Pill
    "SBD": "Semantic Branded Drug",  # Fluoxetine 4 MG/ML Oral Solution [Prozac]
    "BPCK": "Brand Name Pack",
    # ── Formas de dosificación ─────────────────────────────────────────────
    "DF": "Dose Form",  # Oral Solution
    "DFG": "Dose Form Group",  # Oral Liquid
    # ── Sinónimos ──────────────────────────────────────────────────────────
    "PSN": "Prescribable Name",
    "SY": "Synonym",
    "TMSY": "Tall Man Lettering Synonym",
}

# Tipos que RxTerms (/allinfo) acepta — requieren SCD o SBD (tienen dosis + forma)
TTY_CLINICAL = {"SCD", "SBD", "SCDF", "SBDF", "GPCK", "BPCK"}


@dataclass
class DrugConcept:
    rxcui: str
    name: str
    tty: str  # Term Type: SCD (Clinical Drug), IN (Ingredient), BN (Brand Name), etc.
    language: str = "ENG"

    def __str__(self) -> str:
        return f"{self.name} (RxCUI: {self.rxcui}, type: {self.tty})"


@dataclass
class DrugInfo:
    rxcui: str
    name: str
    ingredients: list[str] = field(default_factory=list)
    brand_names: list[str] = field(default_factory=list)
    dose_forms: list[str] = field(default_factory=list)


class RxNormClient:
    """
    Cliente para la RxNorm API.

    Uso principal: normalizar nombre de droga → RxCUI
    para poder buscar en la tabla drug_indications (MEDI-C).

        client = RxNormClient()

        # Caso más común: nombre aproximado → RxCUI
        rxcui = client.get_rxcui("aspirina")     # → "1191"
        rxcui = client.get_rxcui("Aspirin 500")  # → "1191"

        # Buscar drogas por nombre (más resultados)
        drugs = client.search_drugs("metformin")

        # Info completa de un RxCUI
        info = client.get_drug_info("860974")
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def get_rxcui(self, drug_name: str) -> Optional[str]:
        """
        Retorna el RxCUI más probable para un nombre de droga.
        Usa búsqueda aproximada (allconcepts) para tolerar variaciones.

        Returns None si no se encuentra.
        """
        # Primero búsqueda exacta
        resp = self.session.get(
            f"{BASE_URL}/rxcui.json",
            params={"name": drug_name, "allsrc": 0},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        rxcui = data.get("idGroup", {}).get("rxnormId", [])
        if rxcui:
            return rxcui[0]

        # Fallback: búsqueda aproximada
        resp2 = self.session.get(
            f"{BASE_URL}/approximateTerm.json",
            params={"term": drug_name, "maxEntries": 1},
            timeout=10,
        )
        resp2.raise_for_status()
        candidates = resp2.json().get("approximateGroup", {}).get("candidate", [])
        if candidates:
            return candidates[0].get("rxcui")

        return None

    def search_drugs(self, name: str, tty: Optional[str] = None) -> list[DrugConcept]:
        """
        Busca drogas por nombre y retorna lista de conceptos.

        Args:
            name: Nombre o parcial del medicamento
            tty:  Filtrar por Term Type (ej: "IN" = ingredient, "BN" = brand)
                  Si None, retorna todos los tipos.
        """
        resp = self.session.get(
            f"{BASE_URL}/drugs.json",
            params={"name": name},
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        concepts: list[DrugConcept] = []
        for group in data.get("drugGroup", {}).get("conceptGroup", []):
            group_tty = group.get("tty", "")
            if tty and group_tty != tty:
                continue
            for prop in group.get("conceptProperties", []):
                concepts.append(
                    DrugConcept(
                        rxcui=prop.get("rxcui", ""),
                        name=prop.get("name", ""),
                        tty=group_tty,
                        language=prop.get("language", "ENG"),
                    )
                )
        return concepts

    def get_drug_info(self, rxcui: str) -> Optional[DrugInfo]:
        """
        Retorna información completa de un medicamento por RxCUI.
        Incluye ingredientes, marcas y formas de dosificación.
        """
        resp = self.session.get(
            f"{BASE_URL}/RxTerms/rxcui/{rxcui}/allinfo.json",
            timeout=10,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json().get("RxTermsInfo", {})
        if not data:
            return None

        return DrugInfo(
            rxcui=rxcui,
            name=data.get("fullName", ""),
            ingredients=[data.get("fullGenericName", "")] if data.get("fullGenericName") else [],
            brand_names=[data.get("brandName", "")] if data.get("brandName") else [],
            dose_forms=[data.get("rxtermsDoseForm", "")] if data.get("rxtermsDoseForm") else [],
        )

    def normalize(self, drug_name: str) -> tuple[Optional[str], Optional[str]]:
        """
        Shortcut: nombre → (rxcui, nombre_normalizado)
        El nombre normalizado es el nombre canónico de RxNorm.

        Uso típico en el pipeline:
            rxcui, canonical = client.normalize("aspirina")
            # → ("1191", "Aspirin")
        """
        rxcui = self.get_rxcui(drug_name)
        if not rxcui:
            return None, None

        resp = self.session.get(
            f"{BASE_URL}/rxcui/{rxcui}/property.json",
            params={"propName": "RxNorm Name"},
            timeout=10,
        )
        resp.raise_for_status()
        props = resp.json().get("propConceptGroup", {}).get("propConcept", [])
        canonical = props[0].get("propValue") if props else drug_name

        return rxcui, canonical
