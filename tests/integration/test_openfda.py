"""
Integration tests — OpenFDA Drug Label API
Ejecutar con: make integration-openfda
"""

import pytest
from medix.vendors.openfda import OpenFDAClient

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def client():
    return OpenFDAClient()


def test_get_label_generic(client):
    label = client.get_label("warfarin")
    assert label is not None
    assert label.has_interactions, "warfarin debe tener sección de interacciones"


def test_get_label_brand(client):
    # Lipitor es más confiable que Coumadin en el índice de OpenFDA por brand
    label = client.get_label("Lipitor", by="brand")
    assert label is not None


def test_get_label_any(client):
    label = client.get_label("metformin", by="any")
    assert label is not None


def test_label_not_found(client):
    label = client.get_label("xyzdrugdoesnotexist99")
    assert label is None


def test_boxed_warning(client):
    """warfarin tiene black box warning."""
    label = client.get_label("warfarin")
    assert label is not None
    assert label.has_boxed_warning


def test_search_interactions(client):
    snippets = client.search_interactions("warfarin", "aspirin")
    assert len(snippets) > 0, "warfarin+aspirin debería tener interacciones documentadas"
    combined = " ".join(snippets).lower()
    assert "aspirin" in combined or "salicylate" in combined


def test_search_interactions_unknown_drug(client):
    """Si el drug_a no existe, retorna lista vacía sin explotar."""
    snippets = client.search_interactions("xyzdrugdoesnotexist99", "aspirin")
    assert isinstance(snippets, list)
