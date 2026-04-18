"""
POST /generate/elm
Étude de Marché Local — ~30 min generation.
Returns { pdf_base64, compliance_score }.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .forbidden_terms import check_compliance, get_violations
from .llm_client import chat
from .pdf_builder import (
    STYLES,
    PageBreak,
    Spacer,
    _cover_page,
    _disclaimer,
    _kv_table,
    _para,
    _score_badge,
    _section,
    build_pdf,
)

router = APIRouter()


# ── Pydantic models ────────────────────────────────────────────────────────────
class _Address(BaseModel):
    rue: str = ""
    codePostal: str = ""
    ville: str = ""
    coordonnees: dict = {}


class _Concept(BaseModel):
    nom: str = ""
    secteurActivite: str = ""
    nafCodes: list[str] = []


class _Snapshot(BaseModel):
    population: Optional[float] = None
    menages: Optional[float] = None
    densitePop: Optional[float] = None
    revenuMedianFiscal: Optional[float] = None
    tauxChomage: Optional[float] = None
    nombreEtablissements: Optional[float] = None
    superficieKm2: Optional[float] = None
    tauxUrbanisation: Optional[float] = None
    evolutionPop5ans: Optional[float] = None
    ageMoyenPopulation: Optional[float] = None


class ElmRequest(BaseModel):
    address: _Address
    concept: _Concept = _Concept()
    snapshot: Optional[_Snapshot] = None
    zoneId: Optional[str] = None
    companyId: Optional[str] = None
    requestedBy: Optional[str] = None


# ── Prompt ─────────────────────────────────────────────────────────────────────
_SYSTEM = (
    "Tu es un consultant senior en géomarketing et droit de la franchise française. "
    "Tu rédiges des études de marché professionnelles, objectives et conformes à la loi Doubin. "
    "Tu n'utilises JAMAIS de formulations garantissant des résultats, une rentabilité ou un succès. "
    "Toutes tes analyses sont prudentes, factuelles et basées sur des données statistiques. "
    "Tu rédiges exclusivement en français professionnel."
)

_ELM_PROMPT = """Rédige une Étude de Marché Local (ELM) complète et professionnelle pour le projet franchise suivant.

═══════════════════════════════════════
DONNÉES D'ENTRÉE
═══════════════════════════════════════
Adresse d'implantation : {rue}{cp} {ville}
Concept franchise : {concept}
Secteur d'activité : {secteur}
Codes NAF : {naf}

Données démographiques INSEE (si disponibles) :
{snapshot_text}

═══════════════════════════════════════
STRUCTURE REQUISE (respecte exactement ces sections et titres)
═══════════════════════════════════════

## 1. RÉSUMÉ EXÉCUTIF
Synthèse en 3-5 phrases du potentiel de la zone. Factuel et prudent.

## 2. PRÉSENTATION DE LA ZONE D'IMPLANTATION
Description géographique et administrative de la commune/zone.
Contexte urbain, infrastructures, axes de communication.
Proximité des pôles d'attractivité.

## 3. ANALYSE SOCIO-DÉMOGRAPHIQUE
### 3.1 Population et ménages
### 3.2 Structure d'âge et revenus
### 3.3 Évolution démographique
### 3.4 Indicateurs socio-économiques

## 4. ANALYSE DE L'ENVIRONNEMENT COMMERCIAL
### 4.1 Tissu commercial existant
### 4.2 Flux de clientèle potentielle
### 4.3 Accessibilité et stationnement
### 4.4 Zone de chalandise primaire et secondaire

## 5. ÉTUDE DE LA CONCURRENCE
### 5.1 Concurrents directs
### 5.2 Concurrents indirects
### 5.3 Positionnement concurrentiel

## 6. ÉVALUATION DU POTENTIEL COMMERCIAL
### 6.1 Analyse de la demande locale
### 6.2 Adéquation concept / marché local
### 6.3 Facteurs de risque identifiés (utilise des formulations prudentes)
### 6.4 Facteurs favorables identifiés

## 7. SYNTHÈSE ET PRÉCONISATIONS
Conclusions factuelles. Points de vigilance. Recommandations méthodologiques.
NE GARANTIS AUCUN RÉSULTAT. Utilise « il semble », « les données suggèrent », etc.

## 8. SOURCES ET MÉTHODOLOGIE
Sources de données utilisées. Limites de l'analyse. Date de référence.

═══════════════════════════════════════
CONSIGNES RÉDACTIONNELLES IMPÉRATIVES
═══════════════════════════════════════
- Minimum 800 mots de contenu analytique
- Formulations prudentes obligatoires (jamais de garantie)
- Données chiffrées contextualisées
- Respecter la structure exacte ci-dessus
- Langue : français professionnel et soutenu
"""


def _build_snapshot_text(snap: Optional[_Snapshot]) -> str:
    if not snap:
        return "Données démographiques non disponibles pour cette analyse."
    lines = []
    if snap.population:
        lines.append(f"- Population : {snap.population:,.0f} habitants")
    if snap.menages:
        lines.append(f"- Ménages : {snap.menages:,.0f}")
    if snap.densitePop:
        lines.append(f"- Densité de population : {snap.densitePop:,.1f} hab/km²")
    if snap.revenuMedianFiscal:
        lines.append(f"- Revenu médian fiscal : {snap.revenuMedianFiscal:,.0f} €/an")
    if snap.tauxChomage:
        lines.append(f"- Taux de chômage : {snap.tauxChomage:.1f}%")
    if snap.nombreEtablissements:
        lines.append(f"- Nombre d'établissements actifs : {snap.nombreEtablissements:,.0f}")
    if snap.superficieKm2:
        lines.append(f"- Superficie : {snap.superficieKm2:.1f} km²")
    if snap.tauxUrbanisation:
        lines.append(f"- Taux d'urbanisation : {snap.tauxUrbanisation:.1f}%")
    if snap.evolutionPop5ans:
        lines.append(f"- Évolution de la population sur 5 ans : {snap.evolutionPop5ans:+.1f}%")
    if snap.ageMoyenPopulation:
        lines.append(f"- Âge moyen de la population : {snap.ageMoyenPopulation:.1f} ans")
    return "\n".join(lines) if lines else "Données partielles disponibles."


def _parse_sections(text: str) -> list[tuple[str, str]]:
    """Parse markdown ## sections into (title, content) pairs."""
    import re
    sections = []
    parts = re.split(r"\n## ", text)
    for part in parts:
        if not part.strip():
            continue
        lines = part.strip().split("\n", 1)
        title = lines[0].lstrip("#").strip()
        content = lines[1].strip() if len(lines) > 1 else ""
        sections.append((title, content))
    return sections


def _build_elm_story(story, sections, address_str, concept_str, generated_at):
    _cover_page(
        story,
        doc_type="Étude de Marché Local",
        title=f"ELM — {address_str}",
        subtitle=f"Concept : {concept_str}",
        meta_lines=[
            f"Date de génération : {generated_at}",
            "Document confidentiel — Usage interne",
        ],
    )

    # Identity card
    _section(story, "Fiche d'identité du projet")
    _kv_table(story, [
        ("Adresse", address_str),
        ("Concept", concept_str),
        ("Type de document", "Étude de Marché Local (ELM)"),
        ("Date d'analyse", generated_at),
        ("Référence légale", "Art. L330-3 Code de commerce — Loi Doubin"),
    ])

    # Main sections
    for title, content in sections:
        level = 1
        if title.startswith("###"):
            title = title.lstrip("# ").strip()
            level = 3
        elif "." in title.split()[0] and title[0].isdigit():
            level = 1
        _section(story, title, level=level)

        # Handle sub-sections within content
        import re
        sub_parts = re.split(r"\n### ", content)
        for sub in sub_parts:
            if sub.startswith("#"):
                sub_lines = sub.lstrip("# ").split("\n", 1)
                _section(story, sub_lines[0].strip(), level=3)
                if len(sub_lines) > 1:
                    _para(story, sub_lines[1])
            else:
                _para(story, sub)

    _disclaimer(story)


@router.post("/elm")
async def generate_elm(req: ElmRequest):
    rue = f"{req.address.rue}, " if req.address.rue else ""
    address_str = f"{rue}{req.address.codePostal} {req.address.ville}".strip()
    concept_str = req.concept.nom or "Concept non précisé"
    naf = ", ".join(req.concept.nafCodes) if req.concept.nafCodes else "Non précisés"
    snapshot_text = _build_snapshot_text(req.snapshot)
    generated_at = datetime.now().strftime("%d/%m/%Y à %H:%M")

    prompt = _ELM_PROMPT.format(
        rue=rue,
        cp=req.address.codePostal,
        ville=req.address.ville or "Non précisée",
        concept=concept_str,
        secteur=req.concept.secteurActivite or "Non précisé",
        naf=naf,
        snapshot_text=snapshot_text,
    )

    raw_text = await chat(system=_SYSTEM, user=prompt, max_tokens=4096)

    # Compliance check
    compliance_score = check_compliance(raw_text)
    if compliance_score < 90:
        violations = get_violations(raw_text)
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Le document généré ne respecte pas les critères de conformité (score < 90)",
                "compliance_score": compliance_score,
                "violations": violations[:10],
            },
        )

    # Build PDF
    sections = _parse_sections(raw_text)

    def build_story(story):
        _build_elm_story(story, sections, address_str, concept_str, generated_at)

    pdf_base64 = build_pdf(build_story, f"ELM — {address_str}")

    return {
        "pdf_base64": pdf_base64,
        "compliance_score": compliance_score,
        "address": address_str,
        "concept": concept_str,
        "generated_at": generated_at,
    }