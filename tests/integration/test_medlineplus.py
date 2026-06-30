"""
Integration tests — MedlinePlus Web Service
Ejecutar con: make integration-medlineplus
"""

import pytest
from medix.vendors.medlineplus import MedlinePlusClient

pytestmark = pytest.mark.integration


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


def test_search_no_results(client):
    """Término sin sentido debe retornar lista vacía sin explotar."""
    results = client.search("xyzqrstuvwxyz999", lang="en", retmax=3)
    assert isinstance(results, list)


def test_search_by_field(client):
    results = client.search_by_field("title", "diabetes", lang="en", retmax=3)
    assert isinstance(results, list)
