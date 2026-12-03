"""Les noeuds que le catalogue fournit, et les aretes qui les relient.

Ce module repond a la premiere moitie de la difficulte 6 : peupler le graphe.
Il ne lit que des tables deja versionnees dans ``data/reference/`` et n'ajoute
aucun fait : chaque noeud, chaque arete vient d'une ligne de CSV.

Ce qu'il apporte au reste de l'equipe
-------------------------------------
Seuls 34 produits du catalogue ont un RCP decoupe en passages. En reliant les
863 produits a leurs 107 substances, une question posee sur une marque atteint
ce qui est ecrit sur sa molecule. C'est le premier maillon des chaines
multi-etapes de la semaine 4, et c'est ce qui permet a ``interactions.py`` de
rattacher une interaction a une substance sans avoir a nommer une marque au
hasard -- le defaut mesure le 19/11 sur le diclofenac, ou 36 marques portaient
la substance et une seule etait citee.

Trois pieges trouves dans les donnees
-------------------------------------
**Le pays de la provenance n'est pas le pays du fabricant.** ``pays`` sur une
arete dit quelle juridiction affirme le fait : la nomenclature est algerienne,
donc ``DZ``, meme pour un produit fabrique en France. Le pays de l'usine est
un attribut a part, ``pays_fabricant``.

**Quatre laboratoires declarent deux pays** selon le produit : DAR AL DAWA,
HIKMA PHARMA ALGERIA, TABUK ALGERIE et AT PHARMA. Ecrire un seul ``pays`` sur
le noeud aurait laisse gagner la derniere ligne lue, en silence. Le noeud
porte donc ``pays_declares``, l'ensemble de ce que le registre dit de lui, et
chaque arete ``FABRIQUE_PAR`` garde le pays de son produit.

**Le code de statut F / I n'est pas l'etat de retrait.** Il vaut F pour 794
produits et I pour 69, et sa legende n'est publiee nulle part. Il est recopie
tel quel sous le nom ``code_statut``, jamais traduit. Les retraits sont dans
``retraits_40molecules.csv`` et appartiennent a ``interactions.py``.

Ce que ce module ne fait pas
----------------------------
Il ne cree ni interaction, ni retrait, ni document : ces aretes-la sont ecrites
par les autres modules du paquet, qui appellent le meme ``ontologie.py``.
"""

from __future__ import annotations

import csv
import re

from pharmeazor.config import settings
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
    ajouter_arete,
    ajouter_noeud,
    cle,
    graphe_vide,
)
from pharmeazor.schemas import Authority

__all__ = [
    "PROVENANCE_DZAIR",
    "PROVENANCE_NOMENCLATURE",
    "SUFFIXE",
    "peupler",
    "peupler_classes_atc",
    "peupler_equivalences",
    "peupler_produits",
]

#: Le jeu elargi : 863 produits, 107 substances. Le jeu de la semaine 1 reste
#: lisible en passant ``suffixe=""``, pour ne pas faire mentir son rapport.
SUFFIXE = "_40molecules"

#: Ce que le ministere affirme. Rang 3 : la nomenclature dit ce qui est
#: enregistre, pas la posologie.
PROVENANCE_NOMENCLATURE = {
    "source": "nomenclature",
    "autorite": Authority.NOMENCLATURE,
    "pays": "DZ",
}

#: Ce que dzair-pharma ajoute. Rang 1 : source professionnelle, non officielle.
PROVENANCE_DZAIR = {
    "source": "dzair_pharma",
    "autorite": Authority.PROFESSIONAL,
    "pays": "DZ",
}

#: Un code ATC en tete de la colonne ``code_atc``, qui s'ecrit
#: ``"L01XX33 - celecoxib"`` : une lettre, deux chiffres, deux lettres, deux
#: chiffres. Mesure du 03/12/2026 : les 745 lignes renseignees en portent un.
_CODE_ATC = re.compile(r"^([A-Z]\d{2}[A-Z]{2}\d{2})")


def _lire(nom: str, suffixe: str = SUFFIXE) -> list[dict[str, str]]:
    """Lire une table de ``data/reference/``.

    ``utf-8-sig`` plutot que ``utf-8`` : si un jour une table est reecrite
    avec un BOM, le nom de la premiere colonne le porterait, et toutes les
    lectures de ``drug_id`` leveraient un KeyError sans cause lisible.
    """
    chemin = settings.reference_dir / f"{nom}{suffixe}.csv"
    if not chemin.exists():
        raise FileNotFoundError(
            f"{chemin} est absent. Lancez d'abord : "
            f"python scripts/build_week1.py --suffixe {suffixe}"
        )
    with open(chemin, encoding="utf-8-sig", newline="") as fichier:
        return list(csv.DictReader(fichier))


def peupler_produits(
    graphe=None,
    lignes: list[dict[str, str]] | None = None,
    suffixe: str = SUFFIXE,
):
    """Les produits, leurs substances, leurs laboratoires.

    Recette : 863 Medicament, 107 Substance, 120 Laboratoire, 863 CONTIENT,
    863 FABRIQUE_PAR.
    """
    graphe = graphe_vide() if graphe is None else graphe
    lignes = _lire("drugs", suffixe) if lignes is None else lignes

    for ligne in lignes:
        medicament = ajouter_noeud(
            graphe,
            MEDICAMENT,
            ligne["drug_id"],
            marque=ligne["brand_name"].strip(),
            forme=ligne["form"].strip(),
            dosage=ligne["strength_raw"].strip(),
            conditionnement=ligne["packaging_raw"].strip(),
            liste=ligne["list_class"].strip(),
            no_enregistrement=ligne["registration_no"].strip(),
            # Recopie, jamais traduit : voir la note du module.
            code_statut=ligne["status"].strip(),
            classe_therapeutique=ligne["therapeutic_class"].strip(),
            version_source=ligne["source_version"].strip(),
        )

        substance = ajouter_noeud(graphe, SUBSTANCE, ligne["inn"].strip())
        ajouter_arete(
            graphe, CONTIENT, medicament, substance, **PROVENANCE_NOMENCLATURE
        )

        nom_labo = ligne["lab_name"].strip()
        pays_usine = ligne["lab_country"].strip()
        # Un meme laboratoire peut declarer deux pays selon le produit. On
        # ajoute au lieu de remplacer, sinon la derniere ligne lue gagnerait.
        cle_labo = cle(LABORATOIRE, nom_labo)
        connus = graphe.nodes[cle_labo]["pays_declares"] if cle_labo in graphe else ()
        laboratoire = ajouter_noeud(
            graphe,
            LABORATOIRE,
            nom_labo,
            pays_declares=tuple(sorted({*connus, pays_usine} - {""})),
        )
        ajouter_arete(
            graphe,
            FABRIQUE_PAR,
            medicament,
            laboratoire,
            pays_fabricant=pays_usine,
            **PROVENANCE_NOMENCLATURE,
        )

    return graphe


def _substances_par_enregistrement(graphe) -> dict[str, set[str]]:
    """Quelles substances chaque numero d'enregistrement amene, via CONTIENT.

    On traverse le graphe au lieu de relire la table : un numero absent du
    graphe est donc ignore, et aucune arete ne peut viser un noeud qui
    n'existe pas. Un numero porte par deux produits -- il y en a un,
    ``003/13 G 181/13/24`` -- amene les substances des deux.
    """
    index: dict[str, set[str]] = {}
    for nom, donnees in graphe.nodes(data=True):
        if donnees.get("type") != MEDICAMENT:
            continue
        enregistrement = str(donnees.get("no_enregistrement", "")).strip()
        if not enregistrement:
            continue
        for _, arrivee, attributs in graphe.out_edges(nom, data=True):
            if attributs.get("type") == CONTIENT:
                index.setdefault(enregistrement, set()).add(arrivee)
    return index


def peupler_classes_atc(
    graphe,
    lignes: list[dict[str, str]] | None = None,
    suffixe: str = SUFFIXE,
):
    """Les classes ATC, rattachees a la substance et non a la marque.

    L'ATC classe une molecule : porter l'arete sur la substance evite de
    repeter la meme classe sur les dizaines de marques qui la contiennent, et
    ouvre le chemin marque -> substance -> classe que demande la semaine 4.

    La table donne le code par numero d'enregistrement, donc par produit. Les
    99 substances atteintes recoivent chacune un seul code -- verifie le
    03/12/2026, aucun desaccord. Les 8 autres n'en ont aucun : dzair-pharma ne
    couvre pas tout le catalogue, et une classe inventee serait pire qu'absente.

    Recette : 35 ClasseATC, 99 APPARTIENT_A.
    """
    lignes = _lire("enrichissement_dzair", suffixe) if lignes is None else lignes
    par_enregistrement = _substances_par_enregistrement(graphe)

    deja: set[tuple[str, str]] = set()
    for ligne in lignes:
        libelle = ligne["code_atc"].strip()
        if not libelle:
            continue
        trouve = _CODE_ATC.match(libelle)
        if not trouve:
            raise ValueError(
                f"code ATC illisible : {libelle!r} (enregistrement "
                f"{ligne['registration_no']!r}). La colonne s'ecrit "
                "'L01XX33 - celecoxib' ; si dzair-pharma a change de format, "
                "c'est _CODE_ATC qu'il faut corriger, pas la ligne a ignorer."
            )
        code = trouve.group(1)
        classe = ajouter_noeud(graphe, CLASSE_ATC, code, libelle=libelle)

        for substance in par_enregistrement.get(ligne["registration_no"].strip(), ()):
            if (substance, code) in deja:
                continue
            deja.add((substance, code))
            ajouter_arete(
                graphe, APPARTIENT_A, substance, classe, **PROVENANCE_DZAIR
            )

    return graphe


def peupler_equivalences(
    graphe,
    lignes: list[dict[str, str]] | None = None,
    suffixe: str = SUFFIXE,
):
    """Les groupes d'equivalents, et l'appartenance de chaque produit.

    Le groupe est un noeud a part entiere, pas une arete entre produits : avec
    17 membres, relier chacun a chacun ferait 272 aretes pour dire une seule
    chose, et ``differences_dans_le_groupe`` n'aurait nulle part a vivre.

    Recette : 149 GroupeEquivalence, 764 MEMBRE_DE.
    """
    lignes = _lire("equivalents", suffixe) if lignes is None else lignes

    for ligne in lignes:
        groupe = ajouter_noeud(
            graphe,
            GROUPE_EQUIVALENCE,
            ligne["group_id"],
            dci=ligne["inn"].strip(),
            dosage=ligne["strength"].strip(),
            famille_de_forme=ligne["form_family"].strip(),
            taille=int(ligne["group_size"]) if ligne["group_size"].strip() else 0,
            # Ce qui n'est PAS homogene dans le groupe. Un pharmacien arbitre
            # sur << l'un est gastro-resistant >>, pas sur << peuvent differer >>.
            differences=ligne["differences_dans_le_groupe"].strip(),
        )
        ajouter_arete(
            graphe,
            MEMBRE_DE,
            cle(MEDICAMENT, ligne["drug_id"]),
            groupe,
            **PROVENANCE_NOMENCLATURE,
        )

    return graphe


def peupler(graphe=None, suffixe: str = SUFFIXE):
    """Tout ce que le catalogue apporte au graphe, dans l'ordre.

    L'ordre n'est pas libre : les classes et les groupes visent des noeuds que
    ``peupler_produits`` cree. Appeles a l'envers, ``ajouter_arete`` refuse
    l'arete plutot que d'inventer le noeud manquant.
    """
    graphe = peupler_produits(graphe, suffixe=suffixe)
    peupler_classes_atc(graphe, suffixe=suffixe)
    peupler_equivalences(graphe, suffixe=suffixe)
    return graphe
