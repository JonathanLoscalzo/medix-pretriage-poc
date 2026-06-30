"""
Integration tests — ChEMBL REST API
Ejecutar con: make integration-chembl
"""

import pytest
from medix.vendors.chembl import ChEMBLClient

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def client():
    return ChEMBLClient()


def test_get_by_id(client):
    c = client.get("CHEMBL3545313")
    assert c is not None
    assert c.chembl_id == "CHEMBL3545313"
    assert "BEMPEDOIC" in c.pref_name.upper()


def test_get_not_found(client):
    c = client.get("CHEMBL0000000")
    assert c is None


def test_spanish_synonym(client):
    """bempedoico debe resolverse vía sinónimo INN_SPANISH."""
    c = client.resolve("bempedoico")
    assert c is not None
    assert c.chembl_id == "CHEMBL3545313"
    assert len(c.spanish_names) > 0


def test_search_english(client):
    results = client.search("bempedoic acid")
    assert len(results) > 0
    assert any("BEMPEDOIC" in r.pref_name.upper() for r in results)


def test_approved_flag(client):
    c = client.get("CHEMBL3545313")
    assert c.approved is True  # max_phase == "4.0"


def test_black_box_warning(client):
    c = client.get("CHEMBL3545313")
    assert isinstance(c.black_box_warning, bool)


def test_atc_codes(client):
    c = client.get("CHEMBL3545313")
    assert "C10AX15" in c.atc_codes


def test_get_indications(client):
    indications = client.get_indications("CHEMBL3545313")
    assert isinstance(indications, list)
    # solo verificamos que devuelve registros con estructura válida
    if indications:
        assert indications[0].mesh_term != "" or indications[0].efo_term is not None


def test_resolve_unknown(client):
    c = client.resolve("xyzdrugdoesnotexist99")
    assert c is None
