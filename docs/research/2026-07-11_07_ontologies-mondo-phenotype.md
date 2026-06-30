# Ontologías médicas — MONDO, HP y anotaciones fenotípicas

**Fecha:** 2026-07-11
**Contexto:** Investigación para Fase D (ontologías) del POC Medix

---

## Estado actual de la DB

El grafo en `data/medix_ontology.db` tiene:

| Tabla | Fuente | Nodos | Edges |
|-------|--------|-------|-------|
| `Symptom` | HP (hp.json) | ~20.400 | 24.378 `HP_IS_A` |
| `Action` | MAXO (maxo.json) | ~2.000 | 2.680 `MAXO_IS_A` |
| `Disease` | DO (HumanDO.json) + MONDO (anotaciones) | ~15.000 DOID + ~200 MONDO | 12.267 `DO_IS_A` |
| `HAS_SYMPTOM` | maxo-annotations.tsv | — | ~400 |
| `HAS_TREATMENT` | maxo-annotations.tsv | — | ~400 |

**Problema actual:** hay dos sistemas de IDs de enfermedades sin linkear:
- `DOID_xxxx` — Disease Ontology, jerarquía `is_a` completa pero sin anotaciones HP
- `MONDO_xxxx` — en las anotaciones MAXO, con síntomas/tratamientos pero sin jerarquía

---

## MONDO Disease Ontology

### Qué es

MONDO integra OMIM, Orphanet, Disease Ontology (DOID), EFO, NCIt e ICD-11 en una ontología unificada. Cada nodo MONDO tiene `xrefs` a los IDs equivalentes en las otras fuentes (ej. `OMIM:157300`, `DOID:12345`, `Orphanet:519`).

- ~24.200 conceptos de enfermedad
- ~36.459 relaciones `is_a`
- ~75.000 sinónimos
- Cubre ~70% de términos con definición formal

### Archivos de descarga

| Formato | URL |
|---------|-----|
| JSON (OBOGraphs) | https://purl.obolibrary.org/obo/mondo.json |
| OWL | https://purl.obolibrary.org/obo/mondo.owl |
| OBO | https://purl.obolibrary.org/obo/mondo.obo |
| Releases | https://github.com/monarch-initiative/mondo/releases |

### Estructura del JSON (OBOGraphs)

```json
{
  "graphs": [{
    "nodes": [
      {
        "id": "http://purl.obolibrary.org/obo/MONDO_0005737",
        "lbl": "Ebola hemorrhagic fever",
        "type": "CLASS",
        "meta": {
          "definition": { "val": "..." },
          "synonyms": [{ "pred": "hasExactSynonym", "val": "Ebola virus disease" }],
          "xrefs": [
            { "val": "DOID:4325" },
            { "val": "OMIM:614370" },
            { "val": "Orphanet:319218" }
          ]
        }
      }
    ],
    "edges": [
      { "sub": "MONDO_0005737", "pred": "is_a", "obj": "MONDO_0005550" }
    ],
    "logicalDefinitionAxioms": [
      {
        "definedClassId": "MONDO_0003337",
        "genusIds": ["MONDO_0001234"],
        "restrictions": [
          { "propertyId": "RO:0002452", "fillerId": "HP:0001892" }
        ]
      }
    ]
  }]
}
```

Los `logicalDefinitionAxioms` tienen referencias a HP para definiciones formales, pero **no son anotaciones clínicas** (síntoma → frecuencia en pacientes).

---

## phenotype.hpoa — Anotaciones HP → Enfermedad

### Qué es

Archivo TSV mantenido por JAX/HPO. Es el estándar para mapear síntomas a enfermedades con evidencia y frecuencia. ~271.000 asociaciones.

### URLs

```
# PURL estable (siempre la última versión)
http://purl.obolibrary.org/obo/hp/phenotype.hpoa

# Releases versionadas
https://github.com/obophenotype/human-phenotype-ontology/releases
```

### Formato

```tsv
#database_id    disease_name              qualifier  hpo_id       reference      evidence  onset  frequency    sex  modifier  aspect  biocuration
OMIM:614370     Ebola hemorrhagic fever             HP:0001892   PMID:XXXXXXX   PCS                HP:0040281              P
```

Columnas clave:
- `database_id`: **ID OMIM o Orphanet** (no MONDO directamente)
- `hpo_id`: síntoma HP
- `frequency`: `HP:0040280` (Obligate) … `HP:0040285` (Excluded), o fracción `12/45`
- `evidence`: `IEA` (inferido), `PCS` (caso clínico publicado), `TAS` (declaración autor)
- `qualifier`: vacío o `NOT` (exclusión del síntoma)

### El problema del join

`phenotype.hpoa` usa `OMIM:614370`, pero nuestro grafo necesita `MONDO_0005737`.
El join requiere pasar por los xrefs de MONDO:

```
phenotype.hpoa: OMIM:614370 → HP:0001892
mondo.json xref: MONDO_0005737 ← exactMatch → OMIM:614370
resultado: MONDO_0005737 → HP:0001892
```

---

## Alternativa: Monarch Knowledge Graph

El **Monarch KG** (https://github.com/monarch-initiative/monarch-kg) ya tiene este join hecho y distribuye edges directos `MONDO ↔ HP` con frecuencia y evidencia. Evita tener que implementar el join manualmente.

Distribución en formato KGX (JSON/TSV), actualizado con cada release de MONDO y HP.

---

## Plan de implementación para Medix (Fase D)

### Opción A — MONDO + phenotype.hpoa (join manual)

1. Descargar `mondo.json` (~150 MB)
2. Parsear xrefs OMIM/Orphanet de cada nodo MONDO
3. Descargar `phenotype.hpoa`
4. Join: `hpoa[database_id]` → `mondo_xrefs` → `MONDO_id`
5. Cargar en LadybugDB:
   - `Disease(id=MONDO_xxx, label, definition, omim_id, orphanet_id)`
   - `HAS_PHENOTYPE(FROM Disease TO Symptom, frequency, evidence)`

**Pro:** fuente primaria, máximo control
**Contra:** join complejo, archivo grande (~150 MB)

### Opción B — Monarch KG (join ya hecho)

1. Descargar edges `mondo_hp` del Monarch KG
2. Cargar directamente en LadybugDB

**Pro:** simple, ya está curado
**Contra:** dependencia de otro proyecto, menos granularidad

### Opción C — Quedarse con lo actual + expandir anotaciones MAXO

La `maxo-annotations.tsv` actual (438 filas, 202 enfermedades) es pequeña pero curada a mano con evidencia real. Puede expandirse descargando versiones más completas del mismo archivo desde:
```
https://github.com/monarch-initiative/maxo-annotations
```

**Pro:** ya está implementado, misma estructura
**Contra:** solo cubre 202 enfermedades (muy pocas)

---

## Recomendación

Para el POC: **Opción A** con `mondo.json` + `phenotype.hpoa`.

El join se puede implementar en `loader.py` en ~50 líneas. Resultado: ~24k enfermedades con síntomas HP completos y frecuencias, directamente navegables desde el agente. Es la fuente más rica disponible libremente y el estándar de la comunidad médica.

Descarga total: ~150 MB (mondo.json) + ~10 MB (phenotype.hpoa).
