"""Ce que le catalogue doit avoir mis dans le graphe, et ce qu'il ne doit pas.

Les tests a lignes inventees disent la regle ; les derniers, qui lisent les
vraies tables, disent le compte. Les deux sont utiles : la regle protege les
autres fiches de la journee, le compte protege contre une table qui maigrit
sans que personne le voie.
"""

import pytest

from pharmeazor.graphe.noeuds import (
    peupler,
    peupler_classes_atc,
    peupler_equivalences,
    peupler_produits,
)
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
    compter,
    graphe_vide,
)
from pharmeazor.schemas import Authority


def produit(drug_id="DZ-0001", **ecarts):
    """Une ligne de ``drugs_40molecules.csv``, avec toutes ses colonnes."""
    ligne = {
        "drug_id": drug_id,
        "therapeutic_class": "ains",
        "inn": "PARACETAMOL",
        "brand_name": "DOLIPRANE",
        "code": "03 A 001",
        "registration_no": "003/03 A 001/97/20",
        "form": "COMPRIME",
        "strength_raw": "500MG",
        "packaging_raw": "B/20",
        "list_class": "LISTE I",
        "lab_name": "GROUPE SAIDAL",
        "lab_country": "ALGERIE",
        "date_initial": "2020-08-13",
        "date_final": "2020-08-13",
        "type_code": "GE",
        "status": "F",
        "stability": "36 MOIS",
        "source_version": "2026-08",
        "source_sheet": "nomenclature",
    }
    return ligne | ecarts


def enrichissement(registration_no="003/03 A 001/97/20", code_atc="N02BE01 - paracetamol"):
    return {
        "registration_no": registration_no,
        "brand_name": "DOLIPRANE",
        "code_atc": code_atc,
        "origine_fabrication": "Fabrique en Algerie",
        "voie_administration": "Voie orale",
        "criticite": "",
        "rcp_officiel_url": "",
        "nb_generiques_annonces": "10",
        "nb_interactions": "16",
        "source": "dzair_pharma",
        "autorite": "professionnelle (rang 1)",
        "url": "https://www.dzair-pharma.net/medicament/enregistrement/1/doliprane",
    }


def equivalent(drug_id="DZ-0001", group_id="EQ-0001", **ecarts):
    ligne = {
        "group_id": group_id,
        "inn": "PARACETAMOL",
        "strength": "500mg",
        "form_family": "COMPRIME",
        "group_size": "17",
        "differences_dans_le_groupe": "gastro-resistance",
        "drug_id": drug_id,
        "brand_name": "DOLIPRANE",
        "inn_produit": "PARACETAMOL",
        "sel_produit": "",
        "form": "COMPRIME",
        "packaging": "B/20",
        "lab_name": "GROUPE SAIDAL",
        "registration_no": "003/03 A 001/97/20",
        "status": "F",
    }
    return ligne | ecarts


class TestLesProduits:
    def test_un_produit_devient_un_noeud_avec_ce_que_le_registre_en_dit(self):
        graphe = peupler_produits(lignes=[produit()])
        noeud = graphe.nodes[cle(MEDICAMENT, "DZ-0001")]
        assert noeud["marque"] == "DOLIPRANE"
        assert noeud["dosage"] == "500MG"
        assert noeud["no_enregistrement"] == "003/03 A 001/97/20"

    def test_le_code_de_statut_est_recopie_jamais_traduit(self):
        """Sa legende n'est publiee nulle part : le traduire serait inventer."""
        graphe = peupler_produits(lignes=[produit(status="I")])
        assert graphe.nodes[cle(MEDICAMENT, "DZ-0001")]["code_statut"] == "I"

    def test_le_produit_est_relie_a_sa_substance_et_a_son_laboratoire(self):
        graphe = peupler_produits(lignes=[produit()])
        medicament = cle(MEDICAMENT, "DZ-0001")
        assert graphe.number_of_edges(medicament, cle(SUBSTANCE, "PARACETAMOL")) == 1
        assert graphe.number_of_edges(medicament, cle(LABORATOIRE, "GROUPE SAIDAL")) == 1
        assert compter(graphe) == {
            MEDICAMENT: 1,
            SUBSTANCE: 1,
            LABORATOIRE: 1,
            CONTIENT: 1,
            FABRIQUE_PAR: 1,
        }

    def test_deux_marques_de_la_meme_molecule_partagent_un_seul_noeud(self):
        """C'est ce partage qui fait du graphe autre chose qu'une table."""
        graphe = peupler_produits(
            lignes=[produit("DZ-0001"), produit("DZ-0002", brand_name="DOLEX")]
        )
        assert compter(graphe)[SUBSTANCE] == 1
        assert graphe.in_degree(cle(SUBSTANCE, "PARACETAMOL")) == 2

    def test_la_provenance_de_la_nomenclature_est_portee_par_chaque_arete(self):
        graphe = peupler_produits(lignes=[produit()])
        _, _, donnees = next(iter(graphe.edges(data=True)))
        assert donnees["source"] == "nomenclature"
        assert donnees["autorite"] is Authority.NOMENCLATURE


class TestLePaysDeLaProvenance:
    def test_un_produit_fabrique_en_france_garde_une_provenance_algerienne(self):
        """``pays`` dit qui affirme le fait, pas ou est l'usine.

        Le confondre ferait passer le registre algerien pour une source
        francaise sur 37 produits du catalogue.
        """
        graphe = peupler_produits(lignes=[produit(lab_name="SANOFI", lab_country="FRANCE")])
        _, _, donnees = next(
            iter(graphe.out_edges(cle(MEDICAMENT, "DZ-0001"), data=True))
        )
        assert donnees["pays"] == "DZ"
        arete = graphe[cle(MEDICAMENT, "DZ-0001")][cle(LABORATOIRE, "SANOFI")][0]
        assert arete["pays_fabricant"] == "FRANCE"

    def test_un_laboratoire_qui_declare_deux_pays_les_garde_tous_les_deux(self):
        """DAR AL DAWA, HIKMA, TABUK et AT PHARMA sont dans ce cas.

        Ecrire un seul pays sur le noeud laissait gagner la derniere ligne lue.
        """
        graphe = peupler_produits(
            lignes=[
                produit("DZ-0001", lab_name="DAR AL DAWA", lab_country="ALGERIE"),
                produit("DZ-0002", lab_name="DAR AL DAWA", lab_country="JORDANIE"),
            ]
        )
        noeud = graphe.nodes[cle(LABORATOIRE, "DAR AL DAWA")]
        assert noeud["pays_declares"] == ("ALGERIE", "JORDANIE")
        assert compter(graphe)[LABORATOIRE] == 1


class TestLesClassesAtc:
    def test_la_classe_est_rattachee_a_la_substance_pas_a_la_marque(self):
        graphe = peupler_produits(lignes=[produit()])
        peupler_classes_atc(graphe, lignes=[enrichissement()])
        assert graphe.number_of_edges(
            cle(SUBSTANCE, "PARACETAMOL"), cle(CLASSE_ATC, "N02BE01")
        ) == 1
        assert graphe.out_degree(cle(MEDICAMENT, "DZ-0001")) == 2, "CONTIENT + FABRIQUE_PAR"

    def test_le_code_est_lu_en_tete_et_le_libelle_entier_est_garde(self):
        graphe = peupler_produits(lignes=[produit()])
        peupler_classes_atc(graphe, lignes=[enrichissement()])
        noeud = graphe.nodes[cle(CLASSE_ATC, "N02BE01")]
        assert noeud["identifiant"] == "N02BE01"
        assert noeud["libelle"] == "N02BE01 - paracetamol"

    def test_deux_produits_de_la_meme_substance_ne_doublent_pas_l_arete(self):
        """La table donne la classe par produit ; le graphe la dit une fois."""
        graphe = peupler_produits(
            lignes=[produit("DZ-0001"), produit("DZ-0002", registration_no="AUTRE")]
        )
        peupler_classes_atc(
            graphe, lignes=[enrichissement(), enrichissement(registration_no="AUTRE")]
        )
        assert compter(graphe)[APPARTIENT_A] == 1

    def test_une_substance_sans_classe_n_en_recoit_pas_une_inventee(self):
        """8 substances du catalogue sont dans ce cas : dzair ne couvre pas tout."""
        graphe = peupler_produits(lignes=[produit()])
        peupler_classes_atc(graphe, lignes=[enrichissement(code_atc="")])
        assert APPARTIENT_A not in compter(graphe)
        assert CLASSE_ATC not in compter(graphe)

    def test_un_code_illisible_arrete_tout_au_lieu_d_etre_saute(self):
        """Un format qui change doit se voir, pas se traduire par un trou."""
        graphe = peupler_produits(lignes=[produit()])
        with pytest.raises(ValueError, match="code ATC illisible"):
            peupler_classes_atc(graphe, lignes=[enrichissement(code_atc="paracetamol")])

    def test_un_enregistrement_absent_du_graphe_est_ignore(self):
        graphe = peupler_produits(lignes=[produit()])
        peupler_classes_atc(graphe, lignes=[enrichissement(registration_no="INCONNU")])
        assert APPARTIENT_A not in compter(graphe)


class TestLesGroupesDEquivalence:
    def test_le_groupe_est_un_noeud_et_le_produit_en_est_membre(self):
        graphe = peupler_produits(lignes=[produit()])
        peupler_equivalences(graphe, lignes=[equivalent()])
        assert graphe.number_of_edges(
            cle(MEDICAMENT, "DZ-0001"), cle(GROUPE_EQUIVALENCE, "EQ-0001")
        ) == 1

    def test_ce_qui_n_est_pas_homogene_dans_le_groupe_est_conserve(self):
        """Un pharmacien arbitre sur la difference nommee, pas sur un avertissement."""
        graphe = peupler_produits(lignes=[produit()])
        peupler_equivalences(graphe, lignes=[equivalent()])
        noeud = graphe.nodes[cle(GROUPE_EQUIVALENCE, "EQ-0001")]
        assert noeud["differences"] == "gastro-resistance"
        assert noeud["taille"] == 17

    def test_deux_produits_du_meme_groupe_ne_creent_qu_un_groupe(self):
        graphe = peupler_produits(lignes=[produit("DZ-0001"), produit("DZ-0002")])
        peupler_equivalences(
            graphe, lignes=[equivalent("DZ-0001"), equivalent("DZ-0002")]
        )
        assert compter(graphe)[GROUPE_EQUIVALENCE] == 1
        assert compter(graphe)[MEMBRE_DE] == 2


class TestLOrdreDesAppels:
    def test_peupler_les_groupes_avant_les_produits_est_refuse(self):
        """``ontologie`` refuse l'arete plutot que d'inventer le produit."""
        with pytest.raises(ValueError, match="noeud inconnu"):
            peupler_equivalences(graphe_vide(), lignes=[equivalent()])


@pytest.fixture(scope="module")
def graphe_reel():
    """Le graphe construit sur les vraies tables, une seule fois."""
    return peupler()


class TestLaRecetteSurLesVraiesTables:
    def test_les_comptes_annonces_a_l_equipe_sont_tenus(self, graphe_reel):
        assert compter(graphe_reel) == {
            MEDICAMENT: 863,
            SUBSTANCE: 107,
            LABORATOIRE: 120,
            CLASSE_ATC: 35,
            GROUPE_EQUIVALENCE: 149,
            CONTIENT: 863,
            FABRIQUE_PAR: 863,
            APPARTIENT_A: 99,
            MEMBRE_DE: 764,
        }

    def test_chaque_arete_du_graphe_porte_sa_provenance(self, graphe_reel):
        """2 589 aretes : la verifier a la main n'est pas une option."""
        muettes = [
            (depuis, vers, donnees["type"])
            for depuis, vers, donnees in graphe_reel.edges(data=True)
            if not donnees.get("source") or donnees.get("pays") != "DZ"
        ]
        assert muettes == []

    def test_aucun_produit_ne_reste_sans_substance(self, graphe_reel):
        """Sans cette arete, une question sur la marque n'atteint pas la molecule."""
        orphelins = [
            nom
            for nom, donnees in graphe_reel.nodes(data=True)
            if donnees["type"] == MEDICAMENT
            and not any(
                attributs["type"] == CONTIENT
                for _, _, attributs in graphe_reel.out_edges(nom, data=True)
            )
        ]
        assert orphelins == []

    def test_les_quatre_laboratoires_a_deux_pays_sont_bien_tous_les_deux(self, graphe_reel):
        noeud = graphe_reel.nodes[cle(LABORATOIRE, "DAR AL DAWA")]
        assert noeud["pays_declares"] == ("ALGERIE", "JORDANIE")
