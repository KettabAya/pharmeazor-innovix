from __future__ import annotations

import csv
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import networkx

from pharmeazor.graphe.ontologie import (
    CLASSE_ATC,
    CONTIENT,
    INTERAGIT_AVEC,
    MEDICAMENT,
    SUBSTANCE,
    ajouter_arete,
    ajouter_noeud,
)
from pharmeazor.schemas import Authority, InteractionLevel

PAYS_ANSM = "FR"

_NIVEAUX_TEXTE = {
    "precaution d'emploi": 2,
    "association deconseillee": 3,
    "contre-indication": 4,
}

TYPES_CIBLE = {"Substance": SUBSTANCE, "Classe": CLASSE_ATC}


def _normaliser(texte: str) -> str:
    texte = texte.replace("’", "'").strip().lower()
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c))


def niveau_depuis_texte(texte: str) -> InteractionLevel:
    cle = _normaliser(texte or "")
    if cle not in _NIVEAUX_TEXTE:
        raise ValueError(f"niveau d'interaction inconnu : {texte!r}")
    return InteractionLevel(_NIVEAUX_TEXTE[cle])

def _cle_existante(
    g: networkx.MultiDiGraph, type_: str, identifiant: str
) -> str | None:
    for cle in (f"{type_}:{identifiant}", identifiant):
        if g.has_node(cle) and g.nodes[cle].get("type") == type_:
            return cle
    return None


def _type_arete(donnees: dict[str, Any]) -> str | None:
    return donnees.get("type")


def _index_medicaments(g: networkx.MultiDiGraph) -> dict[str, list[str]]:
    """numero d'enregistrement -> identifiants des nœuds Médicament.

    Mesure du 04/12/2026 : la cle lue etait ``registration_no``, le nom de la
    colonne du CSV, alors que ``noeuds.peupler_produits`` ecrit
    ``no_enregistrement`` sur le nœud. L'index rendait donc 0 entree sur les 863
    medicaments, et ``peupler_retraits`` ne pouvait rien poser, quelles que
    soient les donnees. Les deux noms sont acceptes : un graphe bati autrement
    ne doit pas tomber en silence.
    """
    index: dict[str, list[str]] = {}
    for noeud, donnees in g.nodes(data=True):
        if donnees.get("type") != MEDICAMENT:
            continue
        numero = donnees.get("no_enregistrement") or donnees.get("registration_no")
        if numero:
            index.setdefault(str(numero).strip(), []).append(noeud)
    return index

def _lire_csv(chemin: Path) -> list[dict[str, str]]:
    with Path(chemin).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _assurer_noeud(
    g: networkx.MultiDiGraph,
    type_: str,
    identifiant: str,
    compteur: Counter,
) -> str:
    existante = _cle_existante(g, type_, identifiant)
    if existante is not None:
        return existante
    compteur[type_] += 1
    return ajouter_noeud(g, type_, identifiant, origine="thesaurus")


def peupler_interactions(
    g: networkx.MultiDiGraph,
    chemin_csv: Path | str,
    cle_substance: Callable[[str], str] = lambda nom: nom.strip(),
) -> dict[str, Any]:
    crees: Counter = Counter()
    par_niveau: Counter = Counter()
    par_cible: Counter = Counter()
    nb = 0
    for ligne in _lire_csv(Path(chemin_csv)):
        niveau = niveau_depuis_texte(ligne["niveau"])
        type_cible = TYPES_CIBLE.get(ligne["type_cible"].strip())
        if type_cible is None:
            raise ValueError(f"type_cible inconnu : {ligne['type_cible']!r}")
        source = ligne["source_origine"].strip()
        url = ligne["url"].strip()
        if not source or not url:
            raise ValueError(
                f"interaction sans source ni url : {ligne['inn']} -> {ligne['substance_cible']}"
            )
        depuis = _assurer_noeud(g, SUBSTANCE, cle_substance(ligne["inn"]), crees)
        cible = ligne["substance_cible"]
        vers_id = cible.strip() if type_cible == CLASSE_ATC else cle_substance(cible)
        vers = _assurer_noeud(g, type_cible, vers_id, crees)
        ajouter_arete(
            g,
            INTERAGIT_AVEC,
            depuis,
            vers,
            source=source,
            autorite=Authority.PROFESSIONAL,
            pays=PAYS_ANSM,
            niveau=niveau,
            risques=ligne["risques"],
            conduite_a_tenir=ligne["conduite_a_tenir"],
            source_origine=source,
            url=url,
            autorite_source_csv=ligne["autorite_effective"],
        )
        nb += 1
        par_niveau[int(niveau)] += 1
        par_cible[type_cible] += 1
    return {
        "aretes": nb,
        "par_niveau": dict(par_niveau),
        "par_type_cible": dict(par_cible),
        "noeuds_thesaurus_crees": dict(crees),
    }


def interactions_du_produit(
    g: networkx.MultiDiGraph, drug_id: str
) -> list[tuple[str, str, dict[str, Any]]]:
    depart = _cle_existante(g, MEDICAMENT, drug_id) or drug_id
    substances = [
        vers
        for _, vers, donnees in g.out_edges(depart, data=True)
        if _type_arete(donnees) == CONTIENT
    ]
    resultat = [
        (sub, cible, donnees)
        for sub in dict.fromkeys(substances)
        for _, cible, donnees in g.out_edges(sub, data=True)
        if _type_arete(donnees) == INTERAGIT_AVEC
    ]
    resultat.sort(key=lambda t: (-int(t[2]["niveau"]), t[1]))
    return resultat


def substances_hors_catalogue(
    interactions_csv: Path | str,
    drugs_csv: Path | str,
    cle_substance: Callable[[str], str] = lambda nom: nom.strip(),
) -> set[str]:
    catalogue = {cle_substance(x["inn"]) for x in _lire_csv(Path(drugs_csv))}
    citees: set[str] = set()
    for ligne in _lire_csv(Path(interactions_csv)):
        citees.add(cle_substance(ligne["inn"]))
        if ligne["type_cible"].strip() == "Substance":
            citees.add(cle_substance(ligne["substance_cible"]))
    return citees - catalogue


def peupler_retraits(g: networkx.MultiDiGraph, chemin_csv: Path | str) -> dict[str, Any]:

    index = _index_medicaments(g)
    lignes_par_noeud: dict[str, list[dict[str, str]]] = {}
    sans_noeud: list[str] = []
    nb = 0
    for ligne in _lire_csv(Path(chemin_csv)):
        nb += 1
        cibles = index.get(ligne["registration_no"].strip())
        if not cibles:
            sans_noeud.append(ligne["registration_no"])
            continue
        for noeud in cibles:
            lignes_par_noeud.setdefault(noeud, []).append(ligne)
    for noeud, lignes in lignes_par_noeud.items():
        datees = [x for x in lignes if x["withdrawal_date"].strip()]
        retenue = max(datees, key=lambda x: x["withdrawal_date"]) if datees else lignes[0]
        # Les noms du CSV (``withdrawal_*``) en plus des noms francais : la
        # regle R2 de raisonnement.py lit les premiers, et elle rendait
        # date et motif a None meme quand la ligne les portait.
        g.nodes[noeud].update(
            retire=True,
            retrait_date=retenue["withdrawal_date"].strip() or None,
            retrait_motif=retenue["withdrawal_reason"].strip() or None,
            withdrawal_date=retenue["withdrawal_date"].strip() or None,
            withdrawal_reason=retenue["withdrawal_reason"].strip() or None,
            source_retrait="nomenclature",
            autorite_retrait=Authority.NOMENCLATURE,
            pays_retrait="DZ",
            retraits=[
                {
                    "date": x["withdrawal_date"].strip() or None,
                    "motif": x["withdrawal_reason"].strip() or None,
                    "feuille": x["source_sheet"].strip(),
                }
                for x in lignes
            ],
        )
    return {
        "lignes_lues": nb,
        "lignes_posees": nb - len(sans_noeud),
        "medicaments_retires": len(lignes_par_noeud),
        "sans_noeud": sans_noeud,
    }