.PHONY: help install phase0 \
        integration-rxnorm integration-openfda integration-medlineplus integration-chembl integration \
        run-cli run-agent run-telegram lint test clean

help:
	@echo ""
	@echo "  Medix POC"
	@echo ""
	@echo "  make install             Instala dependencias con uv"
	@echo "  make phase0              Carga ICD-10 en SQLite local"
	@echo "  make integration-rxnorm      Tests de integración — RxNorm API"
	@echo "  make integration-openfda     Tests de integración — OpenFDA API"
	@echo "  make integration-medlineplus Tests de integración — MedlinePlus API"
	@echo "  make integration-chembl      Tests de integración — ChEMBL API"
	@echo "  make integration             Todos los tests de integración"
	@echo "  make run-cli             Triage por CLI"
	@echo "  make run-agent           Agente conversacional"
	@echo "  make run-telegram        Bot de Telegram"
	@echo "  make lint                Ruff"
	@echo "  make test                Pytest (excluye integración)"
	@echo "  make clean               Limpia cache"
	@echo ""

# ── Setup ──────────────────────────────────────

install:
	uv sync --all-groups

# ── Data ───────────────────────────────────────

phase0: install
	uv run python scripts/phase0_setup.py

# ── Interfaces ─────────────────────────────────

run-cli: install
	uv run python -m src.interfaces.cli

run-agent: install
	uv run python -m src.interfaces.agent

run-telegram: install
	uv run python -m src.interfaces.telegram_bot

# ── Integration tests (tocan APIs reales) ──────

integration-rxnorm: install
	uv run pytest tests/integration/test_rxnorm.py -v -m integration

integration-openfda: install
	uv run pytest tests/integration/test_openfda.py -v -m integration

integration-medlineplus: install
	uv run pytest tests/integration/test_medlineplus.py -v -m integration

integration-chembl: install
	uv run pytest tests/integration/test_chembl.py -v -m integration

integration: install
	uv run pytest tests/integration/ -v -m integration

# ── Dev ────────────────────────────────────────

lint: install
	uv run ruff check src/ scripts/

test: install
	uv run pytest tests/ -v

clean:
	rm -rf __pycache__ .ruff_cache .pytest_cache
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
