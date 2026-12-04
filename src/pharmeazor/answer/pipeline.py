from __future__ import annotations

import datetime as _dt
import json
import re
import unicodedata
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from pharmeazor.answer.checks import Verdict, run_all, sans_marqueurs_de_citation
from pharmeazor.answer.llm_client import ask_llm
from pharmeazor.collect.registry import SOURCES_EQUIVALENTES, SourceRegistry
from pharmeazor.normalize.substance import parse_inn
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


def extract_question(question: str) -> dict:
    prompt = f"""Extract from this pharmacist question:
Question: {question}
Return JSON only: {{"drugs": [...], "question_type": "..."}}
If no drug, use empty list. If personal recommendation, use "other"."""
    return json.loads(ask_llm(prompt))


def resolve_drugs(drug_names: list[str]) -> list[str]:
    """Tous les identifiants que portent ces noms, pas seulement le premier.

    DOLIPRANE désigne sept produits ; n'en garder qu'un fait disparaître du
    filtre les passages des six autres.
    """
    ids: list[str] = []
    for nom in drug_names:
        for drug_id in resolve_drug_ids(nom):
            if drug_id not in ids:
                ids.append(drug_id)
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
    bases = [_base_de(resolve_dci(n)) for n in drug_names]
    return [b for b in bases if b]


def _concerne(p: dict, drug_ids: list[str], substances: list[str]) -> bool:
    """Ce passage parle-t-il bien du médicament demandé ?

    Seuls les passages tirés des RCP portent un ``drug_id`` : ceux de la base
    française et du registre, qui font 88 % du corpus, n'en ont pas et ne
    peuvent en avoir, puisqu'ils décrivent une substance et non une ligne
    précise du catalogue. Filtrer sur le seul identifiant les écarte tous.
    """
    if p.get("drug_id"):
        return p["drug_id"] in drug_ids
    if not substances:
        return False
    bases = p.get("dci_bases") or [_base_de(p.get("dci") or p.get("molecule"))]
    return any(base in substances for base in bases if base)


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
    ),
    "effets_indesirables": (
        "effet indésirable",
        "effets indésirables",
        "side effect",
        "adverse",
        "undesirable",
        "secondaire",
    ),
    "interactions": ("interaction", "autres médicaments", "other medicines", "association"),
    "posologie": ("posologie", "dose", "dosage", "administration", "how much"),
    "indications": ("indication", "indiqué", "indicated", "traite", "treats"),
}
POIDS_RUBRIQUE = 5.0

POIDS_AUTORITE = 0.15


def rubrique_demandee(question: str) -> str | None:
    """Quelle rubrique du RCP cette question demande-t-elle, si c'est lisible ?"""
    q = _sans_accents(question).lower()
    for section, mots in RUBRIQUES.items():
        if any(_sans_accents(mot).lower() in q for mot in mots):
            return section
    return None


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
    profondeur = PROFONDEUR_AVEC_FILTRE if drug_ids else PROFONDEUR_SANS_FILTRE
    results = idx.search(question, top_k=top_k * profondeur)
    substances = substances or []
    rubrique = rubrique_demandee(question)

    retenus: list[tuple[float, dict]] = []
    for r in results:
        p = by_id.get(str(r.passage_id))
        if not p:
            continue
        if drug_ids and not _concerne(p, drug_ids, substances):
            continue
        retenus.append((r.score * _poids(p, rubrique), {**p, "score": r.score}))

    retenus.sort(key=lambda couple: -couple[0])
    trouves = [p for _, p in retenus[:top_k]]

    if rubrique and drug_ids:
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

    if drug_ids:
        lignes = _lignes_concernees(tuple(drug_ids), tuple(substances))
        if lignes.size == 0:
            return []
        scores = emb.emb[lignes] @ q
        ordre = np.argsort(-scores)[:k]
        return [(str(emb.ids[lignes[i]]), float(scores[i])) for i in ordre]

    scores = emb.emb @ q
    ordre = np.argsort(-scores)[:k]
    return [(str(emb.ids[i]), float(scores[i])) for i in ordre]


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
    profondeur = PROFONDEUR_AVEC_FILTRE if drug_ids else PROFONDEUR_SANS_FILTRE
    k = top_k * profondeur
    substances = substances or []
    rubrique = rubrique_demandee(question)

    lexicale: list[tuple[str, float]] = []
    for r in idx.search(question, top_k=k):
        p = by_id.get(str(r.passage_id))
        if not p:
            continue
        if drug_ids and not _concerne(p, drug_ids, substances):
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

    if rubrique and drug_ids:
        trouves = completer_la_rubrique(
            trouves,
            passages_de_la_rubrique(by_id, rubrique, drug_ids, substances),
            rubrique,
            top_k,
            drug_ids,
        )
    return trouves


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


def _etiquette_du_passage(p: dict, marques: list[str] | None) -> str:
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
        sujet = (
            "the requested product " + ", ".join(marques or [])
            if marques
            else "the requested product"
        )
    else:
        bases = p.get("dci_bases") or [_base_de(p.get("dci") or p.get("molecule"))]
        bases = [b for b in bases if b]
        sujet = "the substance " + ", ".join(bases) if bases else "the requested substance"
    return f"(source: {nom or '?'}, {pays or '?'}; section: {section}; about: {sujet})"


@lru_cache(maxsize=1)
def _charger_graphe_connaissances():
    """Construire le graphe une seule fois pour toute la session."""
    from pharmeazor.config import settings
    from pharmeazor.graphe.documents import peupler_documents
    from pharmeazor.graphe.interactions import peupler_interactions
    from pharmeazor.graphe.noeuds import peupler

    graphe = peupler()
    peupler_interactions(graphe, settings.reference_dir / "interactions_40molecules.csv")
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


def generate_answer(
    question: str,
    passages: list[dict],
    interactions: list[dict],
    substances: list[str] | None = None,
    marques: list[str] | None = None,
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
        f"[{i + 1}] {_etiquette_du_passage(p, marques)}\n{p['text'][:LONGUEUR_PASSAGE_AU_MODELE]}"
        for i, p in enumerate(passages)
    )
    it = "\n".join(f"- {r['inn']} + {r['substance_cible']}: {r['niveau']}" for r in interactions)
    contexte = json.dumps(
        contexte_graphe or [],
        ensure_ascii=False,
        default=str,
    )[:12000]

    equivalence = ""
    if substances and marques:
        equivalence = (
            "\nThe brand "
            + ", ".join(marques)
            + " contains "
            + ", ".join(substances)
            + ". A passage about that substance is about this product.\n"
        )

    prompt = f"""Answer the question using ONLY the passages below. Cite [n] for each fact.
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


def answer(question: str) -> dict:
    extracted = extract_question(question)
    drug_names = extracted.get("drugs", []) or []

    if not drug_names:
        drug_names = noms_dans(question)

    drug_ids = resolve_drugs(drug_names)
    substances = resolve_substances(drug_names)

    print("EXTRACTED DRUGS:", drug_names)
    print("RESOLVED DRUG IDS:", drug_ids)
    print("RESOLVED SUBSTANCES:", substances)

    try:
        contexte_graphe = _raisonnement_graphe(drug_ids)
        print("GRAPH REASONING RESULTS:", len(contexte_graphe))
    except (OSError, ValueError, KeyError) as exc:
        print("GRAPH REASONING UNAVAILABLE:", str(exc))
        contexte_graphe = []

    passages = retrieve(question, drug_ids, substances=substances)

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

    interactions: list[dict] = []
    for d in drug_ids:
        interactions.extend(interactions_of(d))
    answer_text = generate_answer(
        question,
        passages,
        interactions,
        substances=substances,
        marques=drug_names,
        contexte_graphe=contexte_graphe,
    )

    print("RAW MODEL ANSWER:", repr((answer_text or "")[:600]))
    print("EST UN REFUS:", est_un_refus(answer_text))

    citations = _make_citations(passages)
    marques = [sans_dosage(nom) or nom for nom in drug_names] + list(substances)
    results = run_all(
        question,
        sans_chiffres_de_la_question(answer_text, question, passages),
        citations,
        est_un_refus=est_un_refus(answer_text),
        marques=marques,
    )

    return format_answer(question, answer_text, passages, results)
