# Entidades, Relaciones y Cobertura de Vendors

**Fecha**: 2026-07-10

Mapa de qué necesitamos modelar y qué podemos cubrir hoy con los vendors disponibles.

---

## Entidades

| Entidad | Descripción |
|---------|-------------|
| **Medicamento** | Sustancia activa (ingrediente). Ej: warfarin, aspirina |
| **Presentación** | Medicamento + dosis + forma farmacéutica. Ej: Aspirin 500mg Oral Tablet |
| **Marca** | Nombre comercial de un medicamento. Ej: Coumadin, Advil |
| **Enfermedad / Condición** | Diagnóstico o condición clínica. Ej: diabetes tipo 2, hipertensión |
| **Síntoma** | Manifestación clínica. Ej: dolor de cabeza, náuseas |
| **Indicación** | Enfermedad para la que está aprobado un medicamento |
| **Contraindicación** | Condición que impide el uso de un medicamento |
| **Interacción DDI** | Relación entre dos medicamentos que modifica el efecto de uno o ambos |
| **Clase ATC** | Clasificación anatómica-terapéutica-química del medicamento |
| **Paciente** | Sujeto del triage (futuro — requiere HIS/FHIR) |

---

## Relaciones

### Medicamento — Medicamento

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `INTERACTÚA_CON` | Dos medicamentos tienen interacción clínica documentada | ✅ OpenFDA (texto libre) |
| `INTERACTÚA_CON.severidad` | Nivel de severidad: Major / Moderate / Minor | ⚠️ OpenFDA no clasifica; texto requiere parsing |
| `INTERACTÚA_CON.mecanismo` | Por qué interactúan (ej: mismo metabolismo CYP450) | ❌ No cubierto |
| `DUPLICA_A` | Dos medicamentos de la misma clase (duplicación terapéutica) | ❌ No cubierto |

### Medicamento — Enfermedad

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `INDICADO_PARA` | Medicamento aprobado para tratar una condición | ✅ ChEMBL (drug_indication, MeSH/EFO) |
| `CONTRAINDICADO_EN` | Medicamento no debe usarse en cierta condición | ⚠️ OpenFDA (sección contraindications, texto libre) |
| `PRECAUCIÓN_EN` | Uso posible pero con vigilancia especial | ⚠️ OpenFDA (sección warnings, texto libre) |

### Medicamento — Síntoma

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `PUEDE_CAUSAR` | Efecto adverso / reacción adversa conocida | ⚠️ OpenFDA (sección adverse_reactions, texto libre) |
| `AGRAVA` | Empeora un síntoma existente | ❌ No cubierto |

### Enfermedad — Síntoma

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `SE_MANIFIESTA_CON` | La enfermedad tiene estos síntomas típicos | ⏳ HPO (descarga local pendiente) |
| `PUEDE_CONFUNDIRSE_CON` | Diagnóstico diferencial | ❌ Requiere SNOMED / CDSS |

### Enfermedad — Enfermedad

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `ES_SUBTIPO_DE` | Jerarquía diagnóstica (ej: DM2 es subtipo de diabetes) | ⏳ Disease Ontology / DO (descarga local pendiente) |
| `COMORBILIDAD_FRECUENTE` | Condiciones que suelen co-ocurrir | ❌ Requiere UMLS / SNOMED |

### Medicamento — Clase ATC

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `PERTENECE_A` | Clasificación ATC del medicamento | ✅ ChEMBL (`atc_classifications`) |

### Enfermedad — Código

| Relación | Descripción | Cobertura actual |
|----------|-------------|-----------------|
| `TIENE_CÓDIGO_ICD10` | Mapeo enfermedad → código ICD-10-CM | ✅ ICD-10-CM local (lookup código → nombre) |

---

## Resumen de cobertura

| # | Relación clave | Estado |
|---|---------------|--------|
| 1 | Medicamento interactúa con medicamento (existencia) | ✅ OpenFDA |
| 2 | Severidad de la interacción (Major/Moderate/Minor) | ⚠️ Requiere NLP sobre texto OpenFDA |
| 3 | Medicamento indicado para enfermedad | ✅ ChEMBL |
| 4 | Medicamento contraindicado en condición | ⚠️ OpenFDA texto libre |
| 5 | Medicamento puede causar síntoma (efectos adversos) | ⚠️ OpenFDA texto libre |
| 6 | Nombre de enfermedad desde código ICD-10 | ✅ Local |
| 7 | Mecanismo de interacción (CYP450, etc.) | ❌ Gap — ningún vendor actual |
| 8 | Enfermedad tiene síntomas | ⏳ HPO (pendiente descarga local) |
| 9 | Duplicación terapéutica | ❌ Gap — requiere base de datos de clases |
| 10 | Diagnóstico diferencial | ❌ Gap — requiere CDSS o SNOMED |

---

## Gaps críticos para el POC

Los gaps más relevantes para triage de interacciones son:

**Severidad estructurada (#2)**: OpenFDA da texto narrativo, no un campo `severity`. Para el POC se puede hacer parsing con keywords ("major", "serious", "avoid", "contraindicated"). Para producción se necesitaría DDInter completo (si tuviera cobertura) o Micromedex.

**Mecanismo de interacción (#7)**: Necesario para explicar al usuario *por qué* interactúan dos drogas. No está cubierto hoy. Candidato: DrugBank (API de pago) o extracción de texto de OpenFDA.

**Enfermedad → síntomas (#8)**: Para que el usuario pueda decir "tengo dolor de cabeza y náuseas" en lugar de un diagnóstico. Cubierto por **HPO (Human Phenotype Ontology)** — descarga local pendiente. CC0, sin registro, archivo JSON directo desde GitHub.

---

## Vendors actuales vs. entidades

| Vendor | Entidades que resuelve |
|--------|----------------------|
| **RxNorm** | Medicamento (normalización de nombre → RxCUI) |
| **OpenFDA** | Interacciones DDI, contraindications, warnings, adverse reactions (todo texto libre) |
| **ChEMBL** | Medicamento (sinónimos en español), Indicaciones, Clase ATC |
| **MedlinePlus** | Info educativa sobre medicamentos y enfermedades (EN/ES) |
| **ICD-10-CM local** | Enfermedad (código → nombre) |
| **Disease Ontology (DO)** | ⏳ Jerarquía de enfermedades + cross-refs (ICD/MESH/SNOMED/UMLS) — descarga pendiente |
| **HPO** | ⏳ Enfermedad → síntomas/fenotipos — descarga pendiente |
| **SNOMED CT** | ⏳ Pendiente de acceso (inglés + español solicitados) |
| **UMLS** | ⏳ Pendiente de evaluar |
| **DailyMed** | ⏳ Nice to have — label estructurado alternativo a OpenFDA |

### DO vs HPO — diferencia clave

Aunque ambas son ontologías médicas en formato JSON OBO Graph, cubren cosas distintas y se complementan:

| | Disease Ontology (`HumanDO.json`) | Human Phenotype Ontology (`hp.json`) |
|---|---|---|
| **Pregunta que responde** | ¿Qué enfermedades existen y cómo se relacionan? | ¿Qué síntomas/fenotipos tiene cada enfermedad? |
| **Unidad** | Enfermedad (DOID) | Fenotipo/síntoma (HP term) |
| **Jerarquía** | DM tipo 2 → DM → enfermedad metabólica | poliuria, sed excesiva, visión borrosa → DM |
| **Cross-refs** | ICD-10, MeSH, SNOMED, OMIM, UMLS | OMIM, ORPHA (enfermedades raras) |
| **Uso en Medix** | Normalizar condición del paciente antes de buscar en OpenFDA | Inferir diagnóstico a partir de síntomas (feature futura) |
| **Fuente** | disease-ontology.org (Univ. de Maryland) | hpo.jax.org (Monarch Initiative / JAX) |

En resumen: DO es el *diccionario de enfermedades*; HPO es el *mapa síntoma → enfermedad*. Para el POC actual solo usamos DO. HPO entra cuando el usuario describe síntomas en lugar de diagnósticos.

---

### Sobre efectos adversos y contraindicaciones

OpenFDA incluye secciones `adverse_reactions` y `contraindications` en los labels, pero como **texto libre narrativo** — no datos estructurados. Para el POC alcanza con extraer el texto; para producción se necesitaría una base curada (Micromedex, DrugBank) o NLP sobre el texto de OpenFDA para convertirlo a entidades estructuradas.
