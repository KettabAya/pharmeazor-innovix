"""Regles R1 a R5 et parcours multi-etapes du graphe."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator

import networkx as nx

from pharmeazor.graphe.documents import citations_pour
from pharmeazor.graphe.ontologie import (
    APPARTIENT_A,
    CONTIENT,
    DECRIT_PAR,
    FABRIQUE_PAR,
    GROUPE_EQUIVALENCE,
    INTERAGIT_AVEC,
    MEDICAMENT,
    MEMBRE_DE,
    SUBSTANCE,
    cle,
)
from pharmeazor.schemas import InteractionLevel


def _aretes(graphe: nx.MultiDiGraph, noeud: str) -> Iterator[dict]:
    """Retourne les aretes sortantes du noeud."""
    if noeud not in graphe:
        return

    for _, cible, donnees in graphe.out_edges(noeud, data=True):
        yield {
            "noeud_cible": cible,
            **donnees,
        }


def _citation_disponible(
    graphe: nx.MultiDiGraph,
    drug_id: str,
    rubrique: str,
) -> list[dict]:
    """Retourne les preuves rattachees aux passages."""
    try:
        return citations_pour(graphe, drug_id, rubrique)
    except (KeyError, TypeError, ValueError):
        return []


def _niveau_numerique(valeur: object) -> int | None:
    """Convertit un niveau d'interaction en entier."""
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


def _normaliser_texte(valeur: object) -> str:
    """Normalise une valeur textuelle."""
    texte = str(valeur or "").strip().upper()
    texte = unicodedata.normalize("NFKD", texte)

    return "".join(
        caractere
        for caractere in texte
        if not unicodedata.combining(caractere)
    )


def _substances_du_medicament(
    graphe: nx.MultiDiGraph,
    noeud_medicament: str,
) -> list[str]:
    """Retourne les substances contenues dans un medicament."""
    if noeud_medicament not in graphe:
        return []

    substances = []

    for _, cible, donnees in graphe.out_edges(
        noeud_medicament,
        data=True,
    ):
        if (
            donnees.get("type") == CONTIENT
            and graphe.nodes[cible].get("type") == SUBSTANCE
        ):
            substances.append(cible)

    return substances


def _dci_du_medicament(
    graphe: nx.MultiDiGraph,
    noeud_medicament: str,
) -> list[str]:
    """Recupere les DCI depuis les noeuds Substance."""
    return [
        _normaliser_texte(
            graphe.nodes[substance].get("identifiant")
        )
        for substance in _substances_du_medicament(
            graphe,
            noeud_medicament,
        )
    ]


def _interactions_du_medicament(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """Recherche les interactions directes et celles heritees de l'ATC."""
    noeud_medicament = cle(MEDICAMENT, drug_id)

    if noeud_medicament not in graphe:
        return []

    resultat = []
    deja_vu = set()

    for substance in _substances_du_medicament(
        graphe,
        noeud_medicament,
    ):
        classes = [
            classe
            for _, classe, lien in graphe.out_edges(
                substance,
                data=True,
            )
            if lien.get("type") == APPARTIENT_A
            and graphe.nodes[classe].get("type") == "ClasseATC"
        ]

        # Format actuel de l'equipe : Substance -> Substance/ClasseATC.
        for _, cible, donnees in graphe.out_edges(
            substance,
            data=True,
        ):
            if donnees.get("type") != INTERAGIT_AVEC:
                continue

            type_cible = graphe.nodes[cible].get("type")
            if type_cible not in {"Substance", "ClasseATC"}:
                continue

            identite = (
                substance,
                cible,
                donnees.get("niveau"),
                donnees.get("source_origine"),
                donnees.get("url"),
            )
            if identite in deja_vu:
                continue
            deja_vu.add(identite)

            resultat.append({
                "substance": graphe.nodes[substance].get("identifiant"),
                "classe_atc": (
                    graphe.nodes[classes[0]].get("identifiant")
                    if classes else None
                ),
                "cible": graphe.nodes[cible].get("identifiant"),
                "type_cible": (
                    "Classe" if type_cible == "ClasseATC"
                    else "Substance"
                ),
                "niveau": donnees.get("niveau"),
                "niveau_texte": donnees.get("niveau_texte"),
                "risques": donnees.get("risques"),
                "conduite_a_tenir": donnees.get("conduite_a_tenir"),
                "source": donnees.get("source_origine", donnees.get("source")),
                "source_relais": donnees.get("source_relais"),
                "autorite": donnees.get("autorite"),
                "pays": donnees.get("pays"),
                "url": donnees.get("url"),
                "inn_interaction": graphe.nodes[substance].get("identifiant"),
            })

        # Ancien format : ClasseATC -> ClasseATC (self-loop).
        for classe in classes:
            for _, cible, donnees in graphe.out_edges(
                classe,
                data=True,
            ):
                if (
                    cible != classe
                    or donnees.get("type") != INTERAGIT_AVEC
                ):
                    continue

                identite = (
                    classe,
                    donnees.get("inn"),
                    donnees.get("cible"),
                    donnees.get("niveau"),
                    donnees.get("source_origine"),
                )
                if identite in deja_vu:
                    continue
                deja_vu.add(identite)

                resultat.append({
                    "substance": donnees.get(
                        "inn",
                        graphe.nodes[substance].get("identifiant"),
                    ),
                    "classe_atc": graphe.nodes[classe].get("identifiant"),
                    "cible": donnees.get("cible"),
                    "type_cible": donnees.get("type_cible"),
                    "niveau": donnees.get("niveau"),
                    "niveau_texte": donnees.get("niveau_texte"),
                    "risques": donnees.get("risques"),
                    "conduite_a_tenir": donnees.get("conduite_a_tenir"),
                    "source": donnees.get("source_origine", donnees.get("source")),
                    "source_relais": donnees.get("source_relais"),
                    "autorite": donnees.get("autorite"),
                    "pays": donnees.get("pays"),
                    "url": donnees.get("url"),
                    "inn_interaction": donnees.get("inn"),
                })

    return resultat


def regle_r1(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """R1 : une contre-indication de niveau 4 est prioritaire."""
    interactions = _interactions_du_medicament(
        graphe,
        drug_id,
    )

    preuves = _citation_disponible(
        graphe,
        drug_id,
        "interactions",
    )

    if not preuves:
        return []

    resultat = []

    for interaction in interactions:
        niveau = _niveau_numerique(
            interaction.get("niveau")
        )

        if niveau != InteractionLevel.CONTRAINDICATED:
            continue

        resultat.append({
            "regle": "R1",
            "drug_id": drug_id,
            "niveau": 4,
            "avertissement": (
                "Contre-indication : association contre-indiquee."
            ),
            "substance": interaction.get("substance"),
            "classe_atc": interaction.get("classe_atc"),
            "cible": interaction.get("cible"),
            "conduite_a_tenir": interaction.get(
                "conduite_a_tenir"
            ),
            "source": interaction.get("source"),
            "autorite": interaction.get("autorite"),
            "pays": interaction.get("pays"),
            "preuves": preuves,
        })

    return sorted(
        resultat,
        key=lambda item: -item["niveau"],
    )


def regle_r2(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """R2 : avertir si le medicament porte explicitement retire=True."""
    noeud = cle(MEDICAMENT, drug_id)

    if noeud not in graphe:
        return []

    attributs = graphe.nodes[noeud]

    # Ne jamais deduire un retrait du code_statut.
    if attributs.get("retire") is not True:
        return []

    # La preuve d'un retrait est la nomenclature, pas un RCP.
    #
    # Mesure du 04/12/2026 : exiger une citation de rubrique << retrait >>
    # bloquait la regle meme sur un medicament explicitement retire, car les
    # aretes DECRIT_PAR ne portent que les cinq rubriques cliniques. C'est le
    # fichier des retraits de la nomenclature qui atteste un retrait, et
    # `peupler_retraits` en inscrit la provenance sur le nœud. Un document de
    # rubrique << retrait >> reste accepte en complement s'il en apparait un.
    source = attributs.get("source_retrait")
    autorite = attributs.get("autorite_retrait")
    pays = attributs.get("pays_retrait")

    if not source or autorite is None or not pays:
        return []

    preuves = _citation_disponible(
        graphe,
        drug_id,
        "retrait",
    )

    return [{
        "regle": "R2",
        "drug_id": drug_id,
        "avertissement": (
            "Attention : ce medicament est signale comme retire."
        ),
        "date_retrait": attributs.get("withdrawal_date"),
        "motif_retrait": attributs.get("withdrawal_reason"),
        "source": source,
        "autorite": autorite,
        "pays": pays,
        "preuves": preuves,
    }]



def regle_r3(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """R3 : equivalents de meme DCI, dosage et forme, fabriques en Algerie,
    avec la provenance de l'equivalence.

    L'activite de l'equivalent est rapportee comme non verifiable : la
    nomenclature ne porte pas ce champ (voir plus bas). Les quatre autres
    conditions, elles, sont verifiees.
    """
    noeud = cle(MEDICAMENT, drug_id)

    if noeud not in graphe:
        return []

    medicament = graphe.nodes[noeud]

    dci = set(_dci_du_medicament(graphe, noeud))
    dosage = _normaliser_texte(medicament.get("dosage"))
    forme = _normaliser_texte(medicament.get("forme"))

    if not dci or not dosage or not forme:
        return []

    # La preuve d'une equivalence n'est pas un RCP, c'est la nomenclature.
    #
    # Mesure du 04/12/2026 : exiger une citation de rubrique << equivalents >>
    # arretait la regle pour les 863 medicaments, car les aretes DECRIT_PAR ne
    # portent que les cinq rubriques cliniques (indications 61, posologie 63,
    # interactions 63, contre_indications 62, effets_indesirables 64) -- aucun
    # document ne decrit une equivalence, et aucun n'en decrira : l'equivalence
    # vient du fichier des equivalents de la nomenclature.
    #
    # La provenance exigible est donc celle que porte l'arete MEMBRE_DE, et elle
    # est verifiee membre par membre plus bas. Un document de rubrique
    # << equivalents >> reste accepte en complement s'il en apparait un jour.
    preuves = _citation_disponible(
        graphe,
        drug_id,
        "equivalents",
    )

    resultat = []
    deja_vu = set()

    for _, groupe, lien in graphe.out_edges(
        noeud,
        data=True,
    ):
        if (
            lien.get("type") != MEMBRE_DE
            or graphe.nodes[groupe].get("type") != GROUPE_EQUIVALENCE
        ):
            continue

        for membre, _, lien_membre in graphe.in_edges(
            groupe,
            data=True,
        ):
            if (
                membre == noeud
                or graphe.nodes[membre].get("type") != MEDICAMENT
            ):
                continue

            attrs = graphe.nodes[membre]

            # Provenance de l'equivalence, exigee avant de la rapporter.
            source = lien_membre.get("source") or lien.get("source")
            autorite = lien_membre.get("autorite", lien.get("autorite"))
            pays_provenance = lien_membre.get("pays") or lien.get("pays")

            if not source or autorite is None or not pays_provenance:
                continue

            # Activite : la nomenclature ne la porte pas.
            #
            # Mesure du 04/12/2026 sur les 863 lignes de l'extrait 2026-08 :
            # `status` ne vaut que F (794) ou I (69) -- fabrique ou importe, pas
            # actif ou retire ; `type_code` ne vaut que GE (785) ou RE (76) --
            # generique ou referent ; et `date_final` est passee pour 858 lignes
            # sur 863, donc inutilisable comme preuve d'activite sans affirmer
            # que la quasi-totalite du marche algerien est retiree.
            #
            # L'intention d'origine etait de ne rapporter que des equivalents
            # actifs. Faute du champ, on rapporte l'equivalent et on DIT que
            # l'activite n'est pas verifiable, au lieu de se taire : l'ancienne
            # version lisait `attrs.get("status")` et `attrs.get("actif")`, deux
            # cles que le noeud ne porte pas, et la regle ne pouvait jamais
            # rendre quoi que ce soit.
            activite = (
                "non renseignee dans la nomenclature (extrait "
                f"{attrs.get('version_source') or '?'})"
            )

            # Meme DCI, dosage et forme.
            dci_autre = set(
                _dci_du_medicament(graphe, membre)
            )
            dosage_autre = _normaliser_texte(
                attrs.get("dosage")
            )
            forme_autre = _normaliser_texte(
                attrs.get("forme")
            )

            dci_commune = dci.intersection(dci_autre)

            if (
                not dci_commune
                or dosage != dosage_autre
                or forme != forme_autre
            ):
                continue

            # Pays de fabrication propre a chaque medicament.
            pays_fabrication = {
                _normaliser_texte(donnees.get("pays_fabricant"))
                for _, _, donnees in graphe.out_edges(
                    membre,
                    data=True,
                )
                if donnees.get("type") == FABRIQUE_PAR
                and donnees.get("pays_fabricant")
            }

            if "ALGERIE" not in pays_fabrication:
                continue

            identifiant = attrs.get("identifiant", membre)

            if identifiant in deja_vu:
                continue

            deja_vu.add(identifiant)

            resultat.append({
                "regle": "R3",
                "drug_id": drug_id,
                "equivalent": identifiant,
                "dci": sorted(dci_commune),
                "dosage": dosage_autre,
                "forme": forme_autre,
                "activite": activite,
                "source": source,
                "autorite": autorite,
                "pays": pays_provenance,
                "pays_fabrication": sorted(pays_fabrication),
                "preuves": preuves,
            })

    return resultat
def _autorite_ordre(valeur: object) -> int:
    """Convertit l'autorite en score."""
    if valeur is None:
        return -1

    try:
        return int(valeur)
    except (TypeError, ValueError):
        texte = _normaliser_texte(valeur)

        correspondances = {
            "ECARTEE": 0,
            "SECONDAIRE": 1,
            "INSTITUTIONNELLE": 2,
            "OFFICIELLE NOMENCLATURE": 3,
            "OFFICIELLE": 4,
        }

        return correspondances.get(texte, -1)
def regle_r4(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """R4 : retourne les preuves disponibles, DZ en premier."""
    noeud = cle(MEDICAMENT, drug_id)

    if noeud not in graphe:
        return []

    preuves = _citation_disponible(
        graphe,
        drug_id,
        "interactions",
    )

    resultat = []

    for arete in _aretes(graphe, noeud):
        if arete.get("type") != DECRIT_PAR:
            continue

        if arete.get("rubrique") != "interactions":
            continue

        resultat.append({
            "regle": "R4",
            "drug_id": drug_id,
            "source": arete.get("source"),
            "autorite": arete.get("autorite"),
            "pays": arete.get("pays"),
            # Les identifiants seulement, jamais le texte des passages :
            # recopie ici, il portait le contexte du graphe a 80 334
            # caracteres pour un seul medicament, alors que le modele lit
            # deja ces memes passages dans la section PASSAGES du prompt.
            "passages": [
                (q.get("passage_id") if isinstance(q, dict) else q)
                for q in (arete.get("passages") or [])
            ],
            "preuves": preuves,
        })

    return sorted(
        resultat,
        key=lambda item: (
            str(item.get("pays", "")).upper() != "DZ",
            -_autorite_ordre(item.get("autorite")),
        ),
    )


def regle_r5(
    graphe: nx.MultiDiGraph,
    drug_id: str,
) -> list[dict]:
    """R5 : interaction heritee de la classe ATC."""
    interactions = _interactions_du_medicament(
        graphe,
        drug_id,
    )

    preuves = _citation_disponible(
        graphe,
        drug_id,
        "interactions",
    )

    return [
        {
            "regle": "R5",
            "drug_id": drug_id,
            **interaction,
            "preuves": preuves,
        }
        for interaction in interactions
    ]


def chemin(
    graphe: nx.MultiDiGraph,
    depart: str,
    arrivee: str,
) -> list[dict]:
    """Retourne les etapes d'un chemin entre deux noeuds."""
    if depart not in graphe or arrivee not in graphe:
        return []

    try:
        noeuds = nx.shortest_path(
            graphe,
            depart,
            arrivee,
        )
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []

    etapes = []

    for origine, cible in zip(
        noeuds,
        noeuds[1:],
        strict=False,
    ):
        relations = graphe.get_edge_data(
            origine,
            cible,
            default={},
        )

        for donnees in relations.values():
            etapes.append({
                "depart": origine,
                "arrivee": cible,
                "type_relation": donnees.get("type"),
                "attributs_relation": dict(donnees),
            })

    return etapes
