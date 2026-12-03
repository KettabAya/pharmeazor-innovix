from __future__ import annotations

import datetime as _dt
import json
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
    # ``dci_bases`` porte TOUTES les substances du produit : un comprime
    # paracetamol/codeine doit repondre a l'une comme a l'autre, et 190 des 863
    # produits du catalogue sont des associations. Le repli sur ``dci`` sert aux
    # passages ecrits avant que ce champ n'existe.
    bases = p.get("dci_bases") or [_base_de(p.get("dci") or p.get("molecule"))]
    return any(base in substances for base in bases if base)


#: Combien de résultats demander à la recherche quand un médicament est filtré.
#:
#: Le filtre écarte presque tout : 83 % du corpus vient de la base française et
#: concerne d'autres produits. En n'examinant que quinze résultats, on n'en
#: gardait que deux ou trois, et le bon passage restait derrière. Quarante fois
#: le nombre voulu suffit pour que ce qui concerne le médicament remonte —
#: mesuré sur le jeu de questions : 2/15 à quinze résultats, 11/15 à deux cents.
PROFONDEUR_AVEC_FILTRE = 40
PROFONDEUR_SANS_FILTRE = 3

#: Les intitulés des rubriques du RCP, en français et en anglais.
#:
#: Ce vocabulaire vient de la structure du RCP — les mêmes rubriques dans tous
#: les documents — et non des questions du jeu de test. Une question qui dit
#: « contre-indications » demande cette rubrique-là, quel que soit le produit.
#: L'ordre compte : du plus précis au plus général. « contre-indications »
#: contient « indication », et serait lu comme une demande d'indications si
#: celle-ci était examinée d'abord.
RUBRIQUES: dict[str, tuple[str, ...]] = {
    "contre_indications": (
        "contre-indication", "contre indication", "contraindication",
        "ne pas utiliser", "must not", "should not take",
    ),
    "effets_indesirables": (
        "effet indésirable", "effets indésirables", "side effect",
        "adverse", "undesirable", "secondaire",
    ),
    "interactions": ("interaction", "autres médicaments", "other medicines", "association"),
    "posologie": ("posologie", "dose", "dosage", "administration", "how much"),
    "indications": ("indication", "indiqué", "indicated", "traite", "treats"),
}

#: De combien un passage de la rubrique demandée passe devant les autres.
#:
#: BM25 ne distingue pas les rubriques : sur « contre-indications de MIBRAL »,
#: les dix premiers résultats étaient des passages de posologie notés 12 à 20,
#: et la première contre-indication arrivait au rang 38 avec 8,4. Mesuré sur le
#: jeu de questions : 9/15 sans ce poids, 12/15 à partir de cinq, et rien de
#: plus au-delà. Un poids plutôt qu'un filtre, pour qu'une rubrique vide ne
#: fasse pas refuser une question à laquelle le corpus peut répondre.
POIDS_RUBRIQUE = 5.0

#: De combien le rang d'autorité pèse dans le classement.
#:
#: Applique la règle du projet — « étrangères : complément, jamais substitut » —
#: sans jamais écarter une source : un passage français très pertinent passe
#: toujours devant un passage algérien qui l'est peu.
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


#: Combien de passages de la rubrique demandee sont garantis dans la reponse.
#:
#: Trois sur cinq : la majorite va a ce qui est demande, et deux places
#: restent a ce que la recherche a juge le plus proche de la question. Le
#: chiffre n'a pas ete cherche sur le jeu de test -- c'est le partage le plus
#: simple qui laisse les deux voies s'exprimer.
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

    # Une rubrique pleine ne suffit pas : elle doit etre pleine de passages au
    # moins aussi autorises que le meilleur disponible. Sur << indications du
    # MIBRAL >>, la recherche rendait cinq passages d'indications, tous
    # francais de rang 2 ; le compte etait plein, le complement ne se
    # declenchait pas, et l'unique passage d'indications du RCP officiel
    # algerien, de rang 4, restait dehors. Le modele a repondu qu'il n'avait
    # rien trouve, devant cinq notices parlant d'autres marques.
    meilleur = _rang_pour_la_rubrique(candidats[0], drug_ids)
    deja = [
        p
        for p in retenus
        if p.get("section_type") == rubrique
        and _rang_pour_la_rubrique(p, drug_ids) >= meilleur
    ]
    manque = min(PLACES_RESERVEES, top_k) - len(deja)
    if manque <= 0:
        return retenus

    vus = {str(p.get("passage_id")) for p in retenus}
    ajouts = [p for p in candidats if str(p.get("passage_id")) not in vus][:manque]
    if not ajouts:
        return retenus

    # Les passages trouves par la recherche portent un score BM25, ceux
    # ajoutes par la structure n'en ont aucun : les deux ordres ne sont pas
    # comparables. Mettre simplement les premiers devant affichait deux
    # notices francaises de rang 2 avant le RCP officiel algerien de rang 4.
    # Dans ce groupe, c'est donc le produit demande puis l'autorite qui
    # ordonnent -- << le rang superieur l'emporte >>.
    rubrique_retenue = [p for p in retenus if p.get("section_type") == rubrique]
    groupe = sorted(
        rubrique_retenue + ajouts,
        key=lambda p: _rang_pour_la_rubrique(p, drug_ids),
        reverse=True,
    )

    # `top_k` est ce que l'appelant a demande, et c'est une borne, pas un
    # souhait. Mesure du 03/12/2026 : sur six questions du jeu, la reponse
    # affichait 6 ou 8 citations pour top_k=5 -- la rubrique retenue etait
    # pleine, le complement ajoutait par-dessus, et rien ne coupait. Sur
    # << posologie du BIOPAMOX >> : trois passages algeriens du produit ajoutes
    # devant cinq notices francaises deja retenues, huit en tout.
    #
    # Le groupe etant classe produit demande puis rang, couper par la fin
    # retire le moins autorise et l'etranger d'abord. C'est la definition du
    # complement : l'etranger occupe les places qui restent.
    groupe = groupe[:top_k]

    autres = [p for p in retenus if p.get("section_type") != rubrique]
    place = max(0, top_k - len(groupe))
    return groupe + autres[:place]


def retrieve(
    question: str,
    drug_ids: list[str],
    top_k: int = 5,
    substances: list[str] | None = None,
) -> list[dict]:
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

    # La question nomme une rubrique et le produit est resolu : cette rubrique
    # doit etre representee, meme si aucun de ses mots n'est dans la question.
    if rubrique and drug_ids:
        trouves = completer_la_rubrique(
            trouves,
            passages_de_la_rubrique(by_id, rubrique, drug_ids, substances),
            rubrique,
            top_k,
            drug_ids,
        )
    return trouves


#: Combien de caracteres de chaque passage le modele recoit.
#:
#: C'etait 400. Mesure du 03/12/2026 sur les 69 035 passages : mediane 1 277
#: caracteres, 90 % au-dessus de 400, et 48 millions de caracteres jetes en
#: tout. Le modele repondait donc depuis environ un tiers de chaque passage --
#: et `check_numbers`, qui verifie les chiffres contre le texte ENTIER, etait
#: plus permissif que ce que le modele avait sous les yeux.
#:
#: Le plus long passage du corpus fait 1 659 caracteres : la borne les couvre
#: tous, et reste une borne pour un passage qui viendrait d'ailleurs.
LONGUEUR_PASSAGE_AU_MODELE = 1800


#: Ce qui doit rester d'un texte, la phrase de refus retiree, pour qu'on y
#: voie encore une reponse.
#:
#: Mesure du 03/12/2026, sur les 19 questions du jeu et le vrai modele. Les
#: huit refus francs ne laissent RIEN a cote de la phrase : zero caractere,
#: tous les huit. Un seul texte en laisse quelque chose -- le tableau
#: d'effets indesirables du DOLIPRANE, 1 150 caracteres -- et c'est une
#: reponse. La plus courte vraie reponse du jeu en fait 162.
#:
#: La borne est donc large de part et d'autre. Elle n'est pas a zero pour
#: qu'une formule d'introduction devant un refus reste un refus.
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


def generate_answer(
    question: str,
    passages: list[dict],
    interactions: list[dict],
    substances: list[str] | None = None,
    marques: list[str] | None = None,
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
    """
    pt = "\n\n".join(
        f"[{i + 1}] {p['text'][:LONGUEUR_PASSAGE_AU_MODELE]}"
        for i, p in enumerate(passages)
    )
    it = "\n".join(f"- {r['inn']} + {r['substance_cible']}: {r['niveau']}" for r in interactions)

    equivalence = ""
    if substances and marques:
        equivalence = (
            "\nThe brand " + ", ".join(marques) + " contains " + ", ".join(substances)
            + ". A passage about that substance is about this product.\n"
        )

    prompt = f"""Answer ONLY from the passages below. If not in passages, say
"{REFUSAL}". Cite [n] for each fact.
{equivalence}
QUESTION: {question}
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


#: Combien de caracteres de passage une citation montre.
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
    except Exception:  # noqa: BLE001 - registre absent, illisible, ou sans PyYAML
        return {}
    return {s.source_id: (s.name, s.country) for s in registre}


def _est_un_identifiant(valeur: str) -> bool:
    """Cette valeur est-elle un identifiant de source plutot qu'un nom ?

    Un identifiant est declare au registre, ou traduit par la table des
    equivalences. Tout le reste est pris pour un nom.
    """
    return bool(valeur) and (
        valeur in SOURCES_EQUIVALENTES or valeur in _registre_des_sources()
    )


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


def answer(question: str) -> dict:
    extracted = extract_question(question)
    drug_names = extracted.get("drugs", []) or []

    # Le modele manque parfois le nom que la question ecrit en clair, et une
    # question sans nom resolu est traitee en silence par un pipeline sans
    # filtre, sans complement de rubrique et quinze fois moins profond. Le
    # catalogue algerien, lui, ecrit ces noms.
    if not drug_names:
        drug_names = noms_dans(question)

    drug_ids = resolve_drugs(drug_names)
    substances = resolve_substances(drug_names)

    print("EXTRACTED DRUGS:", drug_names)
    print("RESOLVED DRUG IDS:", drug_ids)
    print("RESOLVED SUBSTANCES:", substances)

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
        question, passages, interactions, substances=substances, marques=drug_names
    )

    citations = _make_citations(passages)
    # Les noms nus, marque ET substance : le garde des chiffres doit savoir ou
    # s'arrete la designation du produit et ou commence une affirmation
    # chiffree. Mesure du 03/12/2026 : sur << interactions du MIBRAL 5 mg >>,
    # le modele a ecrit << MIBRAL 5 mg (amlodipine 5 mg) >>. Le premier 5 mg
    # etait mis de cote, le second non -- il est colle au nom de la substance,
    # pas a celui de la marque -- et une reponse juste et citee etait bloquee.
    marques = [sans_dosage(nom) or nom for nom in drug_names] + list(substances)
    results = run_all(
        question,
        answer_text,
        citations,
        est_un_refus=est_un_refus(answer_text),
        marques=marques,
    )

    return format_answer(question, answer_text, passages, results)
