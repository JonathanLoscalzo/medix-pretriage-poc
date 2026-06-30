# Phase 0 — Data Sources & Decisiones

**Fecha**: 2026-07-10
**Autor**: Jonathan Loscalzo
**Estado**: En progreso

---

## Datasets seleccionados

### 1. DDInter 2.0 — Principal DDI dataset

| Campo | Valor |
|---|---|
| URL | https://ddinter2.scbdd.com |
| Licencia | CC BY-NC-SA 4.0 |
| Descarga | Manual (registro gratuito) |
| Formato | CSV / SQLite |
| Registros | 302,516 DDI + 8,359 DDSI + 857 DFI |
| Severidad | Minor / Moderate / Major |
| Columnas clave | Drug_A, Drug_B, Level, Mechanism, Management |

**Por qué**: Es el dataset más completo con mecanismos y recomendaciones de manejo ya redactados. Tiene clasificación de severidad estandarizada. Licencia libre para investigación.

**Limitación**: Requiere registro manual. Principalmente en inglés.

**Paper de referencia**: [DDInter 2.0 (NAR 2025)](https://academic.oup.com/nar/article/53/D1/D1356/7740584)

---

### 2. TWOSIDES — Señales estadísticas FDA FAERS

| Campo | Valor |
|---|---|
| URL | https://nsides.io |
| Licencia | Creative Commons |
| Descarga | Directa (wget) |
| Formato | CSV comprimido (.xz) |
| Registros | 4,576,287 pares DDI |
| Columnas clave | drug_name_1, drug_name_2, condition_meddra_name, prr |

**Por qué**: Complementa DDInter con señales minadas del sistema de farmacovigilancia de la FDA. Útil para interacciones raras o no documentadas.

**Limitación**: Son señales estadísticas, no validación clínica. No tiene severidad clasificada. Se usa como fallback.

**Descarga**:
```bash
wget http://tatonettilab.org/resources/nsides/TWOSIDES.csv.xz
cd data/twosides && xz -d TWOSIDES.csv.xz
```

---

### 3. ICD-10-CM 2025 — Clasificación de enfermedades

| Campo | Valor |
|---|---|
| URL | https://www.cms.gov/medicare/coding-billing/icd-10-codes |
| Licencia | Público (CMS/CDC) |
| Descarga | Directa (ZIP) |
| Formato | TXT (código + descripción) |
| Registros | ~95,000 códigos |

**Por qué**: Estándar internacional para codificación de diagnósticos. Permite mapear condiciones del paciente a códigos estructurados. Útil para DDSI (Drug-Disease-Symptom Interactions) de DDInter.

**Limitación**: Inglés únicamente. Para español se puede usar CIE-10 (versión OPS/OMS).

---

### 4. OpenFDA Drug Label API — Runtime lookup

| Campo | Valor |
|---|---|
| URL | https://open.fda.gov/apis/drug/label/ |
| Licencia | Público |
| Auth | No requerida (240 req/min) / API key gratis (1000 req/min) |
| Formato | JSON |
| Campos usados | drug_interactions, warnings, contraindications, boxed_warning |

**Por qué**: Fuente oficial de la FDA. Permite obtener el texto completo de las advertencias de interacción de cualquier medicamento en tiempo real. Complemento ideal cuando DDInter no tiene el par específico.

**Limitación**: Texto libre, no estructurado. Requiere parsing o LLM para extraer severidad.

**API key gratuita**: https://open.fda.gov/apis/authentication/

**Ejemplo de query confirmado** (2026-07-10):
```
GET https://api.fda.gov/drug/label.json?search=drug_interactions:warfarin&limit=1
→ Total results: 19,535
→ Sección drug_interactions presente y parseable
```

---

## Datasets descartados (y por qué)

| Dataset | Razón del descarte |
|---|---|
| DrugBank API | Pago (académico gratis pero con restricciones de uso) |
| RxNorm Interaction API | Discontinuada en enero 2024 |
| SIDER | No actualizado desde 2015 |
| OFFSIDES | Cubierto por nSIDES/TWOSIDES |

RxNorm **sí** se usa para normalización de nombres (RxCUI), no para interacciones.

---

## Estructura de datos unificada (SQLite)

```sql
-- drugs: catálogo normalizado de drogas
-- interactions: pares DDI con severidad y mecanismo
-- diseases: catálogo ICD-10-CM
-- data_sources: metadatos de cada dataset cargado
```

Ver: `scripts/phase0_setup.py` para el schema completo.

---

## Cómo correr Phase 0

```bash
cd medix-poc
pip install requests

# Primera vez (descarga automática de ICD-10 y TWOSIDES):
python scripts/phase0_setup.py

# Si ya tenés los archivos descargados:
python scripts/phase0_setup.py --skip-download

# Con API key de OpenFDA:
python scripts/phase0_setup.py --openfda-key TU_KEY_AQUI

# Para DDInter: descarga manual requerida (ver instrucciones en el script)
```

---

## Próximos pasos

- [ ] Descargar DDInter 2.0 manualmente y validar columnas
- [ ] Validar carga TWOSIDES (verificar encoding y columnas)
- [ ] Registrar API key en OpenFDA para mayor rate limit
- [ ] Explorar CIE-10 en español (OPS/OMS) para cobertura de hispanohablantes
- [ ] Evaluar si agregar DrugBank Open Data (subset gratuito)
