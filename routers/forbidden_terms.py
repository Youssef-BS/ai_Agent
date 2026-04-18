"""
French franchise law compliance checker.
Screens generated documents for forbidden terms that could constitute
misleading promises under Loi Doubin (loi n° 89-1008) and related regulations.
"""

import re

FORBIDDEN_TERMS: list[str] = [
    # ── Garanties de résultats ────────────────────────────────────────────────
    "garanti", "garantie", "garanties", "garantis",
    "sans risque", "zéro risque", "risque nul", "risque zéro",
    "sans aucun risque", "risque inexistant", "risque limité à zéro",
    # ── Promesses de bénéfices / rentabilité ─────────────────────────────────
    "bénéfice garanti", "bénéfices garantis", "profit garanti", "profits garantis",
    "rentabilité garantie", "rentabilité assurée", "rentabilité certaine",
    "revenus garantis", "revenu garanti", "gains garantis", "gain garanti",
    "chiffre d'affaires garanti", "ca garanti", "ca assuré",
    "revenus assurés", "gains assurés", "résultats garantis",
    "résultat garanti", "performances garanties", "performance garantie",
    # ── Promesses de succès ───────────────────────────────────────────────────
    "succès assuré", "succès garanti", "succès certain",
    "réussite assurée", "réussite garantie", "réussite certaine",
    "ne peut pas échouer", "ne peut échouer", "immanquablement",
    "infailliblement", "coup sûr", "valeur sûre garantie",
    "toujours rentable", "jamais perdant", "100% rentable",
    "rentable à 100%", "sans échec possible",
    # ── Retour sur investissement ─────────────────────────────────────────────
    "roi garanti", "retour sur investissement garanti",
    "retour sur investissement assuré", "rentabilisé en",
    "amortissement garanti", "remboursé en", "payback garanti",
    # ── Projections présentées comme certitudes ───────────────────────────────
    "vous gagnerez exactement", "vous toucherez exactement",
    "vous percevrez exactement", "vous encaisserez",
    "vous réaliserez un bénéfice de", "votre bénéfice sera de",
    "votre chiffre d'affaires sera de", "votre ca sera de",
    "vous gagnerez au minimum", "revenus minimums garantis",
    "minimum garanti", "plancher de revenus",
    # ── Formulations trompeuses sur la concurrence ────────────────────────────
    "aucune concurrence", "sans concurrence", "marché sans concurrents",
    "monopole de fait", "exclusivité de marché garantie",
    "leader incontesté garanti", "meilleur du marché garanti",
    # ── Formulations sur l'exclusivité territoriale trompeuses ───────────────
    "territoire exclusif garanti", "zone exclusive garantie",
    "aucun concurrent dans votre zone", "zone protégée à 100%",
    # ── Termes de certitude absolue ───────────────────────────────────────────
    "certainement rentable", "assurément profitable",
    "forcément bénéficiaire", "obligatoirement gagnant",
    "à coup sûr", "il est certain que vous gagnerez",
    "vous allez forcément réussir", "votre succès est assuré",
    # ── Promesses de croissance ───────────────────────────────────────────────
    "croissance garantie", "expansion garantie", "développement garanti",
    "croissance assurée", "progression garantie",
    # ── Termes financiers trompeurs ───────────────────────────────────────────
    "dividendes garantis", "dividende garanti",
    "plus-value garantie", "plus-values garanties",
    "valorisation garantie", "augmentation de valeur garantie",
    # ── Formulations sur les risques ──────────────────────────────────────────
    "investissement sans risque", "placement sans risque",
    "mise de fonds récupérée à coup sûr", "capital garanti",
    "perte impossible", "vous ne pouvez pas perdre",
    # ── Comparaisons trompeuses ───────────────────────────────────────────────
    "meilleur investissement", "meilleure franchise garantie",
    "réseau le plus rentable garanti", "franchise la plus sûre",
    # ── Références à des résultats passés présentés comme futurs ─────────────
    "comme tous nos franchisés qui gagnent", "tous nos franchisés sont rentables",
    "aucun franchisé n'a jamais perdu", "100% de nos franchisés réussissent",
    "taux d'échec nul", "zéro échec dans notre réseau",
    # ── Termes interdits spécifiques au DIP ──────────────────────────────────
    "information précontractuelle certifiant", "document certifiant les gains",
    "dip certifiant la rentabilité",
    # ── Formulations sur la durée de rentabilité trop précises ───────────────
    "rentable dès le premier mois garanti", "bénéficiaire dès le premier trimestre garanti",
    "retour sur investissement en 6 mois garanti",
    # ── Promesses sur la demande ──────────────────────────────────────────────
    "demande illimitée garantie", "clientèle garantie",
    "clients assurés", "flux de clients garanti",
    "achalandage garanti",
    # ── Termes de manipulation ────────────────────────────────────────────────
    "c'est la chance de votre vie", "opportunité unique garantie",
    "ne ratez pas cette occasion garantie de succès",
    "investissement miracle", "solution miracle garantie",
    # ── Formulations présomptueuses ───────────────────────────────────────────
    "votre fortune est faite", "enrichissement assuré",
    "indépendance financière garantie", "liberté financière garantie",
    # ── Formulations sur les pertes ───────────────────────────────────────────
    "aucune perte possible", "pertes impossibles",
    "déficit impossible", "vous ne serez jamais en perte",
    # ── Garanties sur le soutien réseau ───────────────────────────────────────
    "accompagnement garanti 24h/24 7j/7 à vie",
    "soutien illimité et garanti",
    # ── Formulations abusives sur les statistiques ────────────────────────────
    "statistiquement impossible d'échouer",
    "mathématiquement rentable",
    "scientifiquement prouvé que vous réussirez",
]

# Compile patterns once at module load
_PATTERNS = [re.compile(r'\b' + re.escape(term) + r'\b', re.IGNORECASE) for term in FORBIDDEN_TERMS]


def check_compliance(text: str) -> int:
    """
    Check text for forbidden terms.

    Returns a compliance score 0–100:
      - 100 = no forbidden terms found
      - Each unique forbidden term found reduces the score by 5 points
      - Score floor is 0
    """
    if not text:
        return 100

    found = set()
    lower_text = text.lower()

    for i, pattern in enumerate(_PATTERNS):
        if pattern.search(lower_text):
            found.add(FORBIDDEN_TERMS[i])

    penalty = len(found) * 5
    score = max(0, 100 - penalty)
    return score


def get_violations(text: str) -> list[str]:
    """Return all forbidden terms found in the text."""
    found = []
    lower_text = text.lower()
    for i, pattern in enumerate(_PATTERNS):
        if pattern.search(lower_text):
            found.append(FORBIDDEN_TERMS[i])
    return found