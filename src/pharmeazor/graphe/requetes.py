"""Requetes d'exemple sur le graphe de connaissances.

Reprend les trois interrogations ecrites par Alaa Nour El Houda Adjimi sur la
branche ``alaa/fiche-b`` -- ``get_drug_information``, ``drugs_by_country`` et le
voisinage d'un medicament -- mais posees sur le graphe que l'equipe construit
deja avec :mod:`pharmeazor.graphe.noeuds`, au lieu du graphe reconstruit a part.

Pourquoi ne pas reprendre sa branche telle quelle : son ``build_graph.py``
rebatit le meme graphe depuis les memes CSV, sans passer par
:mod:`pharmeazor.graphe.ontologie`. Mesure du 04/12/2026 : son ``compter.json``
rend exactement 1 274 noeuds et 2 589 aretes, chiffre pour chiffre ce que rend
``noeuds.peupler()``, et ses trois CSV sont identiques a ceux de
``data/reference/`` (md5 egaux apres normalisation des fins de ligne). Garder
les deux chemins ferait deux graphes a tenir a jour, dont un seul porte les
garde-fous de provenance de l'ontologie.

Ses requetes, elles, n'existaient nulle part ailleurs : ce sont elles qu'on
garde, et ce sont les requetes d'exemple que l'enonce demande.
"""

from __future__ import annotations

import unicodedata

import networkx as nx

from pharmeazor.graphe.ontologie import (
    APPARTIENT_A,
    CLASSE_ATC,
    CONTIENT,
    FABRIQUE_PAR,
    GROUPE_EQUIVALENCE,
    LABORATOIRE,
    MEDICAMENT,
    MEMBRE_DE,
    SUBSTANCE,
    cle,
)
from pharmeazor.registry import resolve_drug_ids


def _normaliser(valeur: object) -> str:
    """Sans accents, sans casse, sans espaces aux bords."""
    texte = str(valeur or "")
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).strip().upper()


def identifiants_pour_nom(nom: str) -> list[str]:
    """Les identifiants du catalogue derriere ce nom de marque.

    Le registre est la seule autorite sur les alias : le reecrire ici en ferait
    une deuxieme liste a tenir a jour.

    Le tiret est reessaye comme une espace. Mesure du 04/12/2026 :
    ``resolve_drug_ids("DOLI BIEN")`` rend trois identifiants, mais
    ``resolve_drug_ids("DOLI-BIEN")`` n'en rend aucun, et 25 des 28 noms a tiret
    de ``name_index_40molecules.csv`` sont injoignables sans ce repli.
    """
    return resolve_drug_ids(nom) or resolve_drug_ids(nom.replace("-", " "))


def information_du_medicament(graphe: nx.MultiDiGraph, nom: str) -> list[dict]:
    """Tout ce que le graphe sait des produits portant ce nom.

    Premiere requete d'exemple : partir d'un nom de marque et remonter les
    quatre relations sortantes du medicament -- sa ou ses substances, son
    laboratoire, ses groupes d'equivalence, ses classes ATC.
    """
    resultats = []

    for drug_id in identifiants_pour_nom(nom):
        noeud = cle(MEDICAMENT, drug_id)
        if noeud not in graphe:
            continue

        attributs = graphe.nodes[noeud]
        information = {
            "drug_id": drug_id,
            "marque": attributs.get("marque"),
            "dosage": attributs.get("dosage"),
            "forme": attributs.get("forme"),
            "substances": [],
            "laboratoires": [],
            "groupes_equivalence": [],
            "classes_atc": [],
            "pays_fabrication": [],
        }

        for _, cible, donnees in graphe.out_edges(noeud, data=True):
            type_arete = donnees.get("type")
            identifiant = graphe.nodes[cible].get("identifiant", cible)

            if type_arete == CONTIENT:
                information["substances"].append(identifiant)
            elif type_arete == FABRIQUE_PAR:
                information["laboratoires"].append(identifiant)
                if donnees.get("pays_fabricant"):
                    information["pays_fabrication"].append(donnees["pays_fabricant"])
            elif type_arete == MEMBRE_DE:
                information["groupes_equivalence"].append(identifiant)
            elif type_arete == APPARTIENT_A:
                information["classes_atc"].append(identifiant)

        # Une substance peut porter sa classe ATC sans que le medicament la
        # porte lui-meme : 99 aretes APPARTIENT_A seulement partent d'un
        # medicament, alors que le graphe compte 87 classes.
        for substance in information["substances"]:
            noeud_substance = cle(SUBSTANCE, substance)
            if noeud_substance not in graphe:
                continue
            for _, cible, donnees in graphe.out_edges(noeud_substance, data=True):
                if (
                    donnees.get("type") == APPARTIENT_A
                    and graphe.nodes[cible].get("type") == CLASSE_ATC
                ):
                    classe = graphe.nodes[cible].get("identifiant", cible)
                    if classe not in information["classes_atc"]:
                        information["classes_atc"].append(classe)

        for champ in (
            "substances",
            "laboratoires",
            "groupes_equivalence",
            "classes_atc",
            "pays_fabrication",
        ):
            information[champ] = sorted(set(information[champ]))

        resultats.append(information)

    return resultats


def medicaments_par_pays(graphe: nx.MultiDiGraph, pays: str) -> list[dict]:
    """Les medicaments fabriques dans ce pays.

    Deuxieme requete d'exemple. Le pays est lu sur l'arete FABRIQUE_PAR, ou il
    designe l'usine du produit, et non sur le noeud Laboratoire, ou
    ``pays_declares`` peut en porter deux : quatre laboratoires du catalogue
    declarent deux pays, et les confondre attribuerait a un produit un pays ou
    il n'est pas fabrique.
    """
    cherche = _normaliser(pays)
    resultats = []

    for noeud, attributs in graphe.nodes(data=True):
        if attributs.get("type") != MEDICAMENT:
            continue

        for _, laboratoire, donnees in graphe.out_edges(noeud, data=True):
            if donnees.get("type") != FABRIQUE_PAR:
                continue
            if _normaliser(donnees.get("pays_fabricant")) != cherche:
                continue

            resultats.append({
                "drug_id": attributs.get("identifiant"),
                "marque": attributs.get("marque"),
                "laboratoire": graphe.nodes[laboratoire].get("identifiant", laboratoire),
                "pays_fabricant": donnees.get("pays_fabricant"),
                "source": donnees.get("source"),
                "autorite": donnees.get("autorite"),
            })
            break

    return sorted(resultats, key=lambda r: str(r["drug_id"]))


def voisinage_du_medicament(graphe: nx.MultiDiGraph, drug_id: str) -> dict:
    """Le voisinage immediat d'un medicament, pret a etre dessine.

    Troisieme requete d'exemple. Alaa en faisait une figure matplotlib ; on rend
    ici les noeuds et les aretes, ce qui se teste et se dessine ensuite sans
    imposer une dependance graphique a la bibliotheque.

    Chaque arete porte sa provenance : c'est la regle du projet, et une figure
    sans source ne vaut rien a un pharmacien.
    """
    noeud = cle(MEDICAMENT, drug_id)
    if noeud not in graphe:
        return {"centre": None, "noeuds": [], "aretes": []}

    interessants = {SUBSTANCE, LABORATOIRE, CLASSE_ATC, GROUPE_EQUIVALENCE}
    noeuds = {
        noeud: {
            "type": MEDICAMENT,
            "identifiant": graphe.nodes[noeud].get("identifiant", drug_id),
            "libelle": graphe.nodes[noeud].get("marque"),
        }
    }
    aretes = []

    for _, cible, donnees in graphe.out_edges(noeud, data=True):
        type_cible = graphe.nodes[cible].get("type")
        if type_cible not in interessants:
            continue

        noeuds.setdefault(cible, {
            "type": type_cible,
            "identifiant": graphe.nodes[cible].get("identifiant", cible),
            "libelle": graphe.nodes[cible].get("libelle")
            or graphe.nodes[cible].get("identifiant", cible),
        })
        aretes.append({
            "depart": noeud,
            "arrivee": cible,
            "type": donnees.get("type"),
            "source": donnees.get("source"),
            "autorite": donnees.get("autorite"),
            "pays": donnees.get("pays"),
        })

    return {
        "centre": noeud,
        "noeuds": [{"cle": k, **v} for k, v in noeuds.items()],
        "aretes": aretes,
    }
