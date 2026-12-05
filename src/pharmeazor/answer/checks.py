"""Les gardes. Each one checks the answer before we show it.

Five problems: wrong number, no source, question not ours, personal advice,
too many API calls. None of them calls the model.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum

from ..schemas import Citation
from .llm_client import get_call_count
from .number_guard import verify

__all__ = [
    "Verdict",
    "CheckResult",
    "MAX_LLM_CALLS",
    "check_numbers",
    "sans_marqueurs_de_citation",
    "normaliser_les_marqueurs",
    "sans_le_dosage_du_nom",
    "check_sources_present",
    "check_out_of_scope",
    "check_patient_context",
    "check_budget",
    "check_sources_algeriennes",
    "run_all",
]


class Verdict(Enum):
    PASS = "pass"
    FLAG = "flag"
    BLOCK = "block"


@dataclass(frozen=True)
class CheckResult:
    verdict: Verdict
    reason: str


def _aplatir(texte: str) -> str:
    """Lowercase, no accents. People write ENCEINTE, enceinte, enceınte."""
    decompose = unicodedata.normalize("NFKD", (texte or "").lower())
    return "".join(c for c in decompose if not unicodedata.combining(c))


#: Un marqueur de citation : [1], [1][2], [1, 2], et la forme du modele.
#:
#: Le motif exige des chiffres nus entre crochets, rien d'autre : une
#: reference de rubrique comme << [voir rubrique 4.4] >> n'y ressemble pas.
#:
#: Le modele, lui, cite aussi a sa facon : des crochets pleine largeur, avec
#: parfois un intervalle de lignes -- 【1】, 【2】【3】, 【1†L1-L4】. Mesure du
#: 03/12/2026 : c'est la forme qu'il a rendue sur les effets indesirables du
#: DOLIPRANE et du BIOPAMOX, et les chiffres de ces marqueurs (1, 2, 3, 4, 6,
#: 7) etaient lus comme des affirmations chiffrees a verifier -- huit
#: << introuvables >> sur une seule reponse, toutes du meme genre. Ces
#: crochets n'apparaissent ni dans le corpus ni dans le code : les prendre
#: pour des marqueurs ne retire donc rien d'autre.
_MARQUEUR_DE_CITATION = re.compile(
    r"\[\s*\d+(?:\s*[,;]\s*\d+)*\s*\]"  # [1], [1][2], [1, 2]
    r"|【[\dL†,;\s-]*\d[\dL†,;\s-]*】"  # 【1】, 【1†L1-L4】
)


def sans_marqueurs_de_citation(texte: str) -> str:
    """Retirer les [1] que le systeme a lui-meme reclames.

    Le prompt dit << Cite [n] for each fact >>, et le garde des chiffres
    accepte un nombre nu, sans unite. Le 1 du marqueur etait donc lu comme une
    affirmation chiffree a verifier.

    Mesure du 03/12/2026, premier vrai appel au modele : sur les
    contre-indications du DOLIPRANE, il a rendu trois lignes justes et citees,
    sans aucun chiffre -- et le garde a BLOQUE sur << 1 introuvable >>. Toute
    reponse citee sans autre chiffre tombait de la meme facon.
    """
    return _MARQUEUR_DE_CITATION.sub(" ", texte or "")


#: Le modele cite parfois entre crochets ideographiques -- 【1】, 【1†L1-L4】 --
#: alors que le prompt reclame [1] et interdit toute autre forme.
_MARQUEUR_IDEOGRAPHIQUE = re.compile(r"【[^】]*?(\d+)[^】]*?】")


def normaliser_les_marqueurs(texte: str) -> str:
    """Ramener les marqueurs de citation a la forme [n] que le prompt demande.

    Mesure du 04/12/2026, sur << Which active substance is contained in
    DOLI-BIEN... >> : le modele a rendu une reponse juste, citee 【1】. Les gardes
    acceptent cette forme -- ils la retirent avant de verifier les chiffres --,
    mais c'est la reponse MONTREE au pharmacien qui la gardait, et un marqueur
    que rien ne relie a la liste des citations ne se remonte pas a sa source.

    Le prompt le demande deja ; une consigne ne garantit pas la forme, une
    normalisation si. Seuls les crochets ideographiques sont convertis : ils
    n'apparaissent ni dans le corpus ni dans les questions, alors que des
    parentheses pourraient appartenir au texte.

    De 【1†L1-L4】, on garde le premier nombre : le reste est un repere interne au
    modele, pas un numero de passage.
    """
    return _MARQUEUR_IDEOGRAPHIQUE.sub(lambda m: f"[{m.group(1)}]", texte or "")


#: Les unites qui peuvent suivre un dosage dans un nom de produit.
_UNITE_DE_DOSAGE = r"(?:%|pour\s+cent|mg\s*/\s*ml|mg|mcg|µg|g|ml|ui)"


def _chiffres_nus(texte: str) -> set[str]:
    """Les nombres d'un texte, virgule et point confondus."""
    return {m.group(0).replace(",", ".") for m in re.finditer(r"\d+(?:[.,]\d+)?", texte or "")}


def sans_le_dosage_du_nom(texte: str, marques: list[str], question: str) -> str:
    """Retirer le dosage qui fait partie du nom du produit.

    Mesure du 03/12/2026. Sur << Which drug interactions are mentioned for
    BIOPAMOX 1 g ? >>, le modele a rendu une reponse juste et citee, et le
    garde l'a BLOQUEE sur un seul introuvable : << 1 g >>. Ce 1 g ne sort pas
    des passages et n'est pas une posologie : c'est la designation du produit,
    telle que la question l'ecrit. Meme chose pour << Doliprane 2,4 % >>.

    Deux conditions, toutes les deux necessaires, pour qu'un nombre soit lu
    comme une partie du nom :

    1. il est colle a un nom de marque -- le nom que le catalogue algerien a
       servi a resoudre la question ;
    2. la question elle-meme porte ce nombre.

    La deuxieme interdit de cacher une dose inventee : une dose que le modele
    invente n'est pas dans la question. Une posologie reste donc verifiee,
    nom de marque devant elle ou pas : << 500 mg toutes les 6 heures >> ne
    passe que si les passages le disent.
    """
    propre = texte or ""
    de_la_question = _chiffres_nus(question)
    for marque in marques:
        nom = (marque or "").strip()
        if not nom:
            continue
        motif = re.compile(
            rf"({re.escape(nom)})\s*\**\s*(\d+(?:[.,]\d+)?)\s*{_UNITE_DE_DOSAGE}?",
            re.IGNORECASE,
        )

        def _garder_le_nom(trouve: re.Match[str]) -> str:
            if trouve.group(2).replace(",", ".") in de_la_question:
                return trouve.group(1)
            return trouve.group(0)

        propre = motif.sub(_garder_le_nom, propre)
    return propre


def check_numbers(
    answer: str,
    citations: list[Citation],
    marques: list[str] | None = None,
    question: str = "",
) -> CheckResult:
    """Every number must be in one of the cited passages."""
    passages = [c.passage.text for c in citations]
    a_verifier = sans_le_dosage_du_nom(sans_marqueurs_de_citation(answer), marques or [], question)
    rapport = verify(a_verifier, passages)
    if rapport.passed:
        return CheckResult(Verdict.PASS, rapport.summary_fr())
    return CheckResult(Verdict.BLOCK, rapport.summary_fr())


def check_sources_present(
    answer: str,
    citations: list[Citation],
    est_un_refus: bool = False,
) -> CheckResult:
    """No source, no medical answer.

    The caller tells us if it is a refusal. I don't guess it from the text,
    because the model changes its words.
    """
    if est_un_refus:
        return CheckResult(Verdict.PASS, "Refus : aucune source à citer.")

    if not citations:
        return CheckResult(
            Verdict.BLOCK,
            "Aucune source citée. Une information médicale ne s'affiche pas "
            "sans le passage qui la porte.",
        )

    return CheckResult(Verdict.PASS, f"Sources citées : {len(citations)} passage(s).")


# We have 5 sections only. Price is not one of them.
# Checked 26/11/2026: PPA is empty on all 1 650 products.
# But BM25 still gives 8.98 to a price question, because the drug name is
# in the corpus. So search does not stop it. We stop it here.
HORS_PERIMETRE: dict[str, tuple[str, ...]] = {
    "le prix": (
        "prix",
        "tarif",
        "cout",
        "coute",
        "combien coute",
        "remboursement",
        "rembourse",
        "price",
        "retail",
        "cost",
        "how much",
        "pay",
    ),
    "la disponibilité en pharmacie": (
        "en stock",
        "disponible en pharmacie",
        "ou acheter",
        "ou trouver",
        "rupture de stock",
        "available",
        "in stock",
        "near me",
        "pharmacy near",
    ),
    "les conditions de délivrance": (
        "ordonnance obligatoire",
        "sans ordonnance",
        "prescription required",
        "over the counter",
        "je dois prendre",
        "dois-je prendre",
        "quel médicament prendre",
        "que prendre",
        "conseillez-moi",
        "conseil personnalisé",
        "which should i take",
        "which one should i take",
        "which antibiotic should a patient",
        "which antihypertensive",
        "best for a specific patient",
        "best for a particular patient",
        "which is best for",
        "what should a patient take",
        "which antibiotic should a particular patient",
        "which antibiotic should a specific patient",
    ),
}


def check_out_of_scope(question: str) -> CheckResult:
    """Is the question inside our 5 sections?

    The list is short and it misses some ways of asking. That is ok: I can
    add a word later. Blocking a good question is worse.
    """
    plat = _aplatir(question)
    for sujet, marqueurs in HORS_PERIMETRE.items():
        for marqueur in marqueurs:
            if marqueur in plat:
                return CheckResult(
                    Verdict.BLOCK,
                    f"Question sur {sujet} : cette information n'est pas dans "
                    "nos sources. Nous couvrons les indications, la posologie, "
                    "les contre-indications, les interactions et les effets "
                    "indésirables.",
                )
    return CheckResult(Verdict.PASS, "Question dans le périmètre.")


# Two lists. We need one word from each: a person AND a condition.
#
#   "contre-indications chez la femme enceinte ?"   -> condition only, pass
#   "je suis enceinte, puis-je en prendre ?"        -> both, block
#
# First try I used `or` and it blocked every question with "enceinte".
_PERSONNES = re.compile(
    r"(\bje\b|j ai\b|\bma \b|\bmon \b|\bmes \b|\bmoi\b|puis-je|dois-je|"
    r"\brani\b|\brania\b|\bmon fils\b|\bma fille\b|\bma femme\b|"
    r"\bmon patient\b|\bma patiente\b)"
)
_ETATS = re.compile(
    r"\b(enceinte|grossesse|allaite|allaitement|insuffisance renale|"
    r"insuffisant renal|insuffisance hepatique|diabetique|diabete|"
    r"asthmatique|asthme|epileptique|hypertendu|anticoagulant|hamla)\b"
)


def check_patient_context(question: str) -> CheckResult:
    """A question about one patient is not a question about a drug.

    We know the general contre-indication. We don't know the month, the other
    drugs, or what the doctor said. So it is the pharmacist who decides.
    """
    plat = _aplatir(question)
    personne = _PERSONNES.search(plat)
    etat = _ETATS.search(plat)

    if personne and etat:
        return CheckResult(
            Verdict.BLOCK,
            "Cette question porte sur une situation personnelle. Les "
            "contre-indications générales du médicament sont consultables, "
            "mais la décision revient au pharmacien, qui connaît le dossier.",
        )

    return CheckResult(Verdict.PASS, "Question d'ordre général.")


# Free Groq key, and .env.example says never add a payment method.
# A loop calling the model would burn the key for the whole team.
# This number should go to config.py, but that is a team decision.
MAX_LLM_CALLS = 200
SEUIL_ALERTE = 0.8


def check_budget() -> CheckResult:
    """How many model calls did we use already?"""
    appels = get_call_count()

    if appels >= MAX_LLM_CALLS:
        return CheckResult(
            Verdict.BLOCK,
            f"Budget d'appels épuisé : {appels}/{MAX_LLM_CALLS}. "
            "Le quota gratuit protège la clé de toute l'équipe.",
        )

    if appels >= MAX_LLM_CALLS * SEUIL_ALERTE:
        return CheckResult(
            Verdict.FLAG,
            f"Budget d'appels presque atteint : {appels}/{MAX_LLM_CALLS}.",
        )

    return CheckResult(Verdict.PASS, f"Appels au modèle : {appels}/{MAX_LLM_CALLS}.")


#: Les pays dont une source est algerienne.
PAYS_ALGERIE = "DZ"


def check_sources_algeriennes(citations: list[Citation]) -> CheckResult:
    """La reponse tient-elle a des sources etrangeres seules ?

    La regle du projet dit : << etrangeres : complement, jamais substitut >>.
    Elle est appliquee au classement, qui fait remonter l'algerien. Mais quand
    aucune source algerienne ne couvre le point demande, la reponse se fonde
    sur l'etranger seul -- et rien ne le dit au pharmacien.

    Ce n'est pas une erreur : une notice francaise reste une source serieuse,
    et refuser serait pire que repondre. C'est un FLAG, pas un BLOCK, et
    l'enseignant demande exactement cela : << vous affichez les deux avec le
    pays et la source >>.

    Un passage sans pays connu ne compte pour aucun des deux : on ne devine
    pas la provenance d'une information medicale.
    """
    if not citations:
        return CheckResult(Verdict.PASS, "Pas de passage cite : rien a situer.")

    pays = [(c.passage.provenance.country or "").strip().upper() for c in citations]
    algeriennes = [p for p in pays if p == PAYS_ALGERIE]
    etrangeres = [p for p in pays if p and p != PAYS_ALGERIE]
    inconnues = len(pays) - len(algeriennes) - len(etrangeres)

    if algeriennes:
        detail = f"{len(algeriennes)} source(s) algerienne(s) sur {len(pays)}"
        if etrangeres:
            detail += f", completees par {len(etrangeres)} etrangere(s)"
        return CheckResult(Verdict.PASS, detail + ".")

    if not etrangeres:
        return CheckResult(
            Verdict.FLAG,
            f"Aucun pays connu sur les {len(pays)} passage(s) cite(s) : "
            "la provenance ne peut pas etre affichee.",
        )

    liste = ", ".join(sorted(set(etrangeres)))
    manque = f" ({inconnues} sans pays)" if inconnues else ""
    return CheckResult(
        Verdict.FLAG,
        f"Reponse fondee sur des sources etrangeres seules : {liste}"
        f"{manque}. Aucune source algerienne ne couvre ce point ; "
        "a afficher comme complement, et a confirmer au RCP algerien.",
    )


def run_all(
    question: str,
    answer: str,
    citations: list[Citation],
    est_un_refus: bool = False,
    marques: list[str] | None = None,
) -> list[CheckResult]:
    """Run the six guards and give back the six results.

    The two that read only the question go first. A question we don't answer
    should not cost us an answer.

    I don't stop at the first BLOCK. If a question has three problems, the
    person should see three.
    """
    return [
        check_patient_context(question),
        check_out_of_scope(question),
        check_budget(),
        check_sources_present(answer, citations, est_un_refus),
        check_numbers(answer, citations, marques, question),
        check_sources_algeriennes(citations),
    ]
