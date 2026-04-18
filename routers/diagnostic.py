"""
POST /generate/diagnostic
Quick 2–3 minute location viability check.
Returns JSON (no PDF). Synchronous AI call.
"""

import json
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .forbidden_terms import check_compliance, get_violations
from .llm_client import chat

router = APIRouter()


class _Address(BaseModel):
    rue: str = ""
    codePostal: str = ""
    ville: str = ""
    coordonnees: dict = {}


class DiagnosticRequest(BaseModel):
    address: _Address
    concept: str = ""
    nafCodes: list[str] = []


_SYSTEM = (
    "Tu es un expert senior en géomarketing et droit de la franchise française. "
    "Tu fournis des analyses objectives, factuelles et prudentes. "
    "Tu ne fais JAMAIS de promesse de résultats, de rentabilité ou de succès. "
    "Tu te conformes strictement à la loi Doubin et au Code de commerce français."
)

_PROMPT_TEMPLATE = """Effectue un diagnostic rapide de viabilité commerciale pour le projet franchise suivant.

DONNÉES D'ENTRÉE :
- Adresse : {rue}{cp} {ville}
- Concept franchise : {concept}
- Codes NAF : {naf}

BARÈME DE SCORE (applique-le rigoureusement) :
- 0–25  : zone très défavorable (rurale isolée, déclin démographique, concurrence saturée)
- 26–45 : zone défavorable (faible densité, peu de flux, secteur difficile)
- 46–60 : zone neutre (potentiel limité, risques identifiés)
- 61–75 : zone favorable (bonne accessibilité, demande avérée, concurrence modérée)
- 76–90 : zone très favorable (forte densité, flux élevé, concept adapté)
- 91–100: zone exceptionnelle (emplacement premium, demande forte, peu de concurrence directe)

RÈGLE IMPORTANTE : le score DOIT varier selon la ville et le concept.
Paris centre = zone dense, flux fort → score élevé si concept adapté.
Village rural = faible densité → score bas.
Concept saturé dans la zone → pénalise le score.

CONSIGNES STRICTES :
1. Ne garantis aucun résultat, rentabilité ou succès.
2. Utilise des formulations prudentes (« semble », « indique », « suggère »).
3. Base-toi sur les caractéristiques réelles connues de la ville : taille, densité, type d'économie.
4. Ton analyse doit être neutre, professionnelle et factuelle.

Réponds UNIQUEMENT avec un objet JSON valide (sans texte autour) respectant exactement cette structure :
{{
  "score": <entier entre 0 et 100 calculé selon le barème ci-dessus>,
  "opportunite": <"faible" si score<46 | "moyenne" si score<61 | "forte" si score<81 | "excellente" si score>=81>,
  "recommandation": "<2 à 4 phrases factuelles justifiant le score en français>",
  "indicateurs": {{
    "accessibilite": "<faible|moyenne|bonne|excellente>",
    "concurrence": "<faible|modérée|forte|saturée>",
    "potentielCommercial": "<faible|moyen|fort|exceptionnel>",
    "demographieLocale": "<défavorable|neutre|favorable|très favorable>",
    "fluxPietonnierEstime": "<faible|moyen|fort|très fort>"
  }}
}}"""


@router.post("/diagnostic")
async def generate_diagnostic(req: DiagnosticRequest):
    naf = ", ".join(req.nafCodes) if req.nafCodes else "Non précisés"
    rue = f"{req.address.rue}, " if req.address.rue else ""
    cp = req.address.codePostal

    prompt = _PROMPT_TEMPLATE.format(
        rue=rue,
        cp=cp,
        ville=req.address.ville or "Non précisée",
        concept=req.concept or "Non précisé",
        naf=naf,
    )

    raw = await chat(system=_SYSTEM, user=prompt, max_tokens=1024)

    # Extract JSON robustly
    json_match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not json_match:
        raise HTTPException(status_code=500, detail="Le service IA a retourné une réponse invalide")

    try:
        result = json.loads(json_match.group())
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Erreur de parsing JSON : {exc}") from exc

    # Override numeric score with a computed score derived from qualitative indicators
    # (the model's numeric score is unreliable — gemma3:4b always returns ~65)
    indicateurs = result.get("indicateurs", {})
    if indicateurs:
        _ACCESSIBILITE = {"faible": 10, "moyenne": 30, "bonne": 70, "excellente": 90}
        _CONCURRENCE   = {"saturée": 10, "forte": 30, "modérée": 70, "faible": 90}  # inverted: less competition = better
        _POTENTIEL     = {"faible": 10, "moyen": 30, "fort": 70, "exceptionnel": 90}
        _DEMO          = {"défavorable": 10, "neutre": 30, "favorable": 70, "très favorable": 90}
        _FLUX          = {"faible": 10, "moyen": 30, "fort": 70, "très fort": 90}

        def _get(mapping, key):
            return mapping.get((indicateurs.get(key) or "").strip().lower(), 50)

        computed = round((
            _get(_ACCESSIBILITE, "accessibilite") +
            _get(_CONCURRENCE,   "concurrence") +
            _get(_POTENTIEL,     "potentielCommercial") +
            _get(_DEMO,          "demographieLocale") +
            _get(_FLUX,          "fluxPietonnierEstime")
        ) / 5)

        result["score"] = computed

        # Derive opportunite from computed score
        if computed < 46:
            result["opportunite"] = "faible"
        elif computed < 61:
            result["opportunite"] = "moyenne"
        elif computed < 81:
            result["opportunite"] = "forte"
        else:
            result["opportunite"] = "excellente"

    # Compliance check on full generated content (recommandation + indicateurs)
    full_text = " ".join(filter(None, [
        result.get("recommandation", ""),
        " ".join(str(v) for v in indicateurs.values()) if indicateurs else "",
        raw,  # also check the raw LLM output
    ]))
    compliance_score = check_compliance(full_text)

    if compliance_score < 90:
        violations = get_violations(full_text)
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Le contenu généré ne respecte pas les critères de conformité (score < 90)",
                "compliance_score": compliance_score,
                "violations": violations[:10],
            },
        )

    result["compliance_score"] = compliance_score
    return result