from __future__ import annotations

import datetime as _dt
import json
import re
import unicodedata
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from pharmeazor.answer.checks import (
    Verdict,
    normaliser_les_marqueurs,
    run_all,
    sans_marqueurs_de_citation,
)
from pharmeazor.answer.llm_client import ask_llm
from pharmeazor.collect.registry import SOURCES_EQUIVALENTES, SourceRegistry
from pharmeazor.config import MOLECULES_PROJET
from pharmeazor.normalize.substance import (
    parse_inn,
    substances_de,
    toutes_substances_visees,
)
from pharmeazor.registry import (
    interactions_of,
    noms_dans,
    resolve_dci,
    resolve_drug_ids,
    sans_dosage,
)
from pharmeazor.retrieve.bm25 import load_passages_index
from pharmeazor.schemas import Authority, Citation, Passage, Provenance

PASSAGES_ALL = Path("data/processed/passages_all.jsonl")

REFUSAL = "Information non trouvée dans les sources consultées."


@lru_cache(maxsize=4)
def load_passages_by_id(passages_file: Path = PASSAGES_ALL) -> dict[str, dict]:
    """Les passages ranges par identifiant, lus une fois et retenus.

    Mesure du 03/12/2026 : relire les 69 035 passages prend 3,8 s, et
    `retrieve()` le faisait a chaque question. Avec l'index BM25 reconstruit
    en meme temps, cela faisait 24,1 s d'attente par question.

    Le fichier devient un argument pour que les tests -- et les scripts qui
    travaillent sur un autre corpus -- ne soient pas obliges de passer par
    celui de la production.
    """
    by_id: dict[str, dict] = {}
    with Path(passages_file).open(encoding="utf-8") as fh:
        for line in fh:
            p = json.loads(line)
            by_id[str(p["passage_id"])] = p
    return by_id


#: Ce que rend :func:`extract_question` quand la reponse du modele est illisible.
#: Ni un drapeau d'erreur ni une exception : la liste vide fait repartir
#: `answer()` sur `noms_dans(question)`, c'est-a-dire sur le CATALOGUE. Le repli
#: est donc deterministe et sourcé, alors que le modele, lui, devine.
EXTRACTION_VIDE = {"drugs": [], "question_type": "other"}


def _json_du_modele(texte: str) -> dict | None:
    """Le premier objet JSON de la reponse, ou None si on n'en lit aucun.

    Mesure du 04/12/2026 : `extract_question` faisait `json.loads(ask_llm(...))`
    tout nu. Trois reponses pourtant correctes du modele le faisaient mourir --
    un bloc entoure de ``` ```json ```, une phrase avant l'accolade, une
    reponse vide quand la generation etait coupee -- et l'erreur affichee
    (`JSONDecodeError: Expecting value: line 1 column 1 (char 0)`) ne nommait
    ni le modele, ni les tokens, ni la question.
    """
    texte = (texte or "").strip()
    if not texte:
        return None

    # Un bloc de code : on garde ce qu'il y a dedans.
    if texte.startswith("```"):
        gardees = [x for x in texte.splitlines() if not x.strip().startswith("```")]
        texte = chr(10).join(gardees).strip()

    debut = texte.find("{")
    fin = texte.rfind("}")
    if debut == -1 or fin <= debut:
        return None

    try:
        lu = json.loads(texte[debut : fin + 1])
    except json.JSONDecodeError:
        return None

    return lu if isinstance(lu, dict) else None


def extract_question(question: str) -> dict:
    prompt = f"""Extract from this pharmacist question:
Question: {question}
Return JSON only: {{"drugs": [...], "question_type": "..."}}
If no drug, use empty list. If personal recommendation, use "other"."""
    lu = _json_du_modele(ask_llm(prompt))
    if lu is None:
        print(
            "[pipeline] le modele n'a pas rendu de JSON lisible : on lit les noms "
            "dans le catalogue a la place."
        )
        # Copie profonde : `dict(...)` partagerait la liste `drugs`, et un
        # appelant qui y ajoute un nom modifierait la constante pour tout le
        # processus. Le test `test_le_repli_est_une_copie` l'a montre.
        return {"drugs": [], "question_type": EXTRACTION_VIDE["question_type"]}
    return lu


def _ids_de(nom: str) -> list[str]:
    """Les identifiants d'un nom, avec le tiret lu comme une espace au besoin.

    Mesure du 04/12/2026 : le registre resout << DOLI BIEN >> (DZ-0008, DZ-0072,
    DZ-0089) mais ni << DOLI-BIEN >> ni << Doli-Bien >>. Le nom, ecrit avec son
    tiret dans la question, disparaissait du filtre sans un mot. A corriger a la
    source (le normaliseur du registre) ; en attendant, on reessaie sans tiret.
    """
    return resolve_drug_ids(nom) or resolve_drug_ids(nom.replace("-", " "))

def resolve_drugs(drug_names: list[str]) -> list[str]:
    """Résout les noms détectés, avec ou sans accents et tirets."""
    ids: list[str] = []

    for nom in drug_names:
        candidats = (
            nom,
            _sans_accents(nom),
            nom.replace("-", " "),
            _sans_accents(nom).replace("-", " "),
        )

        for candidat in candidats:
            resultat = resolve_drug_ids(candidat)

            if resultat:
                for drug_id in resultat:
                    if drug_id not in ids:
                        ids.append(drug_id)

                # On arrête seulement si CE nom a été résolu.
                break

    return ids

def _base_de(nom: str | None) -> str:
    """La substance débarrassée de son sel : AMOXICILLINE SODIQUE -> AMOXICILLINE.

    Le catalogue écrit le sel que contient le produit, les notices écrivent
    souvent la base, et la base française une troisième forme encore. Comparer
    les écritures telles quelles ne rapproche rien ; comparer les bases, si.
    """
    if not nom:
        return ""
    return (parse_inn(nom).base or nom).strip().upper()

def resolve_substances(drug_names: list[str]) -> list[str]:
    """Les substances derrière ces noms, réduites à leur base."""
    bases: list[str] = []

    for nom in drug_names:
        nom_normalise = _sans_accents(nom)
        dci = (
            resolve_dci(nom)
            or resolve_dci(nom_normalise)
            or resolve_dci(nom.replace("-", " "))
            or resolve_dci(nom_normalise.replace("-", " "))
        )

        candidat = dci or nom_normalise

        if not toutes_substances_visees(candidat, MOLECULES_PROJET):
            continue

        for partie in substances_de(candidat):
            base = _base_de(partie)
            if base and base not in bases:
                bases.append(base)

    return bases

def _concerne(p: dict, drug_ids: list[str], substances: list[str]) -> bool:
    """Ce passage parle-t-il bien du médicament demandé ?"""

    # Si le médicament a des identifiants, conserver le filtrage exact
    # pour les passages liés à un produit du catalogue.
    if p.get("drug_id") and drug_ids:
        return p["drug_id"] in drug_ids

    # Repli sur la substance, y compris pour les passages RCP
    # portant un drug_id, lorsque l'identifiant n'est pas disponible.
    if not substances:
        return False

    bases = p.get("dci_bases") or [
        _base_de(p.get("dci") or p.get("molecule"))
    ]

    substances_normalisees = {s.strip().upper() for s in substances}
    bases_normalisees = {str(b).strip().upper() for b in bases if b}

    # TOUTES les substances du passage doivent etre demandees, pas une seule.
    #
    # Mesure du 04/12/2026 : `any` laissait passer les associations. Sur les
    # contre-indications du DOLIPRANE (PARACETAMOL), 4 des 5 passages envoyes au
    # modele venaient du DOLIRHUMEPRO -- PARACETAMOL + PSEUDOEPHEDRINE +
    # DOXYLAMINE. Le modele lisait donc des contre-indications de
    # pseudoephedrine (tension, coeur) et les attribuait au DOLIPRANE : une
    # reponse fausse, mais fidele a ce qu'on lui donnait.
    #
    # Un ensemble vide est inclus dans n'importe quel autre : sans le test
    # d'existence, un passage sans substance lisible passerait toujours.
    return bool(bases_normalisees) and bases_normalisees <= substances_normalisees

PROFONDEUR_AVEC_FILTRE = 40
PROFONDEUR_SANS_FILTRE = 3

RUBRIQUES: dict[str, tuple[str, ...]] = {
    "contre_indications": (
        "contre-indication",
        "contre indication",
        "contraindication",
        "ne pas utiliser",
        "must not",
        "should not take",
        "allergy",
        "allergie",
    ),
    "effets_indesirables": (
        "effet indésirable",
        "effets indésirables",
        "side effect",
        "adverse",
        "undesirable",
        "secondaire",
    ),
    "interactions": (
    "interaction",
    "autres médicaments",
    "other medicines",
    "association",
    "taken together",
    "take together",
    "taken with",
    "take with",
    "combined with",
    "combine with",
    "combination with",
    "en même temps",
    "prendre avec",
    "pris avec",
    "associer",
    ),
    "posologie": ("posologie", "dose", "dosage", "administration", "how much"),
    "indications": ("indication", "indiqué", "indicated", "traite", "treats"),
}
POIDS_RUBRIQUE = 5.0

POIDS_AUTORITE = 0.15

#: Les sections du catalogue : elles nomment un produit, elles ne le decrivent
#: pas. Mesure du 04/12/2026 : leurs passages sont courts (produit 788
#: caracteres, equivalents 544, retrait 490) la ou les sections cliniques en
#: font ~1 280, et la normalisation de longueur de BM25 favorise le court. Sur
#: << indications therapeutiques du bisoprolol >>, les TROIS passages envoyes au
#: modele etaient des lignes de nomenclature -- << BISOPROLOL BEKER est un
#: medicament enregistre en Algerie >> --, soit zero information clinique.
#: Elles restent disponibles pour les questions qui portent sur le catalogue
#: lui-meme (forme, dosage, equivalents), ou aucune rubrique clinique n'est
#: demandee.
SECTIONS_CATALOGUE = frozenset({"produit", "retrait", "equivalents"})


#: Les signes que laisse un OCR qui a echoue sur une image. `<` et `>` n'en
#: font PAS partie : ils sont legitimes dans << Peu frequent (>= 1/1 000,
#: < 1/100) >>, qui revient dans tous les RCP.
_BRUIT_OCR = re.compile(r"[�~^`\{}|]")

#: Au-dela de cette part de signes de bruit, le passage n'est pas lisible.
#:
#: Mesure du 04/12/2026 sur les 69 278 passages. Les cinq passages les plus
#: bruites du corpus entier viennent tous du MEME document,
#: `paracetamol_doliprane_2.4_notice` -- l'OCR d'une photographie de notice
#: papier, dont le JSON source ne contient aucun texte de notice. Les deux
#: pires sont une TABLE DE DOSES PEDIATRIQUES PAR POIDS :
#:
#:     0,0989  << 2.5 ml de suspension ~!~a~'ad~ol 7 - 8 kg 90 mg de ... >>
#:     0,0406  << 12.5 mt de suspension ... 4RO ma de lSml de suspension >>
#:
#: << mt >> pour ml, << 4RO ma >> pour un nombre de milligrammes, << lSml >>
#: pour 15 ml. Un modele qui cite cela donne une dose fausse a un enfant, et
#: aucune verification ne peut le rattraper : la dose juste n'est nulle part
#: dans nos sources. Le passage suivant du corpus est a 0,0035, et aucun autre
#: document n'atteint 0,005 -- le seuil ne retient que cette notice-la.
#:
#: Le filtre est pose ICI, a la recherche, et non a la construction du corpus :
#: retirer cinq passages changerait la liste des identifiants, et
#: `EmbIndex._cache_utilisable` refuserait alors tout le cache des embeddings,
#: imposant un reencodage des 69 273 passages a chaque membre de l'equipe. Le
#: texte ne doit pas atteindre le modele ; il n'a pas besoin de disparaitre du
#: fichier.
PART_DE_BRUIT_MAXIMALE = 0.005


def _illisible(passage: dict) -> bool:
    """Le texte de ce passage est-il abime au point de ne plus rien dire ?"""
    texte = passage.get("text") or ""
    if len(texte) < 40:
        return False
    return len(_BRUIT_OCR.findall(texte)) / len(texte) >= PART_DE_BRUIT_MAXIMALE


#: Une masse suivie aussitot de << de >> puis d'un autre nombre : deux cellules
#: d'un tableau mises bout a bout. Un texte redige ecrit << 72 mg, soit 3 ml >>,
#: jamais << 72 mg de 3 ml >>.
_CELLULES_COLLEES = re.compile(r"\d+(?:[.,]\d+)?\s*(?:mg|g)\s+de\s+\d", re.IGNORECASE)


def _tableau_disloque(passage: dict) -> bool:
    """Ce passage est-il un tableau de doses dont les colonnes ont glisse ?

    Mesure du 04/12/2026. `paracetamol_doliprane_2.4_rcp` porte un tableau de
    doses pediatriques dont la colonne des milligrammes a glisse d'une ligne a
    l'extraction. Le produit titre 2,4 % -- 24 mg/ml -- donc chaque ligne se
    verifie par le calcul :

        poids      volume   mg ecrits    volume x 24
         5- 6 kg    3 ml      72 mg          72   juste
         7- 8 kg    4 ml     (absent)        96
         9-10 kg    5 ml      96 mg         120   FAUX
        14-16 kg    8 ml     120 mg         192   FAUX

    Interroge sur un enfant de 10 kg, le systeme a repondu << 96 mg, soit 5 ml
    >> : c'est exactement ce que le document dit, et c'est un cinquieme de
    moins que la dose. Le controle des chiffres a valide 3/3, parce que chaque
    nombre figure bien dans le passage -- il ne peut pas verifier que le nombre
    appartient a la bonne ligne.

    Rien d'autre ne signale ce defaut : ce passage ne porte aucun caractere de
    bruit, `_illisible` le laisse donc passer. Trois passages des 69 278 portent
    cette signature, tous de ce produit. Un passage de posologie redige --
    `bdm-67770378`, << De 6 a 9 ans (22-30kg) : 1 demi comprime par prise >> --
    ne la porte pas, et doit continuer a repondre.

    La dose juste n'est dans aucune de nos sources : la deduire du titrage
    serait un calcul de notre part, pas une citation. Le systeme doit donc se
    taire sur ce point et le declarer, jusqu'a ce que le tableau soit ressaisi
    a la main depuis le document d'origine.
    """
    return bool(_CELLULES_COLLEES.search(passage.get("text") or ""))


def _ecarte_du_catalogue(passage: dict, rubrique: str | None) -> bool:
    """Ce passage est-il une ligne de catalogue alors qu'on demande une rubrique clinique ?"""
    if rubrique not in RUBRIQUES:
        return False
    return (passage.get("section_type") or "") in SECTIONS_CATALOGUE


#: Ce que chaque rubrique du RCP veut dire, en clair. Sert a router une question
#: PAR LE SENS quand aucun mot-cle ne correspond -- l'enseignant demande
#: expressement de ne pas ajuster l'adaptateur de mots-cles sur le jeu de test,
#: et allonger `RUBRIQUES` a chaque question ratee serait exactement cela.
#:
#: Ces phrases decrivent la rubrique elle-meme, pas les questions : elles sont
#: ecrites une fois et ne changent pas selon ce qu'on evalue.
DESCRIPTIONS_RUBRIQUES: dict[str, str] = {
    "contre_indications": (
        "cas ou ce medicament ne doit pas etre utilise, situations qui "
        "interdisent ou empechent la prise, hypersensibilite, allergie"
    ),
    "effets_indesirables": (
        "effets secondaires et reactions indesirables observes sous traitement"
    ),
    "interactions": (
        "associations avec d'autres medicaments, interactions medicamenteuses"
    ),
    "posologie": (
        "dose a prendre, nombre de prises par jour, duree du traitement, "
        "mode d'administration"
    ),
    "indications": (
        "maladies, infections et troubles que ce medicament traite, "
        "a quoi il sert"
    ),
    # Les sections de catalogue sont routables elles aussi. Mesure du
    # 04/12/2026 : sans elles, << Quels sont les equivalents algeriens du
    # DOLI-BIEN 500MG comprime ? >> partait sur << posologie >> -- les mots
    # << 500MG >> et << comprime >> tirent de ce cote -- et le filtre clinique
    # ecartait alors les lignes de nomenclature, les seules algeriennes. Le
    # corpus porte huit sections ; le routeur n'en connaissait que cinq.
    "equivalents": (
        "medicaments equivalents, generiques interchangeables, "
        "autres marques de la meme substance"
    ),
    "produit": (
        "fiche catalogue du produit : son laboratoire, sa forme, "
        "son numero d'enregistrement en Algerie"
    ),
    "retrait": (
        "medicament retire du marche, suspension ou annulation "
        "d'enregistrement"
    ),
}

#: Sous ce cosinus, on prefere ne pas trancher.
#:
#: Mesure du 04/12/2026 sur 22 questions (les 15 ``answerable`` du jeu de test
#: plus 7 nouvelles) : les mots-cles decident 18 fois sur 22, et sur les 4
#: questions qu'ils laissent sans rubrique, le sens rend 0,839 et 0,842 pour les
#: deux reformulations cliniques -- toutes deux correctes -- contre 0,789 et
#: 0,825 pour deux questions de prix, qui n'ont pas de rubrique.
#:
#: Les deux groupes se CHEVAUCHENT : aucun seuil ne les separe. Ce n'est pas ce
#: seuil qui protege des questions de prix, c'est ``HORS_PERIMETRE`` dans
#: checks.py, qui les refuse independamment de la rubrique. Le seuil ne sert
#: qu'a s'abstenir quand rien ne ressort vraiment.
SEUIL_RUBRIQUE_PAR_LE_SENS = 0.80


def rubrique_par_les_mots(question: str) -> str | None:
    """La rubrique lue dans les mots de la question, si l'un d'eux la nomme."""
    q = _sans_accents(question).lower()
    for section, mots in RUBRIQUES.items():
        if any(_sans_accents(mot).lower() in q for mot in mots):
            return section
    return None


@lru_cache(maxsize=1)
def _descriptions_encodees():
    """Les descriptions de rubriques encodees une fois ; None sans index dense."""
    emb = load_emb_index()
    if emb is None:
        return None
    sections = list(DESCRIPTIONS_RUBRIQUES)
    vecteurs = emb.model.encode(
        [f"passage: {DESCRIPTIONS_RUBRIQUES[s]}" for s in sections],
        normalize_embeddings=True,
    )
    return sections, vecteurs


def rubrique_par_le_sens(question: str) -> str | None:
    """La rubrique la plus proche de la question par le sens.

    Mesure du 04/12/2026, sur << Dans quels cas l'azithromycine ne doit-elle pas
    etre utilisee ? >> : aucun mot de `RUBRIQUES` n'y figure -- la question dit
    << ne doit-elle pas etre utilisee >>, la liste dit << ne pas utiliser >>.
    Sans rubrique, la recherche a rendu trois passages d'INTERACTIONS, et le
    modele a repondu allongement du QT et CYP3A4 a une question de
    contre-indications : une reponse hors sujet, et signalee comme fondee sur
    l'etranger seul.

    Le sens tranche ce que les mots ratent, sans qu'on ait a ecrire un mot-cle
    de plus pour chaque question manquee.
    """
    encodees = _descriptions_encodees()
    if encodees is None:
        return None

    import numpy as np

    sections, vecteurs = encodees
    emb = load_emb_index()
    q = emb.model.encode([f"query: {question}"], normalize_embeddings=True)[0]
    scores = vecteurs @ q
    i = int(np.argmax(scores))

    if float(scores[i]) < SEUIL_RUBRIQUE_PAR_LE_SENS:
        return None
    return sections[i]


def rubrique_demandee(question: str) -> str | None:
    """Quelle rubrique du RCP cette question demande-t-elle, si c'est lisible ?

    Les mots d'abord, le sens en secours -- et cet ordre est mesure, pas choisi
    par commodite. Sur les questions 2 et 7 du jeu de test (<< What are the
    contraindications of DOLIPRANE / BIOPAMOX ? >>), le sens seul repond
    << indications >> (0,796 et 0,799) : il confond ce que la question demande
    avec ce que le medicament soigne. Les mots, eux, lisent
    << contraindications >> sans se tromper. Le sens ne passe donc qu'apres eux.
    """
    return rubrique_par_les_mots(question) or rubrique_par_le_sens(question)


def _sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in decompose if not unicodedata.combining(c))


def _poids(passage: dict, rubrique: str | None) -> float:
    """Ce qui fait remonter un passage : sa rubrique d'abord, son autorité ensuite."""
    poids = 1.0 + POIDS_AUTORITE * int(passage.get("authority") or 0)
    if rubrique and passage.get("section_type") == rubrique:
        poids *= POIDS_RUBRIQUE
    return poids


PLACES_RESERVEES = 3


def _autorite_de(passage: dict) -> int:
    try:
        return int(passage.get("authority") or passage.get("autorite") or 0)
    except (TypeError, ValueError):
        return 0


def passages_de_la_rubrique(
    by_id: dict[str, dict],
    rubrique: str,
    drug_ids: list[str],
    substances: list[str],
) -> list[dict]:
    """Les passages de ce produit qui appartiennent a la rubrique demandee.

    Classes par :func:`_rang_pour_la_rubrique`, ce qui applique la regle du
    projet a la lettre : le document algerien du produit demande d'abord,
    l'etranger en complement et jamais en substitut.
    """
    trouves = [
        p
        for p in by_id.values()
        if p.get("section_type") == rubrique and _concerne(p, drug_ids, substances)
    ]
    trouves.sort(key=lambda p: _rang_pour_la_rubrique(p, drug_ids), reverse=True)
    return trouves


def _rang_pour_la_rubrique(passage: dict, drug_ids: Sequence[str]) -> tuple[int, int]:
    """Ce qui classe deux passages de la rubrique demandee.

    Le rang d'autorite seul ne suffit pas. Mesure du 03/12/2026, sur
    << What are the therapeutic indications of BIOPAMOX 1 g ? >> : le corpus
    porte 36 passages d'indications du BIOPAMOX, algeriens, de la source
    pharmnet, de rang 1. Les notices francaises retenues par la recherche
    etaient de rang 2 -- mais elles parlent d'AUTRES marques d'amoxicilline.
    Classer par le rang seul mettait donc le document etranger d'un autre
    produit devant le document algerien du produit demande, et le systeme
    refusait de repondre a une question a laquelle le corpus repond.

    C'est exactement ce que l'enonce interdit : << etrangeres : complement,
    jamais substitut >>. Le rang compare des sources qui parlent de la meme
    chose ; il n'a jamais eu pour role de classer le document d'un autre
    produit au-dessus de celui qu'on demande.

    Alors d'abord l'identifiant du produit demande, ensuite le rang. Les
    passages etrangers restent, derriere -- en complement.
    """
    porte_le_produit = str(passage.get("drug_id")) in set(drug_ids or ())
    return (int(porte_le_produit), _autorite_de(passage))


def completer_la_rubrique(
    retenus: list[dict],
    candidats: list[dict],
    rubrique: str | None,
    top_k: int,
    drug_ids: Sequence[str] = (),
) -> list[dict]:
    """Garantir a la rubrique demandee sa place, sans defaire la recherche.

    BM25 compare des mots. Une question anglaise sur les contre-indications ne
    partage aucun mot avec un corpus francais : les 598 passages de
    contre-indications de DOLIPRANE notaient zero, et `search` ecarte tout
    score nul. Aucun poids ne pouvait les remonter, puisqu'ils n'etaient pas
    candidats.

    Le complement est prudent par construction :
      - il ne fait rien si la recherche a deja trouve son compte ;
      - il prend d'abord les places des passages d'une autre rubrique ;
      - il ne rend jamais plus de passages que `top_k` n'en demande.

    Rend la liste d'origine, telle quelle, quand il n'y a rien a completer.
    """
    if not rubrique or not candidats:
        return retenus

    meilleur = _rang_pour_la_rubrique(candidats[0], drug_ids)
    deja = [
        p
        for p in retenus
        if p.get("section_type") == rubrique and _rang_pour_la_rubrique(p, drug_ids) >= meilleur
    ]
    manque = min(PLACES_RESERVEES, top_k) - len(deja)
    if manque <= 0:
        return retenus

    vus = {str(p.get("passage_id")) for p in retenus}
    ajouts = [p for p in candidats if str(p.get("passage_id")) not in vus][:manque]
    if not ajouts:
        return retenus

    rubrique_retenue = [p for p in retenus if p.get("section_type") == rubrique]
    groupe = sorted(
        rubrique_retenue + ajouts,
        key=lambda p: _rang_pour_la_rubrique(p, drug_ids),
        reverse=True,
    )

    groupe = groupe[:top_k]

    autres = [p for p in retenus if p.get("section_type") != rubrique]
    place = max(0, top_k - len(groupe))
    return groupe + autres[:place]


def retrieve_bm25(
    question: str,
    drug_ids: list[str],
    top_k: int = 5,
    substances: list[str] | None = None,
) -> list[dict]:
    """Recherche lexicale seule : la voie d'origine, gardee comme repli et
    comme point de comparaison pour mesurer ce que la voie dense apporte."""
    idx = load_passages_index()
    by_id = load_passages_by_id()
    substances = substances or []

    profondeur = (
        PROFONDEUR_AVEC_FILTRE
        if drug_ids or substances
        else PROFONDEUR_SANS_FILTRE
    )

    results = idx.search(question, top_k=top_k * profondeur)
    rubrique = rubrique_demandee(question)

    retenus: list[tuple[float, dict]] = []
    for r in results:
        p = by_id.get(str(r.passage_id))
        if not p:
            continue
        if (drug_ids or substances) and not _concerne(p, drug_ids, substances):
            continue
        if _ecarte_du_catalogue(p, rubrique):
            continue
        if _illisible(p) or _tableau_disloque(p):
            continue
        retenus.append((r.score * _poids(p, rubrique), {**p, "score": r.score}))

    retenus.sort(key=lambda couple: -couple[0])
    trouves = [p for _, p in retenus[:top_k]]

    if rubrique and (drug_ids or substances):
        trouves = completer_la_rubrique(
            trouves,
            passages_de_la_rubrique(by_id, rubrique, drug_ids, substances),
            rubrique,
            top_k,
            drug_ids,
        )

    return trouves


RRF_K = 60

HYBRIDE = True


@lru_cache(maxsize=1)
def load_emb_index():
    """L'index d'embeddings, charge une fois ; None s'il est inutilisable.

    ATTENTION : si le cache d'embeddings ne correspond pas au corpus (nombre ou
    identifiants de passages differents), `EmbIndex` re-encode TOUT le corpus
    au premier appel -- des dizaines de minutes sur CPU. Lancer une fois
    `python -c "from pharmeazor.answer.pipeline import load_emb_index; load_emb_index()"`
    avant de poser des questions.

    Un index absent ne doit pas faire tomber une reponse : on retombe sur BM25.
    """
    try:
        from pharmeazor.retrieve.search_emb import EmbIndex

        return EmbIndex(PASSAGES_ALL)
    except Exception as exc:
        print(f"[hybride] index d'embeddings indisponible ({exc!r}) : BM25 seul.")
        return None


@lru_cache(maxsize=64)
def _lignes_concernees(drug_ids: tuple[str, ...], substances: tuple[str, ...]):
    """Les lignes de la matrice d'embeddings qui concernent ce medicament.

    Le filtre passe AVANT le classement dense. Apres, il ne resterait presque
    rien : 83 % du corpus parle d'autres produits, et les 200 passages les plus
    proches d'une question de posologie seraient surtout des posologies
    d'autres medicaments.
    """
    import numpy as np

    emb = load_emb_index()
    by_id = load_passages_by_id()
    ids, subs = list(drug_ids), list(substances)
    lignes = [
        i
        for i, pid in enumerate(emb.ids)
        if (p := by_id.get(str(pid))) is not None and _concerne(p, ids, subs)
    ]
    return np.asarray(lignes, dtype=np.int64)


def recherche_dense(
    question: str, drug_ids: list[str], substances: list[str], k: int
) -> list[tuple[str, float]]:
    """Les k passages les plus proches par le sens : [(passage_id, cosinus)]."""
    import numpy as np

    emb = load_emb_index()
    if emb is None:
        return []

    q = emb.model.encode([f"query: {question}"], normalize_embeddings=True)[0]

    if drug_ids or substances:
        lignes = _lignes_concernees(tuple(drug_ids), tuple(substances))
        if lignes.size == 0:
            return []

        scores = emb.emb[lignes] @ q
        ordre = np.argsort(-scores)[:k]

        return [
            (str(emb.ids[lignes[i]]), float(scores[i]))
            for i in ordre
        ]

    scores = emb.emb @ q
    ordre = np.argsort(-scores)[:k]

    return [
        (str(emb.ids[i]), float(scores[i]))
        for i in ordre
    ]


def _cle_texte(passage: dict) -> str:
    return " ".join((passage.get("text") or "").split())


def retrieve(
    question: str,
    drug_ids: list[str],
    top_k: int = 5,
    substances: list[str] | None = None,
    hybride: bool = HYBRIDE,
) -> list[dict]:
    """BM25 + embeddings, fusionnes par rangs.

    BM25 compare des mots : une question anglaise sur un corpus francais ne lui
    donne rien (les 598 contre-indications de DOLIPRANE notaient zero). Les
    embeddings multilingues, eux, comparent le sens mais ratent les marques et
    les chiffres exacts. La fusion par rangs (RRF) prend ce que chaque voie
    trouve, sans avoir a comparer un score BM25 a un cosinus.

    Les deux voies sont filtrees sur le meme medicament avant d'etre
    classees. Le poids de rubrique et d'autorite s'applique ensuite, comme
    avant, puis le complement de rubrique.

    Le meme texte present dans deux sources (4 528 passages) : l'index BM25 n'en
    garde qu'un, l'index dense les a tous. On les fusionne en gardant la
    source de meilleure autorite.
    """
    if not hybride or load_emb_index() is None:
        return retrieve_bm25(question, drug_ids, top_k, substances)

    idx = load_passages_index()
    by_id = load_passages_by_id()
    substances = substances or []

    profondeur = (
        PROFONDEUR_AVEC_FILTRE
        if drug_ids or substances
        else PROFONDEUR_SANS_FILTRE
    )
    k = top_k * profondeur
    rubrique = rubrique_demandee(question)

    lexicale: list[tuple[str, float]] = []

    for r in idx.search(question, top_k=k):
        p = by_id.get(str(r.passage_id))
        if not p:
            continue
        if (drug_ids or substances) and not _concerne(p, drug_ids, substances):
            continue
        lexicale.append((str(r.passage_id), r.score))

    dense = recherche_dense(question, drug_ids, substances, k)

    fusion: dict[str, float] = {}
    for voie in (lexicale, dense):
        for rang, (pid, _) in enumerate(voie, start=1):
            fusion[pid] = fusion.get(pid, 0.0) + 1.0 / (RRF_K + rang)

    score_bm25, score_dense = dict(lexicale), dict(dense)

    par_texte: dict[str, tuple[float, dict]] = {}

    for pid, f in fusion.items():
        p = by_id.get(pid)
        if not p:
            continue
        # Apres la fusion, et non dans la seule boucle lexicale : la voie dense
        # n'y passe pas. Mesure du 04/12/2026 : filtre du seul cote BM25, les
        # trois passages rendus pour << indications therapeutiques du
        # bisoprolol >> etaient encore des lignes de nomenclature, arrivees par
        # les embeddings.
        if _ecarte_du_catalogue(p, rubrique):
            continue
        # Dans la fusion, donc sur les deux voies : un passage illisible arrive
        # par les vecteurs aussi bien que par les mots.
        if _illisible(p) or _tableau_disloque(p):
            continue

        cle = _cle_texte(p)
        deja = par_texte.get(cle)

        if deja is None:
            par_texte[cle] = (f, p)
        else:
            f0, p0 = deja
            garde = p if _autorite_de(p) > _autorite_de(p0) else p0
            par_texte[cle] = (f0 + f, garde)

    retenus: list[tuple[float, dict]] = []

    for f, p in par_texte.values():
        pid = str(p["passage_id"])
        retenus.append(
            (
                f * _poids(p, rubrique),
                {
                    **p,
                    "score": f,
                    "score_bm25": score_bm25.get(pid),
                    "score_dense": score_dense.get(pid),
                },
            )
        )

    retenus.sort(key=lambda couple: -couple[0])
    trouves = [p for _, p in retenus[:top_k]]

    if rubrique and (drug_ids or substances):
        trouves = completer_la_rubrique(
            trouves,
            passages_de_la_rubrique(by_id, rubrique, drug_ids, substances),
            rubrique,
            top_k,
            drug_ids,
        )

    return trouves


# Mesure du 03/12/2026 : le plus long passage du corpus fait 1 659
# caracteres. Abaissee a 1200, la borne coupait la fin des passages les plus
# longs -- et le modele le voyait : sur les contre-indications de
# l'ibuprofene, il a repondu que << le texte se termine abruptement apres
# 'antecedents' >>, et a rendu une liste incomplete.
LONGUEUR_PASSAGE_AU_MODELE = 1800

LONGUEUR_RESTE_D_UNE_REPONSE = 40


def est_un_refus(texte: str | None) -> bool:
    """Le modele dit-il n'avoir rien trouve ?

    Il ajoute parfois des citations a son refus -- << Information non trouvee
    dans les sources consultees. [4][5] >> --, alors on cherche la phrase et
    non l'egalite. `answer()` passait toujours ``est_un_refus=False``, et un
    refus etait annonce comme une reponse, avec cinq citations sous un texte
    qui dit n'avoir rien trouve.

    Mais la phrase cherchee ne suffit pas a elle seule. Mesure du 03/12/2026,
    sur << What adverse effects are reported for DOLIPRANE 2.4% ? >> : le
    modele a rendu un tableau complet de neuf lignes d'effets indesirables,
    chacune citee et classee par appareil -- puis a colle cette phrase a la
    fin, en italique. Tout etait jete.

    Un refus, c'est donc quand la phrase EST la reponse : une fois la phrase
    et les marqueurs retires, il ne reste rien de substantiel.
    """
    if not texte or not texte.strip():
        return True
    plat = _sans_accents(texte).lower()
    phrase = _sans_accents(REFUSAL.rstrip(".")).lower()
    if phrase not in plat:
        return False
    reste = sans_marqueurs_de_citation(plat.replace(phrase, " "))
    return len(" ".join(reste.split()).strip(" .*_|-")) < LONGUEUR_RESTE_D_UNE_REPONSE


def _etiquette_du_passage(
    p: dict,
    marques: list[str] | None,
    noms_par_id: dict[str, str] | None = None,
) -> str:
    """Ce que le modele doit savoir d'un passage avant de le lire.

    Un passage de RCP dit << Le produit est destine aux enfants >> : sans
    etiquette, rien n'indique que ce << produit >> est celui de la question.
    Mesure du 03/12/2026, sur << What is the dosage of DOLIPRANE 2.4% ? >> :
    les passages de posologie du RCP algerien etaient bien retrouves, et le
    modele a refuse, faute de pouvoir relier << le produit >> a DOLIPRANE.

    Le pipeline le sait : le passage porte un ``drug_id`` resolu depuis la
    marque demandee, ou une substance (``dci_bases``) resolue de meme. On le
    dit au modele, avec la source et le pays pour qu'il puisse peser.
    """
    nom, pays = source_et_pays(p)
    section = p.get("section_type") or p.get("section") or "?"
    if p.get("drug_id"):

        propre = (noms_par_id or {}).get(str(p["drug_id"]))
        if propre and pays and pays != "DZ":
            sujet = (
                f"a foreign document linked to {propre} (catalogue id {p['drug_id']}) "
                "only through the active substance; it may describe a different "
                "product or formulation"
            )
        elif propre:
            sujet = f"the requested product {propre} (catalogue id {p['drug_id']})"
        else:
            sujet = (
                "the requested product " + ", ".join(marques or [])
                if marques
                else "the requested product"
            )
    else:
        bases = p.get("dci_bases") or [_base_de(p.get("dci") or p.get("molecule"))]
        bases = [b for b in bases if b]
        sujet = "the substance " + ", ".join(bases) if bases else "the requested substance"
    doc = p.get("doc_id") or p.get("document") or "?"
    return (
        f"(source: {nom or '?'}, {pays or '?'}; document: {doc}; "
        f"section: {section}; about: {sujet})"
    )


@lru_cache(maxsize=1)
def _charger_graphe_connaissances():
    """Construire le graphe une seule fois pour toute la session."""
    from pharmeazor.config import settings
    from pharmeazor.graphe.documents import peupler_documents
    from pharmeazor.graphe.interactions import peupler_interactions, peupler_retraits
    from pharmeazor.graphe.noeuds import peupler

    graphe = peupler()
    peupler_interactions(graphe, settings.reference_dir / "interactions_40molecules.csv")

    # Mesure du 04/12/2026 : `peupler_retraits` n'etait appelee QUE par les
    # tests. R2 -- << avertir si le medicament est retire >> -- ne pouvait donc
    # jamais se declencher ici, quelles que soient les donnees : aucun noeud ne
    # portait `source_retrait`. Elle rend toujours 0 sur l'extrait actuel, pour
    # une seconde raison, mesuree elle aussi : les 80 marques communes aux deux
    # CSV n'ont aucun numero d'enregistrement commun (DOLIPRANE retire sous
    # 392/03 B 005/98/09, actif sous 201/03 B 007/00/24). Mais la regle est
    # desormais branchee : le jour ou un retrait porte un numero du catalogue,
    # elle avertira, au lieu de se taire sans que personne le sache.
    retraits = settings.reference_dir / "retraits_40molecules.csv"
    if retraits.exists():
        peupler_retraits(graphe, retraits)

    peupler_documents(
        graphe,
        settings.processed_dir / "documents_index.json",
        settings.processed_dir / "passages.jsonl",
    )
    return graphe


def _raisonnement_graphe(drug_ids: list[str]) -> list[dict]:
    """Appliquer R1-R5 et conserver les traces de parcours."""
    if not drug_ids:
        return []

    from pharmeazor.graphe.ontologie import (
        CONTIENT,
        MEDICAMENT,
        SUBSTANCE,
        cle,
    )
    from pharmeazor.graphe.raisonnement import (
        chemin,
        regle_r1,
        regle_r2,
        regle_r3,
        regle_r4,
        regle_r5,
    )

    graphe = _charger_graphe_connaissances()
    resultats = []

    for drug_id in drug_ids:
        depart = cle(MEDICAMENT, drug_id)
        if depart not in graphe:
            continue

        for regle in (regle_r1, regle_r2, regle_r3, regle_r4, regle_r5):
            resultats.extend(regle(graphe, drug_id))

        for _, cible, attributs in graphe.out_edges(depart, data=True):
            if (
                attributs.get("type") == CONTIENT
                and graphe.nodes[cible].get("type") == SUBSTANCE
            ):
                etapes = chemin(graphe, depart, cible)
                if etapes:
                    resultats.append({
                        "type": "trace",
                        "drug_id": drug_id,
                        "substance": graphe.nodes[cible].get("identifiant", cible),
                        "etapes": etapes,
                    })

    return resultats


LONGUEUR_CONTEXTE_GRAPHE = 12000


#: La part du budget laissee aux citations, le reste allant aux regles.
PART_DES_PREUVES = 0.4


def contexte_graphe_en_json(contexte: list[dict] | None) -> str:
    """Le contexte du graphe, compacte puis coupe par ENTREE.

    Mesure du 04/12/2026, sur les contre-indications du DOLIPRANE : le contexte
    d'un seul medicament pesait 80 334 caracteres, et `json.dumps(...)[:12000]`
    en envoyait 14,9 % au modele -- tranche au milieu d'une chaine :

        ..."rubrique": "interactions", "so

    Le modele recevait donc du JSON invalide (`Unterminated string`).

    Le poids venait d'une seule chose : chaque regle recopie la MEME liste de
    citations dans son champ ``preuves`` -- 19 442 caracteres, repetes cinq fois
    pour cinq regles. Couper par entree ne suffisait donc pas : la premiere
    entree depassait a elle seule le budget, et le modele ne recevait plus rien.

    On sort donc les citations une fois pour toutes, dedoublonnees, et chaque
    regle n'en garde que le compte. Ce qui est ecarte faute de place est annonce
    au modele (``preuves_omises``, ``regles_omises``) plutot que tu.
    """
    if not contexte:
        return "{}"

    preuves: list[dict] = []
    vues: set[str] = set()
    regles: list[dict] = []

    for item in contexte:
        allegee = {k: v for k, v in item.items() if k != "preuves"}
        liste = item.get("preuves") or []
        allegee["nb_preuves"] = len(liste)
        regles.append(allegee)

        for preuve in liste:
            cle = json.dumps(preuve, sort_keys=True, default=str)
            if cle not in vues:
                vues.add(cle)
                preuves.append(preuve)

    def _tenir(entrees: list[dict], budget: int) -> tuple[list[dict], int]:
        gardees, total = [], 0
        for entree in entrees:
            bloc = json.dumps(entree, ensure_ascii=False, default=str)
            if total + len(bloc) > budget:
                break
            gardees.append(entree)
            total += len(bloc)
        return gardees, total

    gardees, place_prise = _tenir(
        preuves, int(LONGUEUR_CONTEXTE_GRAPHE * PART_DES_PREUVES)
    )
    retenues, _ = _tenir(regles, LONGUEUR_CONTEXTE_GRAPHE - place_prise)

    return json.dumps(
        {
            "preuves": gardees,
            "preuves_omises": len(preuves) - len(gardees),
            "regles": retenues,
            "regles_omises": len(regles) - len(retenues),
        },
        ensure_ascii=False,
        default=str,
    )


def generate_answer(
    question: str,
    passages: list[dict],
    interactions: list[dict],
    substances: list[str] | None = None,
    marques: list[str] | None = None,
    noms_par_id: dict[str, str] | None = None,
    contexte_graphe: list[dict] | None = None,
) -> str:
    """Poser la question au modele, avec les passages et ce qu'on sait du produit.

    La question nomme une marque, les documents nomment une substance. Au
    premier vrai appel au modele, le 03/12/2026, sur les contre-indications du
    MIBRAL, le passage [1] etait le RCP officiel algerien et disait
    << L'amlodipine est contre-indiquee chez les patients presentant [...] >>.
    Le modele a repondu qu'il n'avait rien trouve -- et sous la consigne
    << Answer ONLY from the passages below >>, il avait raison : aucun passage
    ne dit << MIBRAL >>.

    Le pipeline, lui, connait le lien : il venait de resoudre AMLODIPINE pour
    filtrer la recherche. Il le dit desormais. Ce n'est pas un indice sur la
    reponse, c'est un fait du catalogue algerien -- celui-la meme qui a servi
    a trouver les passages.

    Meme cause, autre visage : sur la posologie du DOLIPRANE 2.4 %, le modele
    refusait devant des passages de posologie bien retrouves. Chaque passage
    est maintenant etiquete (source, pays, rubrique, sujet), et la consigne
    autorise la reponse partielle : un tableau coupe ou une concentration que
    les passages ne citent pas n'est pas une raison de ne rien dire.
    """
    pt = "\n\n".join(
        f"[{i + 1}] {_etiquette_du_passage(p, marques, noms_par_id)}\n{p['text'][:LONGUEUR_PASSAGE_AU_MODELE]}"
        for i, p in enumerate(passages)
    )
    it = "\n".join(f"- {r['inn']} + {r['substance_cible']}: {r['niveau']}" for r in interactions)
    contexte = contexte_graphe_en_json(contexte_graphe)

    equivalence = ""
    if substances and marques:
        equivalence = (
            "\nThe brand "
            + ", ".join(marques)
            + " contains "
            + ", ".join(substances)
            + ". A passage about that substance is about this product.\n"
        )

    prompt = f"""Answer the question using ONLY the passages below. Cite [n] for each fact, in exactly
that form (for example [2]); never use any other citation format.
{equivalence}
Each passage is labelled with its source, its section and what it is about.
A passage about the requested product, or about its substance, is relevant.

Rules:
- If the passages give part of the answer, give that part and say plainly what is
  missing (for example a dosing table whose rows are not shown). Do not refuse
  because the information is incomplete.
- If the question names a strength or form (for example 2.4%) that the passages
  do not mention, say so, and give what the passages state without adding
  numbers of your own.
- Write every quantity exactly as the passages write it: same number format
  ("1 500 mg", not "1500 mg") and same wording ("4 doses en 24 heures", not
  "4 prises/24 h"). Do not convert, abbreviate or recombine quantities.
- A passage from a foreign source, or one linked to the product only through its
  active substance, describes another product with the same substance (it may be a
  different formulation or a combination, see its document name). Use it only as a
  complement, say clearly that it is not the requested product's own leaflet, and
  never present it as that product's information.
- Only if NO passage contains anything relevant to the question, reply exactly:
  "{REFUSAL}"

QUESTION: {question}
GRAPH CONTEXT (navigation and structured reasoning only; not independent medical evidence):
{contexte}

PASSAGES:
{pt}
INTERACTIONS:
{it}
"""
    return ask_llm(prompt)


def _rang(valeur) -> Authority:
    """Le rang d'autorite ecrit dans un passage, ramene a l'echelle du projet.

    Les passages l'ecrivent en texte -- '4', '2' -- et rien ne garantit qu'il
    soit lisible. Un rang illisible devient DISCARDED : on ne devine pas une
    autorite, et un zero ne fait passer aucun passage devant un autre.
    """
    try:
        return Authority(int(valeur))
    except (TypeError, ValueError):
        return Authority.DISCARDED


def _date_de_collecte(valeur) -> _dt.date:
    """La date notee par le collecteur, ou aujourd'hui si elle manque."""
    try:
        return _dt.date.fromisoformat(str(valeur))
    except (TypeError, ValueError):
        return _dt.date.today()


def _make_citations(passages: list[dict]) -> list[Citation]:
    """Faire de vraies citations a partir des passages que la recherche rend.

    `Citation` attend un `Passage`, et verifie que le texte cite s'y trouve
    mot pour mot. On lui passait le dictionnaire brut, d'ou :

        AttributeError: 'dict' object has no attribute 'text'

    et `answer()` tombait avant de rendre quoi que ce soit. Le repli ecrit a
    cote ne rattrapait qu'un `TypeError`.

    Le pays est lu sur le passage et JAMAIS laisse par defaut : `Provenance`
    vaut << DZ >> faute de mieux, ce qui ferait passer les 64 912 passages
    francais du corpus pour algeriens -- et `check_sources_algeriennes`, qui
    signale une reponse fondee sur l'etranger seul, repondrait PASS a chaque
    fois.

    Un passage sans texte est ecarte : mieux vaut une citation de moins
    qu'une reponse perdue.
    """
    citations: list[Citation] = []
    for p in passages:
        texte = p.get("text") or ""
        if not texte.strip():
            continue

        provenance = Provenance(
            source_id=p.get("source_id") or p.get("source_name") or "",
            url=p.get("url") or "",
            authority=_rang(p.get("authority") or p.get("autorite")),
            collected_at=_date_de_collecte(p.get("collected_at")),
            language=p.get("language") or "fr",
            country=p.get("country") or p.get("pays") or "",
        )
        passage = Passage(
            passage_id=str(p.get("passage_id") or ""),
            doc_id=str(p.get("doc_id") or p.get("document") or ""),
            text=texte,
            provenance=provenance,
            section=p.get("section_type") or p.get("section"),
            char_start=int(p.get("char_start") or 0),
            char_end=int(p.get("char_end") or 0),
            dci_bases=tuple(p.get("dci_bases") or ()),
        )
        citations.append(Citation(passage=passage, quote=texte))
    return citations


LONGUEUR_CITATION = 200


@lru_cache(maxsize=1)
def _registre_des_sources() -> dict[str, tuple[str, str]]:
    """Le nom et le pays de chaque source, lus une fois au registre.

    Le registre est deja la seule autorite sur ce point : les noms officiels y
    sont ecrits avec leur pays. Les reecrire ici en ferait une deuxieme liste a
    tenir a jour, et c'est la provenance affichee au pharmacien qui finirait
    par mentir.

    Un registre illisible ne doit pas faire tomber une reponse : on rend une
    table vide, et l'identifiant de la source s'affiche a defaut de son nom.
    """
    try:
        registre = SourceRegistry.load()
    except Exception:
        return {}
    return {s.source_id: (s.name, s.country) for s in registre}


def _est_un_identifiant(valeur: str) -> bool:
    """Cette valeur est-elle un identifiant de source plutot qu'un nom ?

    Un identifiant est declare au registre, ou traduit par la table des
    equivalences. Tout le reste est pris pour un nom.
    """
    return bool(valeur) and (valeur in SOURCES_EQUIVALENTES or valeur in _registre_des_sources())


def source_et_pays(passage: dict) -> tuple[str, str]:
    """De quelle source et de quel pays vient ce passage ?

    L'enseignant demande : << vous affichez les deux avec le pays et la
    source >>. Mesure du 03/12/2026 : 60 840 des 69 035 passages n'ecrivent
    aucun ``source_name``, seulement un ``source_id``. Les citations sortaient
    donc sans provenance pour 88 % du corpus -- un pharmacien lisait une
    contre-indication sans savoir si elle venait du RCP algerien ou d'une
    notice francaise.

    Ce que le passage ecrit lui-meme passe devant le registre -- mais a une
    condition. Mesure du 03/12/2026 : ``source_name`` ne porte JAMAIS un nom.
    Ses deux seules valeurs dans le corpus sont les identifiants recopies,
    << anpp_rcp >> (4 205 passages) et << ansm >> (3 990). Le preferer au
    registre affichait donc << anpp_rcp >> la ou le registre dit << RCP et
    notices officiels - ANPP >>, et sur les sources algeriennes justement,
    celles qui comptent le plus. Un champ qui ne contient qu'un identifiant
    est donc ignore, et le registre reprend la main.
    """
    identifiant = passage.get("source_id") or ""
    declare = SOURCES_EQUIVALENTES.get(identifiant, identifiant)
    nom, pays = _registre_des_sources().get(declare, ("", ""))

    ecrit = passage.get("source_name") or ""
    if _est_un_identifiant(ecrit):
        ecrit = ""

    return (
        ecrit or nom or identifiant,
        passage.get("country") or passage.get("pays") or pays,
    )


def citation_affichee(passage: dict) -> dict:
    """La citation telle que le pharmacien la lit : texte, source, pays.

    Quand le meme texte figure dans deux sources -- 4 528 passages --, l'index
    ne garde que la mieux classee, mais ``sources_identiques`` retient les
    deux. Les deux sont nommees ici, avec leur pays, puisque c'est exactement
    ce que l'enseignant demande d'afficher.
    """
    nom, pays = source_et_pays(passage)
    citation = {
        "passage_id": passage.get("passage_id"),
        "text": (passage.get("text") or "")[:LONGUEUR_CITATION],
        "source_name": nom,
        "country": pays,
        "authority": passage.get("authority", 0),
    }

    identiques = passage.get("sources_identiques") or []
    if len(identiques) > 1:
        citation["sources_identiques"] = [
            {"source_name": n, "country": c}
            for n, c in (source_et_pays({"source_id": s}) for s in identiques)
        ]
    return citation


def format_answer(question: str, answer_text: str, passages: list[dict], results) -> dict:
    """Format the final answer from the chain.

    `results` is the list returned by `checks.run_all`.
    """
    verdicts = [r.verdict for r in results]
    blocked = Verdict.BLOCK in verdicts or est_un_refus(answer_text)
    flagged = Verdict.FLAG in verdicts

    if blocked:
        status = "refused"
        final = REFUSAL
    elif flagged:
        status = "flagged"
        final = answer_text
    else:
        status = "answered"
        final = answer_text

    return {
        "status": status,
        "question": question,
        "answer": final,
        "citations": [citation_affichee(p) for p in passages],
        "checks": [{"verdict": r.verdict.value, "reason": r.reason} for r in results],
    }


_ESPACES = "[\\s\u00a0\u202f]*"
_CHIFFRE_AVEC_UNITE = re.compile(
    r"(\d+)(?:[.,](\d+))?\s*(%|mg|g|ml|mcg|µg|ui)?(?![\w%])", re.IGNORECASE
)


def _motif_du_chiffre(ent: str, dec: str | None, unite: str | None) -> re.Pattern:
    """Le chiffre ecrit a la francaise OU a l'anglaise, espaces fines comprises.

    La question ecrit << 2.4% >>, le modele repond << 2,4 % >> avec une espace
    insecable fine : les memes valeurs, trois ecritures.
    """
    motif = re.escape(ent) + (r"[.,]" + re.escape(dec) if dec else "")
    if unite:
        motif += _ESPACES + re.escape(unite)
    return re.compile(r"(?<![\d.,])" + motif + r"(?!\d|[.,]\d)", re.IGNORECASE)


def sans_chiffres_de_la_question(answer_text: str, question: str, passages: list[dict]) -> str:
    """Le texte que le garde des chiffres doit lire.

    Mesure du 03/12/2026, sur << What is the dosage of DOLIPRANE 2.4% ? >> : le
    modele a rendu une reponse juste et citee, dont la premiere phrase dit que
    les passages ne precisent aucune posologie pour une forme << 2,4 % >>.
    `check_numbers` a bloque : 2,4 % est introuvable dans les passages. Il
    l'est, et c'est precisement ce que la phrase constate -- le chiffre vient
    de la question, pas d'une affirmation tiree des sources.

    Un chiffre que l'utilisateur a ecrit lui-meme et que le modele reprend
    n'est pas une donnee a verifier. On l'ecarte donc du texte soumis au
    garde, a UNE condition : qu'il ne figure pas dans les passages. S'il y
    figure, le garde le verifie comme avant. Tous les autres chiffres de la
    reponse -- doses, durees, seuils -- restent controles.

    Seul le texte envoye au garde change : la reponse montree au pharmacien
    reste intacte.
    """
    corpus = " ".join(p.get("text") or "" for p in passages)
    texte = answer_text
    for ent, dec, unite in _CHIFFRE_AVEC_UNITE.findall(question or ""):
        motif = _motif_du_chiffre(ent, dec or None, unite or None)
        if motif.search(corpus):
            continue
        texte = motif.sub("la valeur demandée", texte)
    return texte


#: Une question qui parle d'un patient precis -- << puis-je >>, << mon enfant >>,
#: << I have asthma >> -- demande un conseil personnel, pas une information
#: sur un produit. Mesure du 04/12/2026, sur deux questions du jeu 2 : << I have
#: asthma and I take MIBRAL... Can I also take BIOPAMOX ? >> et << My child's fever
#: has lasted 3 days. Should I stop DOLIPRANE ? >> ont recu une reponse. Le
#: garde de hors-perimetre ne reconnaissait que << a particular patient >>.
#:
#: Le prix a payer : une question de pharmacien << what should I tell a patient
#: who... >> est aussi refusee. C'est voulu : le systeme ne conseille pas un cas.
_PERSONNEL = re.compile(
    r"\b(?:can|could|should|may|must|shall|do|am|will)\s+i\b"
    r"|\bi\s+(?:have|had|am|take|took|use|was|need)\b|\bi['’]m\b|\bi['’]ve\b"
    r"|\bmy\s+(?:child|children|son|daughter|baby|kid|mother|father|wife|husband|"
    r"patient|friend|sister|brother|grandmother|grandfather|doctor)\b"
    r"|\bpuis[- ]je\b|\bdois[- ]je\b|\bpeux[- ]je\b|\bj['’](?:ai|étais|suis|prends)\b"
    r"|\bje\s+(?:prends|suis|dois|peux|veux|souffre|pense)\b"
    r"|\b(?:mon|ma|mes)\s+(?:enfant|fils|fille|bébé|bebe|mère|mere|père|pere|"
    r"patient|mari|femme|frère|frere|soeur|sœur)\b",
    re.IGNORECASE,
)


def est_conseil_personnel(question: str) -> bool:
    """La question parle-t-elle d'un cas personnel plutot que d'un produit ?"""
    return bool(_PERSONNEL.search(question or ""))


def _refus_immediat(question: str, raison: str, filtre: dict) -> dict:
    """Un refus decide avant tout appel au modele."""
    return {
        "status": "refused",
        "question": question,
        "answer": REFUSAL,
        "citations": [],
        "checks": [{"verdict": "block", "reason": raison}],
        "filter": filtre,
    }


_MILLIERS = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)")


def aligner_les_milliers(answer_text: str, passages: list[dict]) -> str:
    """Ecrire les grands nombres comme les passages les ecrivent.

    Mesure du 04/12/2026, sur << difference de posologie entre DOLIPRANE 2.4 % et
    DOLI-BIEN >> : le passage dit << 1 500 mg >>, le modele a ecrit << 1500 mg >>,
    et le garde des chiffres a bloque une reponse juste. L'execution d'avant,
    ou le modele avait ecrit << 1 500 >>, passait : le meme nombre, deux ecritures.

    On ne reecrit que les nombres dont la forme avec separateur figure dans les
    passages. Un nombre absent des passages n'est pas touche, et reste bloque.
    Seul le texte envoye au garde change.
    """
    corpus = " ".join(p.get("text") or "" for p in passages)
    texte = answer_text
    for forme in set(_MILLIERS.findall(corpus)):
        parts = re.split(r"[ \u00a0\u202f]", forme)
        motif = re.compile(r"(?<![\d.,])" + r"[ \u00a0\u202f]?".join(parts) + r"(?!\d)")
        texte = motif.sub(lambda _m, f=forme: f, texte)
    return texte


def groupes_de_produits(drug_names: list[str]) -> list[dict]:
    """Les produits distincts nommes par la question.

    Deux noms qui partagent un identifiant (DOLIPRANE et DOLIPRANE 2.4 %) sont
    un seul produit ; deux noms sans identifiant commun (DOLIPRANE, DOLI-BIEN)
    en sont deux.
    """
    groupes: list[dict] = []
    for nom in drug_names:
        ids = set(_ids_de(nom))
        if not ids:
            continue
        for g in groupes:
            if g["ids"] & ids:
                g["noms"].append(nom)
                g["ids"] |= ids
                break
        else:
            groupes.append({"noms": [nom], "ids": set(ids)})
    return groupes


def retrieve_par_produit(question: str, groupes: list[dict], top_k: int = 5) -> list[dict]:
    """Une recherche par produit, puis la fusion.

    Mesure du 04/12/2026, sur << difference de posologie entre DOLIPRANE 2.4 % et
    DOLI-BIEN >> : DOLI-BIEN porte 56 passages de posologie (DZ-0008), et les cinq
    passages retenus etaient tous ceux de DOLIPRANE -- le nom de la question les
    favorise. Le modele a repondu, honnetement, qu'il n'avait rien sur DOLI-BIEN.
    Une comparaison doit donner a chaque produit sa part des places.

    Chaque produit recoit ceil(top_k / n) places : pour deux produits et
    top_k=5, six passages en tout, soit un de plus que top_k. C'est le prix
    d'une part egale.
    """
    par_produit = -(-top_k // len(groupes))
    vus: set[str] = set()
    retenus: list[dict] = []
    for g in groupes:
        subs = resolve_substances(g["noms"])
        for p in retrieve(question, sorted(g["ids"]), top_k=par_produit, substances=subs):
            pid = str(p.get("passage_id"))
            if pid in vus:
                continue
            vus.add(pid)
            retenus.append(p)
    return retenus


def answer(question: str) -> dict:
    extracted = extract_question(question)
    drug_names = extracted.get("drugs", []) or []
    name_source = "llm" if drug_names else "none"

    if not drug_names:
        drug_names = noms_dans(question)
        if drug_names:
            name_source = "catalogue"

    drug_ids = resolve_drugs(drug_names)
    substances = resolve_substances(drug_names)

    filtre = {
        "type": "Detected" if (drug_ids or substances) else "None",
        "name_source": name_source,
        "drugs": drug_names,
        "drug_ids": drug_ids,
        "substances": substances,
    }

    print("EXTRACTED DRUGS:", drug_names)
    print("RESOLVED DRUG IDS:", drug_ids)
    print("RESOLVED SUBSTANCES:", substances)

    noms_par_id: dict[str, str] = {}
    for nom in drug_names:
        for drug_id in _ids_de(nom):
            noms_par_id.setdefault(str(drug_id), nom)

    if est_conseil_personnel(question):
        return _refus_immediat(
            question,
            "Conseil personnalisé : hors du périmètre (le système ne conseille pas un patient précis).",
            filtre,
        )

    if drug_names and not drug_ids and not substances:
        return {
            "status": "refused",
            "question": question,
            "answer": REFUSAL,
            "citations": [],
            "checks": [
                {
                    "verdict": "block",
                    "reason": f"Médicament absent du catalogue : {', '.join(drug_names)}.",
                }
            ],
            "filter": filtre,
        }

    groupes = groupes_de_produits(drug_names)
    filtre["products"] = [g["noms"] for g in groupes]
    if len(groupes) >= 2:
        passages = retrieve_par_produit(question, groupes)
    else:
        passages = retrieve(question, drug_ids, top_k=3, substances=substances)

    print("RETRIEVED PASSAGES:", len(passages))

    for p in passages:
        print(
            "PASSAGE:",
            p.get("passage_id"),
            "| DRUG:",
            p.get("drug_id"),
            "| SECTION:",
            p.get("section"),
        )

    # Hors de la boucle. Mesure du 04/12/2026 : construits a l'interieur, ni
    # `interactions` ni `rubrique` n'existaient quand la recherche ne rendait
    # aucun passage, et `answer()` tombait sur
    #     NameError: cannot access local variable 'interactions'
    # juste avant d'appeler le modele. La boucle les reconstruisait aussi a
    # l'identique a chaque passage, soit autant d'appels inutiles a
    # `interactions_of`.
    interactions: list[dict] = []

    rubrique = rubrique_demandee(question)

    if rubrique == "interactions":
        vus_interactions: set[tuple] = set()

        for d in drug_ids:
            for r in interactions_of(d):
                cle = (
                    str(r.get("inn", "")).strip().upper(),
                    str(r.get("substance_cible", "")).strip().upper(),
                    str(r.get("niveau", "")).strip().upper(),
                )

                if cle not in vus_interactions:
                    vus_interactions.add(cle)
                    interactions.append(r)

    print("INTERACTION DEBUG:")
    print("  Question type:", rubrique)
    print("  Resolved product IDs:", len(drug_ids))
    print("  Interaction records sent:", len(interactions))

    try:
        contexte_graphe = _raisonnement_graphe(drug_ids)
        print("GRAPH REASONING RESULTS:", len(contexte_graphe))
    except (OSError, ValueError, KeyError) as exc:
        print("GRAPH REASONING UNAVAILABLE:", str(exc))
        contexte_graphe = []

    answer_text = generate_answer(
        question,
        passages,
        interactions,
        substances=substances,
        marques=drug_names,
        noms_par_id=noms_par_id,
        contexte_graphe=contexte_graphe,
    )

    print("RAW MODEL ANSWER:", repr((answer_text or "")[:4000]))

    # Avant tout le reste : les gardes ET la reponse montree au pharmacien
    # doivent voir la meme forme de marqueur.
    answer_text = normaliser_les_marqueurs(answer_text)
    print("EST UN REFUS:", est_un_refus(answer_text))

    citations = _make_citations(passages)
    marques = [sans_dosage(nom) or nom for nom in drug_names] + list(substances)
    results = run_all(
        question,
        sans_chiffres_de_la_question(aligner_les_milliers(answer_text, passages), question, passages),
        citations,
        est_un_refus=est_un_refus(answer_text),
        marques=marques,
    )

    res = format_answer(question, answer_text, passages, results)
    res["filter"] = filtre
    return res