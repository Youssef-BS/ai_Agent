"""
POST /generate/egm
Étude Géo-Marketing nationale — ~3–4 h generation.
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
    _section,
    build_pdf,
)

router = APIRouter()


# ── Pydantic models ────────────────────────────────────────────────────────────
class _ConceptInput(BaseModel):
    nom: str = ""
    secteurActivite: str = ""
    nafCodes: list[str] = []


class EgmRequest(BaseModel):
    concept: _ConceptInput = _ConceptInput()
    perimetre: str = "national"           # national | region | departement
    codePerimetre: Optional[str] = None   # e.g. "75" for Paris dept
    companyId: Optional[str] = None
    requestedBy: Optional[str] = None


# ── Prompt ─────────────────────────────────────────────────────────────────────
_SYSTEM = (
    "Tu es un consultant senior en géomarketing national et stratégie de franchise en France. "
    "Tu rédiges des études géo-marketing exhaustives, rigoureuses et conformes à la réglementation. "
    "Tu n'utilises JAMAIS de formulations garantissant des résultats, une rentabilité ou un succès commercial. "
    "Toutes tes analyses sont prudentes, basées sur des sources officielles (INSEE, CCI, Banque de France). "
    "Tu rédiges exclusivement en français professionnel et soutenu."
)

_EGM_PROMPT = """Rédige une Étude Géo-Marketing (EGM) nationale exhaustive et professionnelle pour le réseau franchise décrit ci-dessous.

═══════════════════════════════════════
DONNÉES D'ENTRÉE
═══════════════════════════════════════
Concept / Enseigne : {concept}
Secteur d'activité : {secteur}
Codes NAF : {naf}
Périmètre d'analyse : {perimetre}{code_perimetre}

═══════════════════════════════════════
STRUCTURE REQUISE (respecte exactement ces sections)
═══════════════════════════════════════

## 1. RÉSUMÉ EXÉCUTIF
Synthèse stratégique en 4-6 phrases. Contexte de marché. Principaux enseignements.

## 2. PRÉSENTATION DU CONCEPT ET DU SECTEUR
### 2.1 Description du concept franchise
### 2.2 Positionnement sectoriel
### 2.3 Cadre réglementaire applicable (codes NAF, obligations légales)

## 3. ANALYSE DU MARCHÉ NATIONAL
### 3.1 Taille et structure du marché
### 3.2 Tendances et évolutions récentes
### 3.3 Dynamiques de consommation
### 3.4 Impact des facteurs macro-économiques

## 4. ANALYSE DÉMOGRAPHIQUE ET TERRITORIALE
### 4.1 Répartition de la population cible
### 4.2 Bassins de vie et zones d'attractivité
### 4.3 Déserts commerciaux et zones de sur-densité
### 4.4 Évolutions démographiques prospectives

## 5. ANALYSE CONCURRENTIELLE NATIONALE
### 5.1 Cartographie des réseaux concurrents
### 5.2 Benchmarks sectoriels
### 5.3 Barrières à l'entrée
### 5.4 Positionnement différenciant

## 6. SECTORISATION ET ZONES POTENTIELLES
### 6.1 Méthodologie de sectorisation
### 6.2 Zones géographiques prioritaires (Tier 1)
### 6.3 Zones de développement secondaires (Tier 2)
### 6.4 Zones déconseillées ou à risque élevé
### 6.5 Critères de sélection des emplacements

## 7. ANALYSE DES RISQUES SECTORIELS
### 7.1 Risques de marché
### 7.2 Risques réglementaires
### 7.3 Risques opérationnels
### 7.4 Facteurs d'atténuation

## 8. STRATÉGIE DE DÉPLOIEMENT RÉSEAU
### 8.1 Approche de maillage territorial
### 8.2 Séquençage du déploiement suggéré
### 8.3 Critères de sélection des franchisés
### 8.4 Points de vigilance clés

## 9. SYNTHÈSE STRATÉGIQUE
Conclusions objectives. Points d'attention. Recommandations méthodologiques.
NE GARANTIS AUCUN RÉSULTAT. Toutes les formulations doivent être prudentes.

## 10. SOURCES ET MÉTHODOLOGIE
Sources officielles. Limites de l'analyse. Date de référence des données.

═══════════════════════════════════════
CONSIGNES RÉDACTIONNELLES IMPÉRATIVES
═══════════════════════════════════════
- Minimum 1 500 mots de contenu analytique
- Aucune garantie de résultat, rentabilité ou succès
- Formulations prudentes : « il semble », « les données indiquent », « on peut observer »
- Données factuelles et chiffrées avec sources citées
- Structure exacte ci-dessus respectée
- Français professionnel et soutenu
"""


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


def _build_egm_story(story, sections, concept_str, perimetre_str, generated_at):
    _cover_page(
        story,
        doc_type="Étude Géo-Marketing Nationale",
        title=f"EGM — {concept_str}",
        subtitle=f"Périmètre : {perimetre_str}",
        meta_lines=[
            f"Date de génération : {generated_at}",
            "Document confidentiel — Usage interne réseau",
        ],
    )

    # Identity card
    _section(story, "Fiche d'identité de l'étude")
    _kv_table(story, [
        ("Enseigne / Concept", concept_str),
        ("Périmètre d'analyse", perimetre_str),
        ("Type de document", "Étude Géo-Marketing (EGM)"),
        ("Date d'analyse", generated_at),
        ("Référence légale", "Art. L330-3 Code de commerce — Loi Doubin"),
    ])

    for title, content in sections:
        level = 1
        _section(story, title, level=level)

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


@router.post("/egm")
async def generate_egm(req: EgmRequest):
    concept_str = req.concept.nom or "Concept non précisé"
    naf = ", ".join(req.concept.nafCodes) if req.concept.nafCodes else "Non précisés"
    perimetre_label = {"national": "National (France entière)", "region": "Région", "departement": "Département"}.get(
        req.perimetre, req.perimetre
    )
    perimetre_str = perimetre_label + (f" ({req.codePerimetre})" if req.codePerimetre else "")
    generated_at = datetime.now().strftime("%d/%m/%Y à %H:%M")

    code_perimetre_text = f" ({req.codePerimetre})" if req.codePerimetre else ""

    prompt = _EGM_PROMPT.format(
        concept=concept_str,
        secteur=req.concept.secteurActivite or "Non précisé",
        naf=naf,
        perimetre=perimetre_label,
        code_perimetre=code_perimetre_text,
    )

    raw_text = await chat(system=_SYSTEM, user=prompt, max_tokens=8192)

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
        _build_egm_story(story, sections, concept_str, perimetre_str, generated_at)

    pdf_base64 = build_pdf(build_story, f"EGM — {concept_str}")

    return {
        "pdf_base64": pdf_base64,
        "compliance_score": compliance_score,
        "concept": concept_str,
        "perimetre": perimetre_str,
        "generated_at": generated_at,
    }