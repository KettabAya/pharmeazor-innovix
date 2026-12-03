"""Le contrat que les quatre modules de peuplement appellent.

Chaque test ici est une promesse faite aux autres fiches de la journee : si
l'une d'elles oublie la provenance d'une arete, ou nomme une molecule
autrement que sa voisine, elle l'apprend dans son propre test, pas dans une
reponse du modele trois heures plus tard.
"""

import networkx as nx
import pytest

from pharmeazor.graphe.ontologie import (
    CONTIENT,
    INTERAGIT_AVEC,
    MEDICAMENT,
    SUBSTANCE,
    TYPES_D_ARETES,
    TYPES_DE_NOEUDS,
    ProvenanceManquante,
    ajouter_arete,
    ajouter_noeud,
    cle,
    compter,
    graphe_vide,
)
from pharmeazor.schemas import Authority

DOLIPRANE = cle(MEDICAMENT, "DZ-0024")
PARACETAMOL = cle(SUBSTANCE, "PARACETAMOL")
ASPIRINE = cle(SUBSTANCE, "ACIDE ACETYLSALICYLIQUE")

PROVENANCE = {
    "source": "nomenclature",
    "autorite": Authority.NOMENCLATURE,
    "pays": "DZ",
}


@pytest.fixture
def graphe():
    """Un medicament, sa substance, et une autre substance pour les interactions."""
    g = graphe_vide()
    ajouter_noeud(g, MEDICAMENT, "DZ-0024", brand_name="DOLIPRANE", form="COMPRIME")
    ajouter_noeud(g, SUBSTANCE, "PARACETAMOL")
    ajouter_noeud(g, SUBSTANCE, "ACIDE ACETYLSALICYLIQUE")
    return g


class TestLesTypes:
    def test_les_six_types_de_noeuds_sont_annonces(self):
        assert len(TYPES_DE_NOEUDS) == 6
        assert len(set(TYPES_DE_NOEUDS)) == 6

    def test_les_six_types_d_aretes_sont_annonces(self):
        assert len(TYPES_D_ARETES) == 6
        assert len(set(TYPES_D_ARETES)) == 6

    def test_un_type_de_noeud_invente_est_refuse(self):
        with pytest.raises(ValueError, match="type de noeud inconnu"):
            ajouter_noeud(graphe_vide(), "Molecule", "PARACETAMOL")

    def test_un_type_d_arete_invente_est_refuse(self, graphe):
        with pytest.raises(ValueError, match="type d'arete inconnu"):
            ajouter_arete(graphe, "SOIGNE", DOLIPRANE, PARACETAMOL, **PROVENANCE)


class TestLaProvenanceEstObligatoire:
    @pytest.mark.parametrize("absent", ["source", "autorite", "pays"])
    def test_une_arete_sans_sa_provenance_est_refusee(self, graphe, absent):
        provenance = dict(PROVENANCE) | {absent: "" if absent != "autorite" else None}
        with pytest.raises(ProvenanceManquante):
            ajouter_arete(graphe, CONTIENT, DOLIPRANE, PARACETAMOL, **provenance)

    def test_le_message_dit_ce_qui_manque(self, graphe):
        """En peuplant 1 510 aretes, savoir laquelle manquait vaut mieux qu'un echec nu."""
        with pytest.raises(ProvenanceManquante, match="il manque pays"):
            ajouter_arete(
                graphe,
                CONTIENT,
                DOLIPRANE,
                PARACETAMOL,
                source="nomenclature",
                autorite=Authority.NOMENCLATURE,
                pays="   ",
            )

    def test_avec_sa_provenance_l_arete_entre(self, graphe):
        ajouter_arete(
            graphe,
            CONTIENT,
            DOLIPRANE,
            PARACETAMOL,
            source="nomenclature",
            autorite=Authority.NOMENCLATURE,
            pays="dz",
            strength="500MG",
        )
        _, _, donnees = next(iter(graphe.edges(data=True)))
        assert donnees["type"] == CONTIENT
        assert donnees["pays"] == "DZ", "le pays est normalise en majuscules"
        assert donnees["autorite"] is Authority.NOMENCLATURE
        assert donnees["strength"] == "500MG", "les attributs libres sont conserves"

    def test_un_rang_donne_en_entier_devient_une_autorite(self, graphe):
        ajouter_arete(
            graphe, CONTIENT, DOLIPRANE, PARACETAMOL, source="nomenclature", autorite=3, pays="DZ"
        )
        _, _, donnees = next(iter(graphe.edges(data=True)))
        assert donnees["autorite"] is Authority.NOMENCLATURE


class TestLesNoeudsDoiventExister:
    def test_une_arete_vers_un_noeud_absent_est_refusee(self, graphe):
        """Le garde qui attrape un desaccord de nommage entre deux modules.

        Les interactions citent 135 DCI quand le catalogue en compte 107 : si
        un module ecrit "paracetamol" la ou un autre a ecrit "PARACETAMOL", le
        graphe se couperait en deux en silence. Ici il proteste.
        """
        with pytest.raises(ValueError, match="noeud inconnu"):
            ajouter_arete(graphe, CONTIENT, DOLIPRANE, cle(SUBSTANCE, "paracetamol"), **PROVENANCE)

    def test_un_noeud_sans_identifiant_est_refuse(self):
        with pytest.raises(ValueError, match="sans identifiant"):
            ajouter_noeud(graphe_vide(), SUBSTANCE, "   ")


class TestLIdentiteDesNoeuds:
    def test_le_type_fait_partie_de_la_cle(self):
        assert cle(MEDICAMENT, "X") != cle(SUBSTANCE, "X")

    def test_ajouter_deux_fois_le_meme_noeud_ne_le_duplique_pas(self, graphe):
        """Deux modules peuvent rencontrer le meme produit sans le creer deux fois."""
        avant = graphe.number_of_nodes()
        ajouter_noeud(graphe, SUBSTANCE, "PARACETAMOL", atc="N02BE01")
        assert graphe.number_of_nodes() == avant
        assert graphe.nodes[PARACETAMOL]["atc"] == "N02BE01", "le second appel enrichit"


class TestPlusieursAretesEntreDeuxNoeuds:
    def test_deux_interactions_entre_les_memes_substances_sont_gardees(self, graphe):
        """Un graphe simple en perdrait une : deux risques distincts, deux sources."""
        ajouter_arete(
            graphe,
            INTERAGIT_AVEC,
            PARACETAMOL,
            ASPIRINE,
            source="ANSM",
            autorite=Authority.PROFESSIONAL,
            pays="FR",
            niveau=2,
        )
        ajouter_arete(
            graphe,
            INTERAGIT_AVEC,
            PARACETAMOL,
            ASPIRINE,
            source="RCP ANPP",
            autorite=Authority.OFFICIAL,
            pays="DZ",
            niveau=4,
        )
        assert graphe.number_of_edges(PARACETAMOL, ASPIRINE) == 2

    def test_le_graphe_est_oriente(self, graphe):
        ajouter_arete(graphe, CONTIENT, DOLIPRANE, PARACETAMOL, **PROVENANCE)
        assert graphe.number_of_edges(PARACETAMOL, DOLIPRANE) == 0


class TestCompter:
    def test_un_graphe_vide_se_compte_sans_planter(self):
        assert compter(graphe_vide()) == {}

    def test_les_noeuds_et_les_aretes_sont_comptes_par_type(self, graphe):
        ajouter_arete(graphe, CONTIENT, DOLIPRANE, PARACETAMOL, **PROVENANCE)
        assert compter(graphe) == {MEDICAMENT: 1, SUBSTANCE: 2, CONTIENT: 1}


class TestLeGrapheVide:
    def test_c_est_un_multidigraphe(self):
        assert isinstance(graphe_vide(), nx.MultiDiGraph)
