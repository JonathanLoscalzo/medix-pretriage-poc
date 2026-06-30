"""
Integration tests — RxNorm API
Ejecutar con: make integration-rxnorm
"""

import pytest
from medix.vendors.rxnorm import RxNormClient, TTY

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def client():
    return RxNormClient()


def test_normalize_english(client):
    rxcui, name = client.normalize("warfarin")
    assert rxcui is not None, "warfarin debería tener RxCUI"
    assert "warfarin" in name.lower()


def test_normalize_spanish(client):
    """aspirina debe resolverse a Aspirin."""
    rxcui, name = client.normalize("aspirina")
    assert rxcui is not None, "aspirina debería resolverse"
    assert rxcui == "1191" or "aspirin" in name.lower()


def test_normalize_brand_name(client):
    rxcui, name = client.normalize("Tylenol")
    assert rxcui is not None


def test_normalize_unknown(client):
    """Nombre inventado debe devolver (None, original)."""
    rxcui, name = client.normalize("xyzdrugdoesnotexist99")
    assert rxcui is None


def test_get_rxcui(client):
    rxcui = client.get_rxcui("metformin")
    assert rxcui == "6809"


def test_search_drugs(client):
    results = client.search_drugs("ibuprofen")
    assert len(results) > 0
    names = [r.name.lower() for r in results]
    assert any("ibuprofen" in n for n in names)


def test_get_drug_info(client):
    # RxTerms requiere un RxCUI de tipo clinical drug (TTY_CLINICAL), no ingrediente (IN).
    # normalize() devuelve IN, así que buscamos explícitamente un SCD.
    results = client.search_drugs("ibuprofen", tty="SCD")
    if not results:
        pytest.skip(f"no se encontraron clinical drugs (TTY={TTY['SCD']}) para ibuprofen")
    rxcui = results[0].rxcui
    info = client.get_drug_info(rxcui)
    assert info is not None
    assert info.rxcui == rxcui
