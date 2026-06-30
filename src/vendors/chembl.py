"""
ChEMBL REST API client
https://www.ebi.ac.uk/chembl/api/data/docs

Base de datos química del EBI (EMBL-EBI). Más rica clínicamente que PubChem:
  - Sinónimos INN en español (INN_SPANISH), francés, etc.
  - Clasificación ATC
  - Indicaciones aprobadas (mesh_disease_term, efo_term)
  - Fase máxima de aprobación
  - Black box warning flag

Sin auth. Rate limit: ~10 req/seg (no documentado; conservador).
"""

import requests
from dataclasses import dataclass, field
from typing import Optional

BASE_URL = "https://www.ebi.ac.uk/chembl/api/data"


@dataclass
class ChEMBLCompound:
    chembl_id: str
    pref_name: str
    max_phase: Optional[str]  # "4.0" = aprobado
    first_approval: Optional[int]
    black_box_warning: bool
    atc_codes: list[str] = field(default_factory=list)
    synonyms: list[dict] = field(default_factory=list)  # [{name, type}]
    molecule_type: str = ""

    @property
    def approved(self) -> bool:
        return self.max_phase == "4.0"

    @property
    def spanish_names(self) -> list[str]:
        return [s["name"] for s in self.synonyms if s.get("type") == "INN_SPANISH"]

    @property
    def trade_names(self) -> list[str]:
        return [s["name"] for s in self.synonyms if s.get("type") == "TRADE_NAME"]

    @property
    def all_names(self) -> list[str]:
        """Todos los nombres: preferido + sinónimos."""
        names = [self.pref_name] + [s["name"] for s in self.synonyms]
        return list(dict.fromkeys(names))  # deduplica preservando orden

    def __str__(self) -> str:
        es = f" / {self.spanish_names[0]}" if self.spanish_names else ""
        phase = f" [fase {self.max_phase}]" if self.max_phase else ""
        return f"{self.pref_name}{es}{phase} ({self.chembl_id})"


@dataclass
class DrugIndication:
    mesh_id: str
    mesh_term: str
    efo_id: Optional[str]
    efo_term: Optional[str]
    max_phase: Optional[str]


def _parse_compound(data: dict) -> ChEMBLCompound:
    synonyms = [{"name": s["molecule_synonym"], "type": s["syn_type"]} for s in data.get("molecule_synonyms", [])]
    return ChEMBLCompound(
        chembl_id=data["molecule_chembl_id"],
        pref_name=data.get("pref_name") or "",
        max_phase=data.get("max_phase"),
        first_approval=data.get("first_approval"),
        black_box_warning=bool(data.get("black_box_warning")),
        atc_codes=data.get("atc_classifications", []),
        synonyms=synonyms,
        molecule_type=data.get("molecule_type", ""),
    )


class ChEMBLClient:
    """
    Cliente para la ChEMBL REST API.

    Uso:
        client = ChEMBLClient()

        # Buscar por nombre (inglés o español)
        compounds = client.search("bempedoico")     # → [ChEMBLCompound, ...]
        compounds = client.search("bempedoic acid") # mismo resultado

        # Lookup directo por ChEMBL ID
        c = client.get("CHEMBL3545313")

        # Resolver → primer resultado
        c = client.resolve("atorvastatina")

        # Indicaciones aprobadas
        indications = client.get_indications("CHEMBL1487")
    """

    def __init__(self, timeout: int = 15):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/json",
                "User-Agent": "medix/0.1",
            }
        )

    def search(self, name: str, limit: int = 5) -> list[ChEMBLCompound]:
        """
        Busca compuestos por nombre, incluyendo sinónimos en español.
        Primero intenta búsqueda exacta de sinónimo, luego búsqueda general.
        """
        name_upper = name.upper()

        # 1. Buscar en sinónimos (cubre nombres en español como "acido bempedoico")
        try:
            resp = self.session.get(
                f"{BASE_URL}/molecule",
                params={
                    "molecule_synonyms__molecule_synonym__iexact": name_upper,
                    "format": "json",
                    "limit": limit,
                },
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                results = resp.json().get("molecules", [])
                if results:
                    return [_parse_compound(r) for r in results]
        except requests.RequestException:
            pass

        # 2. Búsqueda general (nombre preferido o sinónimo parcial)
        try:
            resp = self.session.get(
                f"{BASE_URL}/molecule/search",
                params={"q": name, "format": "json", "limit": limit},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                results = resp.json().get("molecules", [])
                return [_parse_compound(r) for r in results]
        except requests.RequestException:
            pass

        return []

    def get(self, chembl_id: str) -> Optional[ChEMBLCompound]:
        """Lookup directo por ChEMBL ID (ej: CHEMBL3545313)."""
        try:
            resp = self.session.get(
                f"{BASE_URL}/molecule/{chembl_id}",
                params={"format": "json"},
                timeout=self.timeout,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return _parse_compound(resp.json())
        except requests.RequestException:
            return None

    def resolve(self, name: str) -> Optional[ChEMBLCompound]:
        """
        Devuelve el primer compuesto encontrado para un nombre.
        Equivalente a search()[0], pero más cómodo para el pipeline.
        """
        results = self.search(name, limit=1)
        return results[0] if results else None

    def get_indications(self, chembl_id: str, limit: int = 10) -> list[DrugIndication]:
        """
        Indicaciones aprobadas para un compuesto.
        Usa el endpoint drug_indication de ChEMBL.
        """
        try:
            resp = self.session.get(
                f"{BASE_URL}/drug_indication",
                params={
                    "molecule_chembl_id": chembl_id,
                    "format": "json",
                    "limit": limit,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            records = resp.json().get("drug_indications", [])
            return [
                DrugIndication(
                    mesh_id=r.get("mesh_id", ""),
                    mesh_term=r.get("mesh_disease_term", ""),
                    efo_id=r.get("efo_id"),
                    efo_term=r.get("efo_term"),
                    max_phase=r.get("max_phase_for_indication"),
                )
                for r in records
            ]
        except requests.RequestException:
            return []
