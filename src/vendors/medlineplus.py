"""
MedlinePlus Web Service client
https://medlineplus.gov/about/developers/webservices/

Retorna health topics (enfermedades, condiciones) en inglés y español.
Sin registro, sin API key. Rate limit: 85 req/min por IP.
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Literal


BASE_URL = "https://wsearch.nlm.nih.gov/ws/query"
DB_EN = "healthTopics"
DB_ES = "healthTopicsSpanish"


@dataclass
class HealthTopic:
    url: str
    rank: int
    title: str
    summary: str
    alt_titles: list[str] = field(default_factory=list)
    mesh_terms: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    snippet: str = ""

    def __str__(self) -> str:
        return f"[{self.rank}] {self.title} — {self.url}"


def _strip_html(text: str) -> str:
    """Elimina tags HTML y normaliza espacios."""
    clean = re.sub(r"<[^>]+>", "", text or "")
    return re.sub(r"\s+", " ", clean).strip()


def _parse_xml(xml_text: str) -> list[HealthTopic]:
    root = ET.fromstring(xml_text)
    topics = []
    for doc in root.findall(".//document"):
        url = doc.get("url", "")
        rank = int(doc.get("rank", 0))

        def get(name: str) -> str:
            el = doc.find(f"content[@name='{name}']")
            return _strip_html(el.text or "") if el is not None and el.text else ""

        def get_all(name: str) -> list[str]:
            return [_strip_html(el.text or "") for el in doc.findall(f"content[@name='{name}']") if el.text]

        topics.append(
            HealthTopic(
                url=url,
                rank=rank,
                title=get("title"),
                summary=get("FullSummary"),
                alt_titles=get_all("altTitle"),
                mesh_terms=get_all("mesh"),
                groups=get_all("groupName"),
                snippet=get("snippet"),
            )
        )
    return topics


class MedlinePlusClient:
    """
    Cliente para el MedlinePlus Web Service.

    Uso:
        client = MedlinePlusClient()
        topics = client.search("diabetes")
        topics_es = client.search("diabetes", lang="es")
        topics = client.search("asthma", retmax=20, rettype="topic")
    """

    def __init__(self, tool: str = "medix", email: str = ""):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "medix/0.1"})
        self._base_params = {"tool": tool}
        if email:
            self._base_params["email"] = email

    def search(
        self,
        term: str,
        lang: Literal["en", "es"] = "en",
        retmax: int = 10,
        rettype: Literal["brief", "topic", "all"] = "brief",
    ) -> list[HealthTopic]:
        """
        Busca health topics en MedlinePlus.

        Args:
            term:    Texto a buscar (ej: "diabetes", "drug interactions")
            lang:    "en" para inglés, "es" para español
            retmax:  Máximo de resultados (default 10, max recomendado 50)
            rettype: "brief" (default) | "topic" (XML completo) | "all"

        Returns:
            Lista de HealthTopic ordenados por relevancia.
        """
        params = {
            **self._base_params,
            "db": DB_ES if lang == "es" else DB_EN,
            "term": term,
            "retmax": retmax,
            "rettype": rettype,
        }
        resp = self.session.get(BASE_URL, params=params, timeout=10)
        resp.raise_for_status()
        return _parse_xml(resp.text)

    def search_by_field(
        self,
        field: Literal["title", "alt-title", "mesh", "full-summary", "group"],
        value: str,
        lang: Literal["en", "es"] = "en",
        retmax: int = 10,
    ) -> list[HealthTopic]:
        """
        Búsqueda limitada a un campo específico.
        Ej: search_by_field("mesh", "Diabetes Mellitus")
        """
        return self.search(f"{field}:{value}", lang=lang, retmax=retmax)
