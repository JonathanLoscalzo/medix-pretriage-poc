"""
PubChem PUG REST API client
https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest

Base de datos química del NCBI. No da interacciones clínicas.
Útil para:
  - Resolver nombres de compuestos que RxNorm no reconoce
    (suplementos, herbales, OTC con nombres comerciales raros)
  - Obtener sinónimos para mejorar el matching de nombres
  - Obtener CID como identificador universal de compuesto

Sin auth. Rate limit: 5 req/seg.
"""

import requests
from dataclasses import dataclass, field
from typing import Optional

BASE_URL = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"


@dataclass
class Compound:
    cid: int
    name: str  # nombre canónico
    synonyms: list[str] = field(default_factory=list)
    formula: str = ""
    iupac: str = ""

    def __str__(self) -> str:
        return f"{self.name} (CID: {self.cid})"


class PubChemClient:
    """
    Cliente para la PubChem PUG REST API.

    Uso:
        client = PubChemClient()

        # Obtener CID desde nombre (incluyendo nombres en español)
        cid = client.get_cid("aspirina")      # → 2244
        cid = client.get_cid("ácido fólico")  # → 6037

        # Sinónimos — útil para matching de nombres alternativos
        syns = client.get_synonyms("ibuprofen")

        # Lookup completo
        compound = client.get_compound("melatonina")
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def get_cid(self, name: str) -> Optional[int]:
        """Retorna el CID de PubChem para un nombre de compuesto."""
        try:
            resp = self.session.get(
                f"{BASE_URL}/compound/name/{requests.utils.quote(name)}/cids/JSON",
                timeout=10,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            cids = resp.json().get("IdentifierList", {}).get("CID", [])
            return cids[0] if cids else None
        except requests.RequestException:
            return None

    def get_synonyms(self, name: str) -> list[str]:
        """
        Retorna todos los sinónimos conocidos para un compuesto.
        Incluye nombres comerciales, nombres en otros idiomas, CAS numbers.
        """
        cid = self.get_cid(name)
        if not cid:
            return []
        try:
            resp = self.session.get(
                f"{BASE_URL}/compound/cid/{cid}/synonyms/JSON",
                timeout=10,
            )
            resp.raise_for_status()
            syns = resp.json().get("InformationList", {}).get("Information", [])
            return syns[0].get("Synonym", []) if syns else []
        except requests.RequestException:
            return []

    def get_compound(self, name: str) -> Optional[Compound]:
        """
        Retorna información básica de un compuesto.
        Incluye CID, nombre canónico, fórmula e IUPAC name.
        """
        cid = self.get_cid(name)
        if not cid:
            return None

        try:
            resp = self.session.get(
                f"{BASE_URL}/compound/cid/{cid}/property/MolecularFormula,IUPACName/JSON",
                timeout=10,
            )
            resp.raise_for_status()
            props = resp.json().get("PropertyTable", {}).get("Properties", [{}])[0]
        except requests.RequestException:
            props = {}

        synonyms = self.get_synonyms(name)
        canonical = synonyms[0] if synonyms else name

        return Compound(
            cid=cid,
            name=canonical,
            synonyms=synonyms[:20],  # los primeros 20 son suficientes
            formula=props.get("MolecularFormula", ""),
            iupac=props.get("IUPACName", ""),
        )
