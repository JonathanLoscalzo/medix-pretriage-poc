"""
MedlinePlus clients:

1. MedlinePlusClient — Web Service (wsearch.nlm.nih.gov/ws/query)
   Health topics (enfermedades, condiciones). Rate limit: 85 req/min.

2. MedlinePlusConnectClient — Connect API (connect.medlineplus.gov/service)
   Drug information pages (ASHP), condition info por ICD-10/SNOMED, lab tests.
   Rate limit: 100 req/min. No API key. JSON output.
   https://medlineplus.gov/medlineplus-connect/web-service/
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Literal


BASE_URL = "https://wsearch.nlm.nih.gov/ws/query"
DB_EN = "healthTopics"
DB_ES = "healthTopicsSpanish"

# MedlinePlus Connect
CONNECT_URL = "https://connect.medlineplus.gov/service"
CONNECT_APP_URL = "https://connect.medlineplus.gov/application"
# OID para sistemas de código
_CS_RXCUI = "2.16.840.1.113883.6.88"
_CS_NDC = "2.16.840.1.113883.6.69"
_CS_ICD10 = "2.16.840.1.113883.6.90"
_CS_ICD9 = "2.16.840.1.113883.6.103"
_CS_SNOMED = "2.16.840.1.113883.6.96"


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

    def search_drug(
        self,
        drug_name: str,
        lang: Literal["en", "es"] = "en",
        retmax: int = 5,
    ) -> list[HealthTopic]:
        """
        Busca health topics relacionados a un medicamento.

        Construye una query con boost de título y sinónimos:
          title:"<drug>" OR alt-title:"<drug>"
        si no hay resultados, cae a búsqueda libre.

        Para la página específica del medicamento (ASHP) usar
        MedlinePlusConnectClient.get_drug_info().

        Args:
            drug_name: Nombre del medicamento (genérico o de marca)
            lang: "en" | "es"
            retmax: Máximo de resultados

        Returns:
            Health topics de MedlinePlus que mencionan el medicamento.
        """
        # Query con boost a título y alt-title
        boosted = f'title:"{drug_name}" OR alt-title:"{drug_name}"'
        results = self.search(boosted, lang=lang, retmax=retmax)
        if not results:
            results = self.search(drug_name, lang=lang, retmax=retmax)
        return results


# ── MedlinePlus Connect ────────────────────────────────────────────────────────


@dataclass
class DrugPage:
    title: str
    url: str
    summary: str = ""

    def __str__(self) -> str:
        return f"{self.title} — {self.url}"


class MedlinePlusConnectClient:
    """
    Cliente para MedlinePlus Connect API.

    Permite buscar:
      - Información de medicamentos por nombre, RxCUI o NDC
      - Información de condiciones por ICD-10, ICD-9 o SNOMED CT

    La información de medicamentos (ASHP) es copyrighted: solo devolvemos
    título, URL y un resumen breve. No reproducir el contenido completo.

    Uso:
        client = MedlinePlusConnectClient()
        drugs = client.get_drug_info("ibuprofen")
        drugs = client.get_drug_info_by_rxcui("5640")
        condition = client.get_condition_info_icd10("J45.909")
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "medix/0.1"})

    def _get_json(self, params: dict) -> dict:
        params["knowledgeResponseType"] = "application/json"
        resp = self.session.get(CONNECT_URL, params=params, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def _parse_entries(self, data: dict) -> list[DrugPage]:
        entries = data.get("feed", {}).get("entry", []) or []
        results = []
        for e in entries:
            title = e.get("title", {}).get("_value", "")
            links = e.get("link", [])
            url = links[0].get("href", "") if links else ""
            # Limpiar HTML del summary
            raw_summary = e.get("summary", {}).get("_value", "")
            summary = _strip_html(raw_summary)[:400]
            results.append(DrugPage(title=title, url=url, summary=summary))
        return results

    def get_drug_info(
        self,
        drug_name: str,
        lang: Literal["en", "es"] = "en",
    ) -> list[DrugPage]:
        """
        Busca páginas de información de medicamentos por nombre en texto libre.

        Usa el sistema de código NDC con text fallback (inglés solamente para
        búsqueda por nombre; para español se necesita RxCUI o NDC numérico).

        Args:
            drug_name: Nombre del medicamento (genérico o de marca)
            lang: "en" | "es"

        Returns:
            Lista de DrugPage con título, URL y resumen breve.
        """
        params = {
            "mainSearchCriteria.v.cs": _CS_NDC,
            "mainSearchCriteria.v.dn": drug_name,
            "informationRecipient.languageCode.c": lang,
        }
        data = self._get_json(params)
        return self._parse_entries(data)

    def get_drug_info_by_rxcui(
        self,
        rxcui: str,
        drug_name: str = "",
        lang: Literal["en", "es"] = "en",
    ) -> list[DrugPage]:
        """
        Busca información de medicamentos por RxCUI (mejor resultado).

        Args:
            rxcui: RxNorm CUI del medicamento (ej: "5640" para ibuprofen)
            drug_name: Nombre opcional para mejorar el match
            lang: "en" | "es"

        Returns:
            Lista de DrugPage con título, URL y resumen breve.
        """
        params = {
            "mainSearchCriteria.v.cs": _CS_RXCUI,
            "mainSearchCriteria.v.c": rxcui,
            "informationRecipient.languageCode.c": lang,
        }
        if drug_name:
            params["mainSearchCriteria.v.dn"] = drug_name
        data = self._get_json(params)
        return self._parse_entries(data)

    # ── Patient-facing URLs (Web Application) ────────────────────────────────

    def patient_url_drug(
        self,
        drug_name: str = "",
        rxcui: str = "",
        lang: Literal["en", "es"] = "en",
    ) -> str:
        """
        Genera la URL de MedlinePlus Connect Web Application para un medicamento.

        Esta URL abre una página HTML legible por el paciente — ideal para
        incluir en el informe de triage como recurso para compartir.

        Prioriza RxCUI (mejor match); cae a nombre de texto si no hay código.

        Args:
            drug_name: Nombre del medicamento
            rxcui: RxNorm CUI (ej: "5640" para ibuprofen)
            lang: "en" | "es"

        Returns:
            URL del Web Application de MedlinePlus Connect para ese medicamento.
        """
        params: dict[str, str] = {
            "informationRecipient.languageCode.c": lang,
        }
        if rxcui:
            params["mainSearchCriteria.v.cs"] = _CS_RXCUI
            params["mainSearchCriteria.v.c"] = rxcui
            if drug_name:
                params["mainSearchCriteria.v.dn"] = drug_name
        else:
            # Text-only: requiere code system NDC para que Connect sepa que es drug
            params["mainSearchCriteria.v.cs"] = _CS_NDC
            params["mainSearchCriteria.v.dn"] = drug_name

        from urllib.parse import urlencode

        return f"{CONNECT_APP_URL}?{urlencode(params)}"

    def patient_url_condition(
        self,
        condition_name: str = "",
        icd10_code: str = "",
        lang: Literal["en", "es"] = "en",
    ) -> str:
        """
        Genera la URL de MedlinePlus Connect Web Application para una condición.

        Soporta freeform (solo nombre) o con código ICD-10.

        Args:
            condition_name: Nombre de la condición en texto libre
            icd10_code: Código ICD-10-CM (ej: "J45.909")
            lang: "en" | "es"

        Returns:
            URL del Web Application de MedlinePlus Connect para esa condición.
        """
        params: dict[str, str] = {
            "informationRecipient.languageCode.c": lang,
        }
        if icd10_code:
            params["mainSearchCriteria.v.cs"] = _CS_ICD10
            params["mainSearchCriteria.v.c"] = icd10_code
            if condition_name:
                params["mainSearchCriteria.v.dn"] = condition_name
        else:
            # Freeform: Connect usa el search engine de MedlinePlus
            params["mainSearchCriteria.v.dn"] = condition_name

        from urllib.parse import urlencode

        return f"{CONNECT_APP_URL}?{urlencode(params)}"

    def get_condition_info_icd10(
        self,
        icd10_code: str,
        condition_name: str = "",
        lang: Literal["en", "es"] = "en",
    ) -> list[DrugPage]:
        """
        Busca información de condiciones/diagnósticos por código ICD-10-CM.

        Args:
            icd10_code: Código ICD-10-CM (ej: "J45.909" para asma)
            condition_name: Nombre opcional de la condición
            lang: "en" | "es"

        Returns:
            Lista de páginas de salud MedlinePlus relacionadas.
        """
        params = {
            "mainSearchCriteria.v.cs": _CS_ICD10,
            "mainSearchCriteria.v.c": icd10_code,
            "informationRecipient.languageCode.c": lang,
        }
        if condition_name:
            params["mainSearchCriteria.v.dn"] = condition_name
        data = self._get_json(params)
        return self._parse_entries(data)
