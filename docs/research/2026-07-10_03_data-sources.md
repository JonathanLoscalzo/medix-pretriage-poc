# Data Sources — Decisiones finales

**Fecha**: 2026-07-10

---

## Lo que usamos

### APIs (fuente principal)

**OpenFDA Drug Label API**
- URL: https://open.fda.gov/apis/drug/label/
- Sin auth, 240 req/min (1000/min con API key gratuita)
- Qué da: texto oficial FDA de interacciones, warnings, black box warnings
- Por qué: autoritativa, siempre actualizada, cubre prácticamente cualquier droga aprobada en EEUU

**RxNorm (NLM)**
- URL: https://rxnav.nlm.nih.gov/REST/
- Sin auth, 20 req/seg
- Qué da: normalización de nombre de droga → RxCUI estándar
- Por qué: el usuario puede escribir "aspirina", "Aspirin 500mg", "ácido acetilsalicílico" — RxNorm los unifica
- Referencia TTY (Term Types): https://www.nlm.nih.gov/research/umls/rxnorm/docs/appendix5.html
  - `normalize()` devuelve RxCUI de tipo `IN` (Ingredient)
  - `RxTerms/allinfo` requiere RxCUI de tipo `SCD`/`SBD` (clinical drug con dosis + forma)
  - Apéndices adicionales: [Dose Forms (App. 2)](https://www.nlm.nih.gov/research/umls/rxnorm/docs/2016/appendix2.html) — útil solo si se filtra por vía de administración

**MedlinePlus Web Service**
- URL: https://wsearch.nlm.nih.gov/ws/query
- Sin auth, 85 req/min
- Qué da: artículos sobre condiciones y medicamentos, disponible en español
- Por qué: permite darle contexto educativo al usuario en su idioma

**ChEMBL REST API (EMBL-EBI)**
- URL: https://www.ebi.ac.uk/chembl/api/data/
- Sin auth, ~10 req/seg (conservador)
- Qué da: resolución de nombres incluyendo INN español (ej: "bempedoico" → CHEMBL3545313), clasificación ATC, indicaciones aprobadas (MeSH/EFO), black box warning flag, fase de aprobación
- Por qué: complementa RxNorm para drogas con nombre en español que RxNorm no reconoce; aporta indicaciones clínicas no disponibles en OpenFDA
- Nota: DB completa disponible para descarga (~20 GB); diferido para fase posterior

### Archivos locales (referencia y ontologías)

**ICD-10-CM 2025 (CMS)**
- Fuente: https://www.cms.gov/medicare/coding-billing/icd-10-codes
- Descarga directa: `2027-code-descriptions-tabular-order.zip` (sin registro)
- Archivo local: `data/icd10/icd10cm_codes_2027.txt`
- 74,879 códigos de enfermedades, FY2027 (efectivo octubre 2026)
- Uso: lookup de código → nombre legible. No se usa para inferencia.

**Human Disease Ontology (DO)**
- Fuente: https://disease-ontology.org / https://github.com/DiseaseOntology/HumanDiseaseOntology
- Descarga: JSON directo sin registro — `https://raw.githubusercontent.com/DiseaseOntology/HumanDiseaseOntology/refs/heads/main/src/ontology/HumanDO.json`
- Licencia: CC0 1.0 (dominio público)
- Versión actual: 2026-06-30
- Qué da: ontología jerárquica de enfermedades humanas con DOID (Disease Ontology ID), definiciones, sinónimos, y cross-references a ICD, MESH, NCI, SNOMED, UMLS
- Estructura JSON: nodos con `id` (DOID URI), `lbl` (nombre), `meta.definition`, `meta.synonyms`, `meta.xrefs`
- Para qué sirve: cubrir el gap de enfermedad → jerarquía y mapeo entre vocabularios (DOID → ICD-10 → MESH → SNOMED en un solo lugar)
- Estado: **candidato a descargar localmente** (archivo manejable, CC0, sin registro)

**HPO — Human Phenotype Ontology**
- Mantenida por: Monarch Initiative / JAX (Jackson Laboratory)
- Fuente: https://hpo.jax.org
- Descarga JSON: `http://purl.obolibrary.org/obo/hp.json`
- Formato: JSON OBO Graph — misma estructura que HumanDO.json (nodos con `id`, `lbl`, `meta`)
- Licencia: CC0
- Archivo local: `data/hpo.jax.org/hp.json`
- Qué da: mapeo enfermedad → fenotipos/síntomas clínicos. Cubre el gap más crítico del pipeline: "¿qué síntomas tiene esta enfermedad?"
- Estructura: términos HP (ej: HP:0001945 = fiebre), relacionados con enfermedades vía OMIM/ORPHA IDs
- Para qué sirve: permitir que el usuario describa síntomas en lugar de diagnósticos, y que el sistema infiera condiciones probables
- Nota: HPO y DO son complementarios — DO define la jerarquía de enfermedades, HPO mapea cada enfermedad a sus síntomas

**MAxO — Medical Action Ontology**
- Mantenida por: Monarch Initiative — https://monarchinitiative.org
- Repo: https://github.com/monarch-initiative/MAxO
- Descarga JSON: `http://purl.obolibrary.org/obo/maxo.json`
- Licencia: CC-BY 4.0
- Archivo local: `data/monarchinitiative.org/maxo.json`
- Qué da: ontología de acciones médicas — procedimientos, intervenciones, terapias, tratamientos y recomendaciones clínicas
- Para qué sirve: en fases avanzadas, relacionar enfermedades con sus tratamientos estándar (ej: diabetes tipo 2 → metformina como primera línea)
- Estado: descargado en phase0; uso diferido para fases posteriores al POC

---

## Nice to have (futuro)

**UMLS (Unified Medical Language System)**
- Qué es: metatesauro del NLM que integra más de 200 vocabularios médicos en un sistema unificado: SNOMED CT, ICD-10, RxNorm, MeSH, LOINC, NCI Thesaurus, y muchos más. Permite mapear un concepto entre vocabularios (ej: "diabetes" en ICD-10 → SNOMED → MeSH).
- URL: https://www.nlm.nih.gov/research/umls/
- Acceso: registro gratuito en NLM (UMLS License Agreement). API REST disponible vía UMLS Terminology Services (UTS).
- Para qué serviría: resolver ambigüedades entre vocabularios, mapear síntomas/enfermedades entre sistemas, y obtener relaciones semánticas entre conceptos (ej: "mecanismo de acción", "causa de", "hallazgo asociado a").
- Estado: pendiente de evaluar. Requiere registro. Es la base sobre la que está construido RxNorm, así que hay solapamiento parcial.

**SNOMED CT (Systematized Nomenclature of Medicine – Clinical Terms)**
- Qué es: ontología clínica internacional mantenida por SNOMED International. Cubre enfermedades, procedimientos, hallazgos, anatomía, fármacos y sus relaciones jerárquicas.
- Para qué serviría: mapear términos libres del usuario ("me duele el pecho") a conceptos clínicos estandarizados, mejorar el matching de condiciones, y razonar sobre relaciones entre diagnósticos.
- Acceso: requiere licencia. **Acceso solicitado — pendiente de aprobación (2026-07-10).**
  - Archivos pedidos: edición internacional en inglés y español
  - Referencia: https://www.nlm.nih.gov/healthit/snomedct/international.html
  - Alternativa mientras tanto: SNOMED CT Browser público (https://browser.ihtsdotools.org/) sin API formal
- Alternativa open: UMLS Metathesaurus (requiere registro gratuito en NLM, incluye SNOMED como fuente).

**FHIR (Fast Healthcare Interoperability Resources)**
- Qué es: estándar HL7 para intercambio de datos clínicos. Define recursos estructurados (Patient, MedicationRequest, Condition, AllergyIntolerance, etc.) en JSON/XML.
- Para qué serviría: si Medix se integra con un sistema hospitalario real, los datos llegarían en formato FHIR. También permite exponer el triage como un servicio consumible por otros sistemas de salud.
- Acceso: no es una API/base de datos sino un estándar. Hay servidores FHIR públicos de prueba (ej: https://hapi.fhir.org/) para desarrollo.

**HIS (Hospital Information System)**
- Qué es: sistema de gestión hospitalaria que centraliza historia clínica, órdenes médicas, resultados de laboratorio, medicación activa del paciente, etc.
- Para qué serviría: en lugar de que el usuario tipee sus medicamentos, Medix podría leerlos directamente del HIS (vía FHIR u otra integración). Contexto real del paciente = triage más preciso.
- Ejemplos: OpenMRS (open source), Epic, HL7-compatible EHRs.
- Estado: fuera de scope para el POC; relevante para una versión productiva.

**DailyMed (NLM)**
- Qué es: repositorio oficial de la FDA/NLM con todos los prospectos (package inserts / SPL — Structured Product Labeling) de medicamentos aprobados en EEUU, en formato estructurado XML.
- URL: https://dailymed.nlm.nih.gov/dailymed/services/ (API v2, sin auth, solo GET)
- Endpoints clave: `/spls` (buscar labels), `/spls/{setid}` (label completo en XML), `/rxcuis` (mapeo RxCUI → SetID), `/ndcs` (códigos NDC)
- Para qué serviría: complementa OpenFDA con acceso directo al SPL completo (más estructurado que el texto libre de OpenFDA), y permite obtener el label exacto por NDC o RxCUI. Útil si necesitamos secciones específicas del prospecto (posología, contraindicaciones) de forma más parseble.
- Diferencia con OpenFDA: DailyMed es la fuente primaria (la FDA publica aquí primero); OpenFDA indexa el mismo contenido pero con API más amigable. Para el POC, OpenFDA alcanza.
- Estado: pendiente de implementar; considerar si OpenFDA muestra gaps en cobertura o estructura.

**drugs.com — Drug Interactions**
- URL: https://www.drugs.com/drug_interactions.html
- Qué es: base de datos de interacciones DDI curada clínicamente, con severidad (Major / Moderate / Minor / Unknown), descripción del mecanismo y recomendación de manejo
- Acceso: web pública, sin API oficial documentada
- Para qué serviría: referencia de validación manual durante desarrollo — útil para verificar que los resultados del pipeline coincidan con una fuente clínica reconocida
- Estado: no integrable como API por ahora; usar como referencia humana

**CDSS (Clinical Decision Support System)**
- Qué es: sistema que asiste al profesional de salud en la toma de decisiones clínicas combinando datos del paciente con conocimiento médico estructurado. Puede alertar sobre interacciones, contraindicaciones, dosificación, o sugerir diagnósticos diferenciales.
- Para qué serviría: Medix es en esencia un CDSS liviano. Integrar con un CDSS establecido (ej: Isabel DDx, ClinicalKey, Micromedex) agregaría base de conocimiento validada y curada clínicamente.
- Referencia: https://davix.ai/es/glosario/cdss/
- Estado: las APIs de CDSS comerciales son costosas y de acceso restringido. Para el POC, OpenFDA + ChEMBL cubren el caso de uso central.

---

## Lo que descartamos y por qué

**ClinPGx / PharmGKB**
- URL: https://www.clinpgx.org / API: https://api.pharmgkb.org/
- Qué es: base de **farmacogenómica** (gene-drug), no DDI. Documenta cómo variantes genéticas (ej: CYP2C9 *2/*3) afectan la metabolización de un medicamento.
- Por qué no sirve para Medix ahora: no cubre interacciones droga-droga directas. La interacción warfarin+ibuprofen (verificado via API) no existe como par DDI — ClinPGx diría "el paciente con CYP2C9 *3 metaboliza warfarin lento", no "no combines estas dos drogas".
- Podría ser útil en fase avanzada si incorporamos datos del paciente (genotipo), pero requiere otro nivel de contexto clínico que está fuera del scope del POC.

**SIDER**
- Base de datos de efectos adversos de medicamentos extraídos de prospectos.
- Descartado: última actualización 2015, sin mantenimiento activo.

**STITCH**
- Base de interacciones droga-proteína del EMBL.
- Descartado: última actualización ~2015, sin mantenimiento activo.



**DDInter 2.0**
- Solo están disponibles para descarga 8 de los ~14 grupos ATC (faltan C-cardiovascular, N-nervioso, M-musculoesquelético, G-genitourinario — los más relevantes clínicamente)
- 30k de 160k registros tienen severity "unknown"
- Warfarin+Aspirin, uno de los pares más comunes, no está cubierto
- Veredicto: incompleto para uso clínico real

**MEDI-C (Vanderbilt)**
- Extracción automática sin validación clínica
- Retorna indicaciones incorrectas (ej: metformin → leprosy)
- Veredicto: demasiado ruidoso, no confiable

---

## Flujo de datos en runtime

```
Usuario: "tomo warfarin y aspirina"
    │
    ├─ RxNorm.normalize("warfarin")   → RxCUI: 202421, "Warfarin"
    ├─ RxNorm.normalize("aspirina")   → RxCUI: 1191,   "Aspirin"
    │
    ├─ OpenFDA.get_label("warfarin")  → drug_interactions text
    │   └─ buscar "aspirin" en el texto → fragmentos relevantes
    │
    ├─ ICD-10 lookup (local)          → nombre de condición si el usuario da un código
    │
    ├─ MedlinePlus.search(condición)  → info educativa en ES/EN
    │
    └─ ChEMBL.resolve("bempedoico")  → ChEMBL ID + indicaciones + ATC
        └─ fallback cuando RxNorm no reconoce el nombre en español
```
