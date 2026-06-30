# Arquitectura actual del POC Medix — Estado al 2026-07-11

## Resumen ejecutivo

El POC Medix implementa un sistema de entrevista médica y triaje farmacológico usando agentes LLM. La arquitectura actual (Fase B/C) usa el SDK de Strands con múltiples agentes especializados. Este documento describe el estado actual y el diseño planificado para la Fase D (enriquecimiento ontológico).

---

## 1. Arquitectura actual — Strands multi-agente

### 1.1 Mapa de agentes

| Agente | Archivo | Salida estructurada | Herramientas | Rol |
|--------|---------|---------------------|--------------|-----|
| `interview_agent` | `agents.py` | `InterviewOutput` | Ninguna | Conduce la entrevista conversacional con el paciente |
| `triage_research_agent` | `agents.py` | Ninguna (texto libre) | `TRIAGE_TOOLS` | Consulta APIs médicas y produce análisis clínico |
| `triage_format_agent` | `agents.py` | `TriageOutput` | Ninguna | Convierte el análisis de texto libre a estructura tipada |

### 1.2 Flujo de ejecución

```
Usuario
  │
  ▼
cli.py / telegram_bot.py  (adaptadores UI delgados)
  │
  ▼
runner.py  (lógica UI-agnóstica: interview_loop, triage_loop)
  │
  ├──► interview_agent  ──► InterviewOutput(message, complete)
  │         ↑ loop hasta complete=True
  │
  └──► triage_research_agent  ──► texto libre con análisis
            │
            ▼
       triage_format_agent  ──► TriageOutput(flags, patient_summary, ...)
```

### 1.3 Bucle del agente de entrevista

```python
# cli.py — bucle simplificado
while True:
    result = interview_agent(user_input)          # InterviewOutput
    print(result.output.message)
    if result.output.complete:
        break
    user_input = input()
```

El agente no tiene herramientas; solo conversa. `structured_output_model=InterviewOutput` hace que Strands inyecte `StructuredOutputContext` y el modelo devuelve siempre `InterviewOutput(message, complete)`.

### 1.4 Por qué hay dos agentes de triaje en lugar de uno

Cuando se configura `structured_output_model=TriageOutput`, Strands registra `TriageOutput` como una herramienta especial via `StructuredOutputContext`. Al llegar al `end_turn`, Strands inyecta un prompt que le pide al modelo llamar a `TriageOutput` directamente, lo que **bloquea la ejecución de las herramientas médicas** antes de que el modelo pueda consultarlas.

**Solución**: separar responsabilidades en dos agentes.

```
triage_research_agent   → sin StructuredOutputContext → puede llamar tools libremente
        ↓ texto libre
triage_format_agent     → sin tools → solo convierte texto → TriageOutput
```

La nota `_ForceToolsIntervention` fue eliminada porque ya no existe el conflicto de `StructuredOutputContext` al separar los agentes.

---

## 2. Herramientas médicas (`TRIAGE_TOOLS`)

| Herramienta | API backend | Descripción |
|-------------|-------------|-------------|
| `resolve_drug` | RxNorm | Normaliza nombre de medicamento → RxCUI |
| `check_drug_interaction` | OpenFDA / RxNorm | Verifica interacciones entre fármacos |
| `get_drug_label` | OpenFDA | Obtiene etiqueta FDA: indicaciones, efectos adversos, contraindicaciones |
| `get_drug_class` | RxNorm | Clase terapéutica del fármaco |
| `get_drug_indications` | ChEMBL | Indicaciones aprobadas |
| `get_patient_info` | MedlinePlus | Explicación en lenguaje simple para el paciente |

---

## 3. Persistencia de sesión

Ambos agentes usan `FileSessionManager` con el mismo `session_id` pero distinto `agent_id`:

```python
# Ejemplo de inicialización
interview_agent = make_interview_agent(
    session_manager=FileSessionManager(session_id, storage_dir="sessions/"),
    agent_id="interview"
)
triage_research_agent = make_triage_research_agent(
    session_manager=FileSessionManager(session_id, storage_dir="sessions/"),
    agent_id="triage"
)
```

El historial persiste entre reinicios del proceso usando `--session-id`. Las sesiones se almacenan como archivos JSON en `sessions/`.

---

## 4. Interfaces de usuario

### 4.1 CLI (`cli.py`)

Adaptador de terminal con `rich`. Llama a las funciones de `runner.py` pasando callbacks de `send_message` y `get_input`.

### 4.2 Telegram Bot (`telegram_bot.py`)

Bot `aiogram` async. Una sesión por `chat_id`. Mismo `runner.py` — solo cambian los callbacks de UI.

### 4.3 Patrón runner compartido

```python
# runner.py — firma simplificada
async def interview_loop(
    agent,
    send_message: Callable[[str, str], Awaitable],  # (text, agent_name)
    get_input: Callable[[], Awaitable[str]],
) -> str:  # transcripción de la entrevista
    ...

async def triage_loop(
    research_agent,
    format_agent,
    transcript: str,
    send_message: Callable[[str, str], Awaitable],
) -> TriageOutput:
    ...
```

---

## 5. Problemas conocidos y soluciones

| Problema | Causa raíz | Solución implementada |
|----------|-----------|----------------------|
| `output.message` contiene XML filtrado | `StructuredOutputContext` inyecta XML en el contenido del mensaje | `_sanitize_message()` elimina el XML; `_extract_tool_input()` lee `patient_summary` directamente desde el bloque `toolUse` en `result.message.content` |
| Herramientas médicas bloqueadas en triaje | `StructuredOutputContext` intercepta el `end_turn` antes de que el LLM llame tools | División en `triage_research_agent` (sin structured output) + `triage_format_agent` (sin tools) |
| `_ForceToolsIntervention` obsoleto | Ya no hay conflicto de `StructuredOutputContext` con el split de agentes | Eliminado |

---

## 6. Estructura de archivos

```
src/medix/agent/
├── strands/
│   ├── agents.py          # make_interview_agent(), make_triage_research_agent(), make_triage_format_agent()
│   ├── tools.py           # TRIAGE_TOOLS: resolve_drug, check_drug_interaction, get_drug_label, ...
│   ├── runner.py          # interview_loop(), triage_loop() — UI-agnóstico
│   ├── cli.py             # Adaptador terminal (rich)
│   ├── telegram_bot.py    # Adaptador Telegram (aiogram)
│   └── _graph_legacy.py   # Enfoque GraphBuilder (archivado)
│
└── langgraph/
    ├── schemas.py          # InterviewOutput, TriageOutput, TriageFlag
    ├── prompts.py          # INTERVIEW_SYSTEM, TRIAGE_SYSTEM, TRIAGE_FORMAT_SYSTEM
    ├── graph.py            # Implementación LangGraph
    ├── nodes.py
    ├── state.py
    └── cli.py              # Entry point LangGraph original

data/
├── hpo.jax.org/hp.json              # Human Phenotype Ontology (20,464 nodos)
├── monarchinitiative.org/maxo.json  # Medical Action Ontology (7,387 nodos, 15,502 aristas)
└── medix.db                         # SQLite (datasets Fase 0)

sessions/                            # Historiales de sesión (FileSessionManager)
scripts/                             # Scripts de pipeline de datos
```

---

## 7. Fases del proyecto

| Fase | Estado | Descripción | Entry point |
|------|--------|-------------|-------------|
| A — LangGraph CLI | ✅ Completo | Agente único, LangGraph StateGraph | `medix-agent` |
| B — Strands multi-agente CLI | ✅ Completo | interview + triage, Strands SDK, FileSessionManager | `medix-agent-st` |
| C — Interfaz Telegram | 🔄 En progreso | Mismos agentes que Fase B, UI Telegram (aiogram), runner compartido | Bot Telegram |
| D — Enriquecimiento ontológico | 📋 Planificado | Ontologías HP + MAXO + MONDO via LadybugDB + rapidfuzz | — |

---

## 8. Fase D — Análisis de síntomas con ontologías (planificado)

### 8.1 Motivación

El triaje actual depende de que el LLM tenga conocimiento de asociaciones fármaco-síntoma en sus pesos de entrenamiento, lo que introduce riesgo de alucinación en las asociaciones clínicas. El campo `source` de `TriageFlag` actualmente solo puede citar el nombre de la herramienta API, no una ruta de razonamiento verificable.

Con ontologías, el agente puede **trazar un camino explícito**:

```
"paciente tiene cefalea + hipertensión + valsartán"
    → HP:0002315 Headache  (rapidfuzz match)
    → MONDO:0001134 Essential hypertension  (traversal HP→MONDO)
    → get_drug_label(valsartan) → efectos adversos incluyen cefalea
    → TriageFlag(source="HP:0002315 → MONDO:0001134 → OpenFDA label")
```

### 8.2 Fuentes de datos disponibles localmente

| Fuente | Archivo | Nodos | Aristas | Contenido |
|--------|---------|-------|---------|-----------|
| Human Phenotype Ontology (HP) | `data/hpo.jax.org/hp.json` | 20,464 | — | Fenotipos y síntomas clínicos |
| Medical Action Ontology (MAXO) | `data/monarchinitiative.org/maxo.json` | 7,387 | 15,502 | Acciones médicas y tratamientos |
| MONDO Disease Ontology | API Monarch Initiative | — | — | Enfermedades y mapeos HP↔MONDO |

### 8.3 Stack tecnológico

#### rapidfuzz — coincidencia difusa de síntomas

```python
from rapidfuzz import process, fuzz

# Índice en memoria: label → HP ID
hp_index = {node["label"]: node["id"] for node in hp_nodes}

def search_symptom(text: str, threshold: int = 75) -> list[HPTerm]:
    matches = process.extract(text, hp_index.keys(), scorer=fuzz.WRatio, limit=5)
    return [HPTerm(id=hp_index[label], label=label, score=score)
            for label, score, _ in matches if score >= threshold]
```

- Índice en memoria, sub-milisegundo por consulta.
- Ejemplo: `"dolor de cabeza pulsante"` → `HP:0002315 Headache` + `HP:0012743 Pulsating headache`.

#### LadybugDB — base de datos de grafos embebida

Base de datos de grafos embebida (similar a DuckDB pero para grafos). Almacena HP + MAXO + MONDO como tablas de nodos/aristas y permite consultas Cypher.

```cypher
-- Dado un término HP, obtener enfermedades MONDO relacionadas
MATCH (symptom:HPTerm {id: $hp_id})-[:PHENOTYPE_OF]->(disease:Disease)
RETURN disease.id, disease.label, disease.description
LIMIT 10

-- Dado un MONDO ID, obtener tratamientos MAXO
MATCH (disease:Disease {id: $mondo_id})-[:TREATED_BY]->(action:MedicalAction)
RETURN action.id, action.label, action.definition
LIMIT 10
```

Extensiones disponibles: búsqueda full-text y búsqueda vectorial.

### 8.4 Nuevas herramientas para `triage_research_agent`

```python
@tool
def search_symptom(text: str) -> list[HPTerm]:
    """
    Busca términos del Human Phenotype Ontology que coincidan con
    la descripción libre de síntoma del paciente.
    Retorna lista de HPTerm(id, label, score).
    """
    ...

@tool
def get_related_diseases(hp_id: str) -> list[Disease]:
    """
    Dado un HP term ID, retorna enfermedades MONDO asociadas
    via traversal del grafo LadybugDB.
    """
    ...

@tool
def get_related_treatments(mondo_id: str) -> list[str]:
    """
    Dado un MONDO disease ID, retorna acciones médicas MAXO
    recomendadas para esa enfermedad.
    """
    ...
```

Estas herramientas se agregan a `TRIAGE_TOOLS` en `tools.py`. `triage_research_agent` las puede llamar libremente (sin conflicto de `StructuredOutputContext`).

### 8.5 Pipeline de datos (`scripts/build_ontology_graph.py`)

```
1. Parsear hp.json
   └─► cargar nodos HP + aristas is_a en LadybugDB

2. Parsear maxo.json
   └─► cargar nodos MAXO + aristas en LadybugDB

3. Descargar mapeos MONDO↔HP desde Monarch Initiative API
   └─► cargar aristas de enfermedad en LadybugDB

4. Construir índice rapidfuzz
   └─► serializar a pickle para startup rápido
```

El grafo resultante en LadybugDB conecta:

```
HPTerm  ──PHENOTYPE_OF──►  Disease (MONDO)  ──TREATED_BY──►  MedicalAction (MAXO)
  │                            │
  └──is_a──► HPTerm padre      └──has_phenotype──► HPTerm relacionado
```

### 8.6 Impacto en el flujo de triaje

Con ontologías, el razonamiento del agente pasa de:

```
# Antes (Fase B/C)
get_drug_label(valsartan) → "efectos adversos: cefalea, mareo, ..."
→ TriageFlag(flag="POSSIBLE_ADR", source="OpenFDA")
```

A:

```
# Después (Fase D)
search_symptom("dolor de cabeza pulsante") → HP:0002315
get_related_diseases("HP:0002315") → [MONDO:0001134 Essential hypertension, ...]
get_drug_label(valsartan) → confirma cefalea como ADR
→ TriageFlag(
    flag="POSSIBLE_ADR",
    source="HP:0002315 (Headache) → MONDO:0001134 (Essential hypertension) → OpenFDA valsartan label"
  )
```

La trazabilidad de la fuente permite auditoría clínica del razonamiento del agente.

### 8.7 Archivos nuevos en Fase D

```
scripts/
└── build_ontology_graph.py     # Pipeline: HP + MAXO + MONDO → LadybugDB + pickle

src/medix/agent/strands/
├── ontology.py                 # HPTerm, Disease, rapidfuzz index loader
└── tools.py                    # + search_symptom, get_related_diseases, get_related_treatments

data/
├── ontology.ladybug            # Base de datos LadybugDB (generada por pipeline)
└── hp_label_index.pkl          # Índice rapidfuzz serializado
```

---

## 9. Decisiones de diseño — resumen

| Decisión | Alternativa descartada | Razón |
|----------|----------------------|-------|
| Dos agentes de triaje (research + format) | Un agente con tools + structured output | `StructuredOutputContext` bloquea llamadas a tools al registrar `TriageOutput` como herramienta especial |
| `FileSessionManager` por `agent_id` | Base de datos externa | Simplicidad del POC; migrable a DynamoDB/Redis en producción |
| `runner.py` UI-agnóstico | Lógica duplicada en CLI y Telegram | Permite agregar interfaces sin duplicar la lógica de negocio |
| LadybugDB embebido (Fase D) | Neo4j / ArangoDB remotos | Sin infraestructura adicional; POC local; latencia sub-milisegundo |
| rapidfuzz en memoria (Fase D) | Embeddings vectoriales | 20k nodos caben en RAM; coincidencia difusa es suficiente para términos médicos estandarizados; sin GPU requerida |
