# Medix — Pre-triage POC

Agente conversacional de pre-triage médico. Entrevista al paciente, detecta interacciones medicamentosas, contraindicaciones y genera un informe estructurado de urgencia.

Disponible como CLI interactivo y bot de Telegram.

---

## Arquitectura

```
Paciente
   │
   ├─ Entrevista (interview_agent)
   │    Recolecta: síntomas, medicación, alergias, condiciones crónicas, demografía
   │
   └─ Triage (triage_research_agent + triage_format_agent)
        │
        ├─ resolve_drug              → RxNorm — normaliza nombres de medicamentos
        ├─ check_drug_interaction    → OpenFDA — interacciones DDI
        ├─ get_drug_label            → OpenFDA — contraindicaciones y black box warnings
        ├─ get_drug_class            → ChEMBL — clase ATC (detecta duplicación terapéutica)
        ├─ get_drug_indications      → ChEMBL — indicaciones aprobadas
        ├─ get_patient_info          → MedlinePlus — info educativa de condiciones
        └─ get_drug_page_medlineplus → MedlinePlus Connect — página ASHP del medicamento
```

Modelo: Claude vía **AWS Bedrock** (configurable).

---

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- Cuenta AWS con acceso a Bedrock y el modelo habilitado

---

## Setup

### 1. Clonar e instalar

```bash
git clone <repo>
cd medix-poc
uv sync --all-groups
```

### 2. Variables de entorno

```bash
cp .env.example .env
```

Editar `.env`:

```env
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_DEFAULT_REGION=us-east-1

# Modelo (Haiku es más rápido y barato para el POC)
BEDROCK_MODEL_ID=us.anthropic.claude-3-5-haiku-20241022-v1:0
```

Si usás SSO o credenciales temporales, agregar:

```env
AWS_SESSION_TOKEN=...
```

---

## CLI

```bash
uv run medix-agent-st
```

El agente arranca una entrevista, recolecta el perfil del paciente y genera el informe de triage.

### Opciones

```bash
# Reanudar una sesión existente (conserva el historial de la entrevista)
uv run medix-agent-st --session-id <ID>
```

El ID de sesión se muestra al iniciar cada sesión. También se puede pasar por variable de entorno:

```bash
MEDIX_SESSION_ID=mi-sesion uv run medix-agent-st
```

### Directorios generados

| Directorio | Contenido |
|---|---|
| `sessions/` | Historial de sesiones (JSON) |
| `logs/` | Trazas de tools y respuestas del modelo (JSONL) |

---

## Telegram Bot

### 1. Crear el bot

En Telegram, hablar con [@BotFather](https://t.me/botfather) → `/newbot` → guardar el token.

### 2. Configurar

Agregar al `.env`:

```env
TELEGRAM_TOKEN=123456789:ABC-DEF...
```

### 3. Ejecutar

```bash
uv run medix-telegram
```

El bot queda escuchando. Cada chat es una sesión independiente. Enviar `/start` inicia una sesión nueva.

---

## Tests

```bash
# Unit tests (sin llamadas a APIs)
make test

# Tests de integración por vendor (requieren red)
make integration-rxnorm
make integration-openfda
make integration-medlineplus
make integration-chembl

# Todos los de integración
make integration
```

---

## Vendors

| Vendor | Uso | Auth |
|---|---|---|
| [RxNorm](https://rxnav.nlm.nih.gov/) | Normalización de nombres de drogas | Sin key |
| [OpenFDA](https://open.fda.gov/) | Labels FDA, interacciones DDI | Sin key |
| [ChEMBL](https://www.ebi.ac.uk/chembl/) | Clase ATC, indicaciones aprobadas | Sin key |
| [MedlinePlus](https://medlineplus.gov/about/developers/webservices/) | Info educativa de condiciones | Sin key |
| [MedlinePlus Connect](https://medlineplus.gov/medlineplus-connect/web-service/) | Páginas de medicamentos (ASHP) | Sin key |
| [AWS Bedrock](https://aws.amazon.com/bedrock/) | Modelo Claude | Credenciales AWS |
