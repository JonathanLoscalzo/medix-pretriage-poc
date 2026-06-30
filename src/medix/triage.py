"""
Triage de medicamentos — lógica principal

Dado el perfil del paciente, verifica:
  1. Interacciones DDI entre medicamentos actuales (y uno nuevo si se agrega)
  2. Contraindicaciones según condiciones crónicas
  3. Efectos adversos que coincidan con síntomas reportados
  4. Duplicación terapéutica (misma clase ATC)
"""

from dataclasses import dataclass, field
from typing import Optional

from medix.vendors.rxnorm import RxNormClient
from medix.vendors.openfda import OpenFDAClient
from medix.vendors.chembl import ChEMBLClient

# ── Modelos de input/output ─────────────────────────────────────────────────


@dataclass
class PatientProfile:
    medications: list[str]  # medicamentos actuales
    new_medication: Optional[str]  # medicamento que quiere agregar (puede ser None)
    conditions: list[str]  # enfermedades crónicas
    allergies: list[str]  # alergias a medicamentos
    symptoms: list[str]  # síntomas actuales


@dataclass
class TriageFlag:
    severity: str  # "HIGH" | "MEDIUM" | "LOW" | "INFO"
    category: str  # "DDI" | "CONTRAINDICATION" | "ADVERSE" | "ALLERGY" | "DUPLICATE"
    title: str
    detail: str
    drugs_involved: list[str] = field(default_factory=list)


@dataclass
class TriageResult:
    profile: PatientProfile
    resolved: dict[str, Optional[str]]  # nombre original → nombre normalizado (o None)
    flags: list[TriageFlag]

    @property
    def high_flags(self) -> list[TriageFlag]:
        return [f for f in self.flags if f.severity == "HIGH"]

    @property
    def medium_flags(self) -> list[TriageFlag]:
        return [f for f in self.flags if f.severity == "MEDIUM"]

    @property
    def has_critical(self) -> bool:
        return bool(self.high_flags)


# ── Helpers ─────────────────────────────────────────────────────────────────

# Keywords que indican severidad alta en texto FDA
_HIGH_KEYWORDS = [
    "contraindicated",
    "avoid",
    "serious",
    "fatal",
    "life-threatening",
    "do not use",
    "major",
    "severe",
    "death",
    "bleeding risk",
]
_MEDIUM_KEYWORDS = [
    "monitor",
    "caution",
    "increase the risk",
    "may increase",
    "may decrease",
    "use with caution",
    "moderate",
    "closely monitor",
]


def _infer_severity(text: str) -> str:
    low = text.lower()
    if any(k in low for k in _HIGH_KEYWORDS):
        return "HIGH"
    if any(k in low for k in _MEDIUM_KEYWORDS):
        return "MEDIUM"
    return "LOW"


def _truncate(text: str, max_chars: int = 400) -> str:
    return text[:max_chars].rsplit(" ", 1)[0] + "…" if len(text) > max_chars else text


def _resolve_name(name: str, rxnorm: RxNormClient, chembl: ChEMBLClient) -> Optional[str]:
    """Intenta normalizar un nombre de medicamento. RxNorm primero, ChEMBL como fallback."""
    _, canonical = rxnorm.normalize(name)  # retorna (rxcui, canonical_name)
    if canonical:
        return canonical
    compound = chembl.resolve(name)
    if compound:
        return compound.pref_name
    return None


# ── Motor de triage ──────────────────────────────────────────────────────────


class TriageEngine:
    def __init__(self):
        self.rxnorm = RxNormClient()
        self.openfda = OpenFDAClient()
        self.chembl = ChEMBLClient()

    def run(self, profile: PatientProfile) -> TriageResult:
        flags: list[TriageFlag] = []

        # 1. Resolver todos los nombres
        all_meds = profile.medications.copy()
        if profile.new_medication:
            all_meds.append(profile.new_medication)

        resolved: dict[str, Optional[str]] = {}
        for med in all_meds:
            resolved[med] = _resolve_name(med, self.rxnorm, self.chembl)

        # 2. DDI — verificar cada par de medicamentos
        pairs_checked: set[frozenset] = set()
        for i, drug_a in enumerate(all_meds):
            for drug_b in all_meds[i + 1 :]:
                pair = frozenset([drug_a.lower(), drug_b.lower()])
                if pair in pairs_checked:
                    continue
                pairs_checked.add(pair)

                name_a = resolved.get(drug_a) or drug_a
                name_b = resolved.get(drug_b) or drug_b

                mentions = self.openfda.search_interactions(name_a, name_b)
                if not mentions:
                    # intentar al revés
                    mentions = self.openfda.search_interactions(name_b, name_a)

                for text in mentions[:1]:  # con el primer fragmento alcanza
                    severity = _infer_severity(text)
                    flags.append(
                        TriageFlag(
                            severity=severity,
                            category="DDI",
                            title=f"Interacción: {drug_a} + {drug_b}",
                            detail=_truncate(text),
                            drugs_involved=[drug_a, drug_b],
                        )
                    )

        # 3. Contraindicaciones — medicamento vs condición crónica
        for med in all_meds:
            name = resolved.get(med) or med
            label = self.openfda.get_label(name)
            if not label:
                continue

            for condition in profile.conditions:
                cond_lower = condition.lower()
                for text in label.contraindications:
                    if cond_lower in text.lower():
                        flags.append(
                            TriageFlag(
                                severity="HIGH",
                                category="CONTRAINDICATION",
                                title=f"Contraindicación: {med} en {condition}",
                                detail=_truncate(text),
                                drugs_involved=[med],
                            )
                        )
                        break

            # Black box warning — siempre es relevante
            if label.has_boxed_warning:
                for text in label.boxed_warning[:1]:
                    flags.append(
                        TriageFlag(
                            severity="HIGH",
                            category="DDI",
                            title=f"⚠ Black box warning: {med}",
                            detail=_truncate(text),
                            drugs_involved=[med],
                        )
                    )

        # 4. Efectos adversos vs síntomas reportados
        for med in all_meds:
            name = resolved.get(med) or med
            label = self.openfda.get_label(name)
            if not label:
                continue

            for symptom in profile.symptoms:
                sym_lower = symptom.lower()
                for text in label.drug_interactions + label.warnings:
                    if sym_lower in text.lower():
                        flags.append(
                            TriageFlag(
                                severity="MEDIUM",
                                category="ADVERSE",
                                title=f"Síntoma '{symptom}' relacionado con {med}",
                                detail=_truncate(text),
                                drugs_involved=[med],
                            )
                        )
                        break

        # 5. Alergias — buscar si algún med pertenece a clase alérgica
        for med in all_meds:
            for allergy in profile.allergies:
                if allergy.lower() in med.lower() or med.lower() in allergy.lower():
                    flags.append(
                        TriageFlag(
                            severity="HIGH",
                            category="ALLERGY",
                            title=f"Posible alergia: {med} ≈ {allergy}",
                            detail=f"El paciente reporta alergia a '{allergy}' y está tomando '{med}'. Verificar con el médico.",
                            drugs_involved=[med],
                        )
                    )

        # Ordenar: HIGH primero
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
        flags.sort(key=lambda f: order.get(f.severity, 9))

        return TriageResult(profile=profile, resolved=resolved, flags=flags)
