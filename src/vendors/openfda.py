"""
OpenFDA Drug Label API client
https://open.fda.gov/apis/drug/label/

Rol en medix:
  Fallback cuando DDInter no tiene el par de drogas.
  Retorna el texto oficial de la FDA sobre interacciones,
  contraindicaciones y advertencias de un medicamento.

Sin auth. Rate limit: 240 req/min (1000/min con API key gratuita).
API key: https://open.fda.gov/apis/authentication/
"""

import requests
from dataclasses import dataclass
from typing import Optional

BASE_URL = "https://api.fda.gov/drug/label.json"


@dataclass
class DrugLabel:
    brand_names: list[str]
    generic_names: list[str]
    drug_interactions: list[str]  # texto libre FDA
    warnings: list[str]
    contraindications: list[str]
    boxed_warning: list[str]  # "black box warning" — más grave

    @property
    def has_interactions(self) -> bool:
        return bool(self.drug_interactions)

    @property
    def has_boxed_warning(self) -> bool:
        return bool(self.boxed_warning)

    def __str__(self) -> str:
        names = self.brand_names or self.generic_names
        return f"{', '.join(names[:2])} — interactions: {len(self.drug_interactions)}, boxed: {self.has_boxed_warning}"


def _extract(item: dict, key: str) -> list[str]:
    return item.get(key) or []


class OpenFDAClient:
    """
    Cliente para la OpenFDA Drug Label API.

    Uso:
        client = OpenFDAClient()
        label = client.get_label("warfarin")
        label = client.get_label("Aspirin", by="brand")

        # Buscar texto de interacciones
        for text in label.drug_interactions:
            print(text)
    """

    def __init__(self, api_key: Optional[str] = None):
        self.session = requests.Session()
        self._params = {}
        if api_key:
            self._params["api_key"] = api_key

    def get_label(
        self,
        drug_name: str,
        by: str = "generic",  # "generic" | "brand" | "any"
        limit: int = 1,
    ) -> Optional[DrugLabel]:
        """
        Retorna la etiqueta oficial FDA para un medicamento.

        Args:
            drug_name: Nombre del medicamento
            by:        Campo de búsqueda:
                         "generic" → openfda.generic_name
                         "brand"   → openfda.brand_name
                         "any"     → drug_interactions (texto libre)
            limit:     Número de resultados a considerar (default 1)
        """
        field_map = {
            "generic": f'openfda.generic_name:"{drug_name}"',
            "brand": f'openfda.brand_name:"{drug_name}"',
            "any": f'drug_interactions:"{drug_name}"',
        }
        params = {
            **self._params,
            "search": field_map.get(by, field_map["generic"]),
            "limit": limit,
        }

        try:
            resp = self.session.get(BASE_URL, params=params, timeout=10)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
        except requests.RequestException:
            return None

        results = resp.json().get("results", [])
        if not results:
            return None

        # Combinar todos los resultados en una sola etiqueta
        brand_names: list[str] = []
        generic_names: list[str] = []
        drug_interactions: list[str] = []
        warnings: list[str] = []
        contraindications: list[str] = []
        boxed_warning: list[str] = []

        for item in results:
            openfda = item.get("openfda", {})
            brand_names += openfda.get("brand_name", [])
            generic_names += openfda.get("generic_name", [])
            drug_interactions += _extract(item, "drug_interactions")
            warnings += _extract(item, "warnings")
            contraindications += _extract(item, "contraindications")
            boxed_warning += _extract(item, "boxed_warning")

        return DrugLabel(
            brand_names=list(dict.fromkeys(brand_names)),
            generic_names=list(dict.fromkeys(generic_names)),
            drug_interactions=drug_interactions,
            warnings=warnings,
            contraindications=contraindications,
            boxed_warning=boxed_warning,
        )

    def search_interactions(self, drug_a: str, drug_b: str) -> list[str]:
        """
        Busca menciones de drug_b en las interacciones de drug_a.
        Retorna los fragmentos de texto relevantes.
        """
        label = self.get_label(drug_a, by="generic", limit=3)
        if not label:
            return []

        mentions = []
        drug_b_lower = drug_b.lower()
        for text in label.drug_interactions:
            if drug_b_lower in text.lower():
                mentions.append(text)
        return mentions
