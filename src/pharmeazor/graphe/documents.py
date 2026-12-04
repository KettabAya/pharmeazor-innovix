"""Fiche D : le pont entre le graphe et les documents/citations.

Construit les noeuds Document et les aretes DECRIT_PAR (une par rubrique),
et rend les citations triees par autorite puis par pays.
Ne depend que du contrat de la fiche A (ontologie.py).
"""
from __future__ import annotations

import json
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path

from pharmeazor.graphe.ontologie import (
    DECRIT_PAR,
    DOCUMENT,
    MEDICAMENT,
    ajouter_arete,
    ajouter_noeud,
    cle,
)

# Un pays vide n'est JAMAIS remplace par "DZ" : on le marque explicitement.
PAYS_INCONNU = "INCONNU"

RUBRIQUES = (
    "posologie",
    "interactions",
    "contre_indications",
    "indications",
    "effets_indesirables",
)


def _sans_accents(texte: str) -> str:
    nfd = unicodedata.normalize("NFD", texte)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def normaliser_rubrique(section_type: str | None) -> str | None:
    """Ramene un titre de rubrique a l'une des cinq rubriques, sinon None."""
    if not section_type:
        return None
    s = _sans_accents(str(section_type)).lower().replace("_", " ").replace("-", " ")
    if "posolog" in s:
        return "posologie"
    if "interact" in s:
        return "interactions"
    if "contre" in s:
        return "contre_indications"
    if "indication" in s:
        return "indications"
    if "effet" in s or "indesirable" in s:
        return "effets_indesirables"
    return None


def normaliser_pays(valeur: str | None) -> str:
    v = (valeur or "").strip().upper()
    return v or PAYS_INCONNU


def rang_autorite(valeur) -> int:
    """Rang 0-4. Valeur inconnue : erreur, on n'invente jamais un rang."""
    if valeur is None or valeur == "":
        raise ValueError("autorite manquante")
    try:
        rang = int(getattr(valeur, "value", valeur))
    except (TypeError, ValueError):
        try:
            from pharmeazor.schemas import Authority

            membre = Authority[str(valeur).strip().upper()]
            rang = int(getattr(membre, "value", membre))
        except (ImportError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"autorite non reconnue : {valeur!r}") from exc
    if not 0 <= rang <= 4:
        raise ValueError(f"autorite hors de l'echelle 0-4 : {valeur!r} (index ancien ?)")
    return rang


def charger_documents(chemin: str | Path) -> list[dict]:
    """Accepte une liste, ou un dict {nom_document: fiche} (la cle devient document_id)."""
    data = json.loads(Path(chemin).read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("documents"), list):
        data = data["documents"]
    if isinstance(data, dict):
        return [{"document_id": nom, **fiche} for nom, fiche in data.items()]
    return list(data)


def lire_passages(chemin: str | Path) -> Iterator[dict]:
    with Path(chemin).open(encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if ligne:
                yield json.loads(ligne)


def repartition_pays(documents: list[dict]) -> dict[str, int]:
    """Ex. attendu : {'FR': 58, 'DZ': 4, 'INCONNU': 2}."""
    return dict(Counter(normaliser_pays(d.get("country")) for d in documents))


def _identifiant(doc: dict, i: int) -> str:
    return doc.get("document_id") or doc.get("doc_id") or f"DOC-{i + 1:03d}"


def _document_du_passage(p: dict, ids_tries: list[str], uniques: dict) -> str | None:
    """Retrouve le document d'un passage, sans jamais deviner entre deux candidats.

    Ordre : champ explicite, puis passage_id qui commence par l'id du document
    (le plus long gagne), puis (drug_id, source_name) seulement s'il est unique.
    """
    for champ in ("document_id", "doc_id", "document"):
        if p.get(champ):
            return p[champ]
    pid = str(p.get("passage_id", ""))
    for doc_id in ids_tries:
        if pid.startswith(doc_id):
            return doc_id
    return uniques.get((p.get("drug_id"), p.get("source_name")))


def peupler_documents(g, documents_path, passages_path) -> dict:
    """Ajoute les noeuds Document et les aretes DECRIT_PAR. Rend un rapport."""
    documents = charger_documents(documents_path)
    ids = [_identifiant(d, i) for i, d in enumerate(documents)]
    ids_tries = sorted(ids, key=len, reverse=True)
    doublons = Counter((d.get("drug_id"), d.get("source_name")) for d in documents)
    uniques = {
        (d.get("drug_id"), d.get("source_name")): ids[i]
        for i, d in enumerate(documents)
        if doublons[(d.get("drug_id"), d.get("source_name"))] == 1
    }

    # document -> rubrique -> [passage_id]
    index: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    autres = Counter()
    non_rattaches = 0
    ensemble_ids = set(ids)
    for p in lire_passages(passages_path):
        rubrique = normaliser_rubrique(p.get("section_type"))
        if rubrique is None:
            autres[p.get("section_type")] += 1
            continue
        doc_id = _document_du_passage(p, ids_tries, uniques)
        if doc_id not in ensemble_ids:
            non_rattaches += 1  # compte, jamais ignore en silence
            continue
        index[doc_id][rubrique].append(p["passage_id"])

    rapport = {
        "documents": len(documents),
        "relies": 0,
        "orphelins": [],          # drug_id absent du graphe : jamais ignore en silence
        "sans_rubrique": [],      # document sans aucun passage rattache
        "sans_pays": [],          # documents dont country est vide
        "officiels_sans_pays": [],  # autorite >= 3 mais pays vide : a trancher par l'equipe
        "cles_ambigues": [k for k, n in doublons.items() if n > 1],
        "repartition": repartition_pays(documents),
        "aretes": 0,
        "rubriques_ignorees": dict(autres),
        "passages_non_rattaches": non_rattaches,
    }

    for doc, doc_id in zip(documents, ids, strict=True):
        drug_id = doc.get("drug_id")
        pays = normaliser_pays(doc.get("country"))
        rang = rang_autorite(doc.get("authority"))
        source = doc.get("source_name") or ""
        if pays == PAYS_INCONNU:
            rapport["sans_pays"].append(doc_id)
            if rang >= 3:
                rapport["officiels_sans_pays"].append(doc_id)

        noeud_doc = ajouter_noeud(
            g, DOCUMENT, doc_id,
            drug_id=drug_id, source_name=source, url=doc.get("url"),
            document_type=doc.get("document_type"), autorite=rang, pays=pays,
            pays_manquant=(pays == PAYS_INCONNU),
        )

        noeud_med = cle(MEDICAMENT, drug_id)
        if noeud_med not in g:
            rapport["orphelins"].append(doc_id)
            continue
        rubriques = index.get(doc_id, {})
        if not rubriques:
            rapport["sans_rubrique"].append(doc_id)
            continue
        for rubrique in RUBRIQUES:
            passages = rubriques.get(rubrique)
            if not passages:
                continue
            ajouter_arete(
                g, DECRIT_PAR, noeud_med, noeud_doc,
                source=source, autorite=rang, pays=pays,
                rubrique=rubrique, passages=list(passages), url=doc.get("url"),
            )
            rapport["aretes"] += 1
        rapport["relies"] += 1
    return rapport


def _cle_tri(citation: dict) -> tuple:
    pays = citation["pays"]
    ordre_pays = (0, "") if pays == "DZ" else (2, "") if pays == PAYS_INCONNU else (1, pays)
    return (-citation["autorite"], ordre_pays)


def citations_pour(g, drug_id: str, rubrique: str) -> list[dict]:
    """Passages cites pour (medicament, rubrique), autorite decroissante puis pays.

    A autorite egale, DZ passe devant les autres pays, pays inconnu en dernier.
    """
    cible = normaliser_rubrique(rubrique) or rubrique
    noeud_med = cle(MEDICAMENT, drug_id)
    if noeud_med not in g:
        return []
    citations = []
    for _u, vers, d in g.out_edges(noeud_med, data=True):
        if d.get("type") != DECRIT_PAR or d.get("rubrique") != cible:
            continue
        for pid in d.get("passages", []):
            citations.append({
                "passage_id": pid,
                "document": g.nodes[vers].get("identifiant", vers),
                "rubrique": cible,
                "source": d.get("source"),
                "autorite": int(d["autorite"]),
                "pays": d.get("pays"),
                "url": d.get("url"),
            })
    return sorted(citations, key=_cle_tri)  # tri stable : l'ordre des passages est conserve


def interactions_algeriennes(
    g, autorite_min: int = 3, inclure_pays_inconnu: bool = False
) -> dict[str, list[dict]]:
    """Rubriques 'interactions' des documents algeriens OFFICIELS (autorite >= 3).

    Un document dont le pays est vide n'est jamais compte comme algerien, sauf si
    l'equipe le decide (inclure_pays_inconnu=True).
    """
    acceptes = {"DZ"} | ({PAYS_INCONNU} if inclure_pays_inconnu else set())

    def garder(d: dict) -> bool:
        return d.get("pays") in acceptes and int(d["autorite"]) >= autorite_min

    sortie: dict[str, list[dict]] = {}
    for u, _v, d in g.edges(data=True):
        if d.get("type") == DECRIT_PAR and d.get("rubrique") == "interactions" and garder(d):
            drug_id = g.nodes[u]["identifiant"]
            if drug_id not in sortie:
                sortie[drug_id] = [
                    c for c in citations_pour(g, drug_id, "interactions")
                    if c["pays"] in acceptes and c["autorite"] >= autorite_min
                ]
    return sortie
