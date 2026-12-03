"""Les types du graphe, et la provenance exigee sur chaque arete.

Une affirmation qu'on ne peut pas rattacher a une source ne doit pas etre
montree a un lecteur. La regle existe deja dans le projet : :class:`Provenance`
rend le champ obligatoire plutot qu'optionnel, dans ``schemas.py``. Elle est
appliquee ici une seconde fois, a l'entree du graphe, pour deux raisons.

La premiere est que quatre personnes peuplent le graphe le meme jour. Si
chacune doit penser a joindre la source, l'autorite et le pays, l'oubli finit
par arriver, et il arrive en silence : l'arete entre, le graphe parait complet,
et c'est une reponse citee a personne qui le revele plus tard. En refusant
l'arete a la construction, l'oubli tombe tout de suite, dans le test de celle
qui l'a ecrite.

La seconde est le nommage. Une arete dont un bout n'existe pas encore est
refusee elle aussi, au lieu de creer le noeud manquant en silence. C'est ce qui
attrape le desaccord le plus probable de la journee : les interactions citent
135 DCI quand le catalogue en compte 107, et deux modules qui normalisent
differemment le nom d'une molecule produiraient deux noeuds pour elle, donc un
graphe coupe en deux sans que rien ne proteste.
"""

from __future__ import annotations

import networkx as nx

from pharmeazor.schemas import Authority

__all__ = [
    "APPARTIENT_A",
    "CLASSE_ATC",
    "CONTIENT",
    "DECRIT_PAR",
    "DOCUMENT",
    "FABRIQUE_PAR",
    "GROUPE_EQUIVALENCE",
    "INTERAGIT_AVEC",
    "LABORATOIRE",
    "MEDICAMENT",
    "MEMBRE_DE",
    "SUBSTANCE",
    "TYPES_DE_NOEUDS",
    "TYPES_D_ARETES",
    "ProvenanceManquante",
    "ajouter_arete",
    "ajouter_noeud",
    "cle",
    "compter",
    "graphe_vide",
]

# Les six types de noeuds. Personne n'ecrit la chaine a la main : un accent ou
# une majuscule de travers suffirait a creer un second type, muet.
MEDICAMENT = "Medicament"
SUBSTANCE = "Substance"
CLASSE_ATC = "ClasseATC"
LABORATOIRE = "Laboratoire"
GROUPE_EQUIVALENCE = "GroupeEquivalence"
DOCUMENT = "Document"

TYPES_DE_NOEUDS = (
    MEDICAMENT,
    SUBSTANCE,
    CLASSE_ATC,
    LABORATOIRE,
    GROUPE_EQUIVALENCE,
    DOCUMENT,
)

# Les six types d'aretes.
CONTIENT = "CONTIENT"
INTERAGIT_AVEC = "INTERAGIT_AVEC"
MEMBRE_DE = "MEMBRE_DE"
APPARTIENT_A = "APPARTIENT_A"
FABRIQUE_PAR = "FABRIQUE_PAR"
DECRIT_PAR = "DECRIT_PAR"

TYPES_D_ARETES = (
    CONTIENT,
    INTERAGIT_AVEC,
    MEMBRE_DE,
    APPARTIENT_A,
    FABRIQUE_PAR,
    DECRIT_PAR,
)


class ProvenanceManquante(ValueError):
    """Une arete est arrivee sans source, sans autorite ou sans pays.

    Le message nomme les trois valeurs recues, y compris celles qui etaient
    correctes : en peuplant 1 510 aretes d'un coup, savoir laquelle manquait
    vaut mieux que savoir qu'il en manquait une.
    """


def graphe_vide() -> nx.MultiDiGraph:
    """Un graphe oriente qui accepte plusieurs aretes entre deux memes noeuds.

    Deux substances peuvent etre reliees par plus d'une interaction, chacune
    avec son niveau et sa source ; un graphe simple en perdrait toutes sauf une.
    """
    return nx.MultiDiGraph()


def cle(type_: str, identifiant: str) -> str:
    """L'identite d'un noeud, pour que deux modules tombent sur le meme.

    Le type fait partie de la cle : une substance et un medicament peuvent
    porter le meme nom sans se confondre.
    """
    return f"{type_}:{identifiant}"


def ajouter_noeud(
    graphe: nx.MultiDiGraph,
    type_: str,
    identifiant: str,
    **attributs: object,
) -> str:
    """Ajoute un noeud et rend sa cle. Rappeler la fonction met a jour le noeud."""
    if type_ not in TYPES_DE_NOEUDS:
        raise ValueError(f"type de noeud inconnu : {type_!r} -- attendu l'un de {TYPES_DE_NOEUDS}")
    if not identifiant or not str(identifiant).strip():
        raise ValueError(f"un noeud {type_} sans identifiant ne pourra jamais etre retrouve")
    nom = cle(type_, identifiant)
    graphe.add_node(nom, type=type_, identifiant=identifiant, **attributs)
    return nom


def ajouter_arete(
    graphe: nx.MultiDiGraph,
    type_: str,
    depuis: str,
    vers: str,
    *,
    source: str,
    autorite: Authority | int,
    pays: str,
    **attributs: object,
) -> None:
    """Ajoute une arete, ou refuse de le faire.

    Les trois valeurs de provenance sont des arguments nommes obligatoires :
    elles ne peuvent pas etre oubliees en les decalant dans l'ordre, et un appel
    qui les omet ne compile pas plutot que de produire une arete muette.
    """
    if type_ not in TYPES_D_ARETES:
        raise ValueError(f"type d'arete inconnu : {type_!r} -- attendu l'un de {TYPES_D_ARETES}")

    manquant = [
        nom
        for nom, valeur in (("source", source), ("autorite", autorite), ("pays", pays))
        if valeur is None or (isinstance(valeur, str) and not valeur.strip())
    ]
    if manquant:
        raise ProvenanceManquante(
            f"arete {type_} de {depuis!r} vers {vers!r} : il manque {', '.join(manquant)} "
            f"(source={source!r}, autorite={autorite!r}, pays={pays!r})"
        )

    for bout in (depuis, vers):
        if bout not in graphe:
            raise ValueError(
                f"noeud inconnu : {bout!r} -- ajoute-le avant l'arete. "
                "Un bout absent vient presque toujours d'un nom normalise "
                "differemment par deux modules."
            )

    graphe.add_edge(
        depuis,
        vers,
        type=type_,
        source=source,
        autorite=Authority(autorite),
        pays=str(pays).upper(),
        **attributs,
    )


def compter(graphe: nx.MultiDiGraph) -> dict[str, int]:
    """Le nombre de noeuds et d'aretes par type.

    C'est le critere de recette de chaque fiche de peuplement : on attend
    863 Medicament, 1 510 INTERAGIT_AVEC, 764 MEMBRE_DE, et ainsi de suite.
    """
    compte: dict[str, int] = {}
    for _, donnees in graphe.nodes(data=True):
        type_ = str(donnees.get("type", "?"))
        compte[type_] = compte.get(type_, 0) + 1
    for _, _, donnees in graphe.edges(data=True):
        type_ = str(donnees.get("type", "?"))
        compte[type_] = compte.get(type_, 0) + 1
    return compte
