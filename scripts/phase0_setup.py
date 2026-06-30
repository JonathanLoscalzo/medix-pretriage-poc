#!/usr/bin/env python3
"""
Phase 0 — Setup de datos locales

Estructura de data/ (organizada por fuente):
  data/
    cms.gov/
      icd10cm_codes_2027.txt        ← descarga manual
    disease-ontology.org/
      HumanDO.json                  ← descarga automática (CC0)
    hpo.jax.org/
      hp.json                       ← HPO, descarga automática (CC0)
    monarchinitiative.org/
      maxo.json                     ← MAxO, descarga automática (CC-BY 4.0)
    medix.db                        ← SQLite con ICD-10

Descarga manual requerida para ICD-10:
  https://www.cms.gov/medicare/coding-billing/icd-10-codes
  → "2027-code-descriptions-tabular-order.zip"
  → extraer "Code Descriptions/icd10cm_codes_2027.txt"
  → guardar en data/cms.gov/icd10cm_codes_2027.txt

Uso:
    python scripts/phase0_setup.py
"""

import json
import sqlite3
import shutil
import logging
import urllib.request
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DB_PATH = DATA / "medix.db"
TMP_DB = "/tmp/medix.db"

# ICD-10 — descarga manual desde cms.gov
ICD10_FILE = DATA / "cms.gov" / "icd10cm_codes_2027.txt"

# Disease Ontology — University of Maryland / disease-ontology.org
DO_URL = (
    "https://raw.githubusercontent.com/DiseaseOntology/HumanDiseaseOntology/refs/heads/main/src/ontology/HumanDO.json"
)
DO_FILE = DATA / "disease-ontology.org" / "HumanDO.json"

# Human Phenotype Ontology — hpo.jax.org (Monarch Initiative / JAX)
HPO_URL = "http://purl.obolibrary.org/obo/hp.json"
HPO_FILE = DATA / "hpo.jax.org" / "hp.json"

# Medical Action Ontology — monarchinitiative.org
MAXO_URL = "http://purl.obolibrary.org/obo/maxo.json"
MAXO_FILE = DATA / "monarchinitiative.org" / "maxo.json"


# ── ICD-10 ─────────────────────────────────────────────────────────────────


def init_db(conn: sqlite3.Connection):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS icd10 (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );
    """)
    conn.commit()


def load_icd10(conn: sqlite3.Connection) -> int:
    if not ICD10_FILE.exists():
        log.warning("ICD-10 no encontrado: %s (descarga manual requerida)", ICD10_FILE)
        return 0

    rows = []
    with open(ICD10_FILE, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                rows.append(tuple(parts))

    conn.executemany("INSERT OR IGNORE INTO icd10 (code, name) VALUES (?, ?)", rows)
    conn.commit()
    log.info("ICD-10-CM: %d códigos cargados", len(rows))
    return len(rows)


# ── Ontologías ─────────────────────────────────────────────────────────────


def download_json(url: str, dest: Path, name: str) -> bool:
    """Descarga un JSON desde url → dest. Skippea si ya existe."""
    if dest.exists():
        log.info("%s: ya existe en %s, skip", name, dest)
        return True

    log.info("%s: descargando desde %s ...", name, url)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, dest)
        # validar que es JSON válido
        with open(dest, encoding="utf-8") as f:
            json.load(f)
        size_mb = dest.stat().st_size / 1_000_000
        log.info("%s: ✓ %.1f MB guardados en %s", name, size_mb, dest)
        return True
    except Exception as e:
        log.error("%s: error descargando — %s", name, e)
        if dest.exists():
            dest.unlink()
        return False


# ── Main ───────────────────────────────────────────────────────────────────


def main():
    DATA.mkdir(parents=True, exist_ok=True)

    # 1. ICD-10 → SQLite
    conn = sqlite3.connect(TMP_DB)
    init_db(conn)
    n = load_icd10(conn)
    conn.close()
    if n > 0:
        shutil.copy(TMP_DB, DB_PATH)
        log.info("DB lista en %s", DB_PATH)

    # 2. Disease Ontology — disease-ontology.org (Univ. of Maryland)
    download_json(DO_URL, DO_FILE, "Disease Ontology (DO)")

    # 3. Human Phenotype Ontology — hpo.jax.org
    download_json(HPO_URL, HPO_FILE, "HPO")

    # 4. Medical Action Ontology — monarchinitiative.org
    download_json(MAXO_URL, MAXO_FILE, "MAxO")


if __name__ == "__main__":
    main()
