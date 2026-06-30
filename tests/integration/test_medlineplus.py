"""
Integration tests — MedlinePlus Web Service y MedlinePlus Connect
Ejecutar con: make integration-medlineplus
"""

import pytest
from medix.vendors.medlineplus import MedlinePlusClient, MedlinePlusConnectClient

pytestmark = pytest.mark.integration


# ── MedlinePlusClient (wsearch) ───────────────────────────────────────────────


@pytest.fixture(scope="module")
def client():
    return MedlinePlusClient()


def test_search_english(client):
    results = client.search("warfarin", lang="en", retmax=3)
    assert len(results) > 0
    assert results[0].title != ""


def test_search_spanish(client):
    results = client.search("warfarina", lang="es", retmax=3)
    assert len(results) > 0


def test_search_retmax(client):
    results = client.search("diabetes", lang="en", retmax=5)
    assert len(results) <= 5


def test_result_has_summary(client):
    results = client.search("aspirin", lang="en", retmax=1)
    assert results[0].summary != "" or results[0].snippet != ""


def test_result_has_url(client):
    results = client.search("aspirin", lang="en", retmax=1)
    assert results[0].url.startswith("https://medlineplus.gov/")


def test_search_no_results(client):
    """Término sin sentido debe retornar lista vacía sin explotar."""
    results = client.search("xyzqrstuvwxyz999", lang="en", retmax=3)
    assert isinstance(results, list)


def test_search_by_field(client):
    results = client.search_by_field("title", "diabetes", lang="en", retmax=3)
    assert isinstance(results, list)


def test_search_drug_title_boost(client):
    """search_drug debe priorizar resultados con el nombre del drug en el título."""
    results = client.search_drug("warfarin", lang="en", retmax=5)
    assert len(results) > 0
    titles = [r.title.lower() for r in results]
    # Al menos un resultado debería mencionar warfarin en título o ser sobre blood thinners
    assert any("warfarin" in t or "blood thin" in t or "anticoagul" in t for t in titles)


def test_search_drug_or_query(client):
    """OR query funciona para medicamentos con nombre genérico y de marca."""
    results = client.search('title:"ibuprofen" OR alt-title:"ibuprofen"', lang="en", retmax=3)
    assert isinstance(results, list)


# ── MedlinePlusConnectClient (connect.medlineplus.gov) ───────────────────────


@pytest.fixture(scope="module")
def connect_client():
    return MedlinePlusConnectClient()


def test_connect_drug_by_name(connect_client):
    """Buscar ibuprofen por nombre debe devolver al menos una página de drug."""
    pages = connect_client.get_drug_info("ibuprofen", lang="en")
    assert len(pages) > 0
    assert pages[0].title != ""
    assert pages[0].url.startswith("https://medlineplus.gov/")


def test_connect_drug_url_is_druginfo(connect_client):
    """La primera página debe ser la de druginfo (ASHP), no un health topic genérico."""
    pages = connect_client.get_drug_info("warfarin", lang="en")
    drug_pages = [p for p in pages if "druginfo" in p.url]
    assert len(drug_pages) > 0, "Debería devolver al menos una página druginfo/meds/"


def test_connect_drug_has_summary(connect_client):
    """La página de drug debe incluir resumen con información del medicamento."""
    pages = connect_client.get_drug_info("metformin", lang="en")
    assert any(p.summary for p in pages)


def test_connect_drug_no_match(connect_client):
    """Nombre sin sentido debe retornar lista vacía sin explotar."""
    pages = connect_client.get_drug_info("xyzqrstuvwxyz999", lang="en")
    assert isinstance(pages, list)


def test_connect_drug_by_rxcui(connect_client):
    """RxCUI 5640 = ibuprofen — debe devolver resultado."""
    pages = connect_client.get_drug_info_by_rxcui("5640", drug_name="ibuprofen", lang="en")
    assert len(pages) > 0
    assert any("druginfo" in p.url for p in pages)


def test_connect_condition_by_icd10(connect_client):
    """ICD-10 J45.909 = asthma — debe devolver health topic."""
    pages = connect_client.get_condition_info_icd10("J45.909", "Asthma", lang="en")
    assert len(pages) > 0
    assert any("asthma" in p.title.lower() or "asma" in p.title.lower() for p in pages)


def test_connect_condition_spanish(connect_client):
    """ICD-10 en español debe devolver página en español."""
    pages = connect_client.get_condition_info_icd10("J45.909", lang="es")
    assert isinstance(pages, list)  # puede ser vacío si no hay traducción, pero no explota


# ── Web Application URLs (patient-facing) ────────────────────────────────────


def test_patient_url_drug_by_name(connect_client):
    """patient_url_drug genera URL válida de /application para drug por nombre."""
    url = connect_client.patient_url_drug(drug_name="ibuprofen", lang="es")
    assert url.startswith("https://connect.medlineplus.gov/application")
    assert "ibuprofen" in url
    assert "languageCode.c=es" in url


def test_patient_url_drug_by_rxcui(connect_client):
    """patient_url_drug con RxCUI usa cs=RXCUI en la URL."""
    url = connect_client.patient_url_drug(rxcui="5640", drug_name="ibuprofen", lang="en")
    assert "2.16.840.1.113883.6.88" in url  # OID de RXCUI
    assert "5640" in url


def test_patient_url_condition_freeform(connect_client):
    """patient_url_condition sin ICD-10 genera freeform query."""
    url = connect_client.patient_url_condition(condition_name="hypertension", lang="es")
    assert url.startswith("https://connect.medlineplus.gov/application")
    assert "hypertension" in url
    assert "languageCode.c=es" in url


def test_patient_url_condition_with_icd10(connect_client):
    """patient_url_condition con ICD-10 incluye el código en la URL."""
    url = connect_client.patient_url_condition(icd10_code="I10", condition_name="Hypertension", lang="en")
    assert "2.16.840.1.113883.6.90" in url  # OID de ICD-10
    assert "I10" in url
