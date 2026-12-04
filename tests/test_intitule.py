"""Lire les substances dans l'intitule d'un document.

Les cas viennent du corpus : ce sont de vrais intitules, recopies tels quels.
"""

import pytest

from pharmeazor.normalize.intitule import (
    SENTINELLE_NON_NOMMEE,
    bases_du_passage,
    est_une_association,
    sans_accents,
    substances_de_l_intitule,
)

VOCABULAIRE = frozenset({
    "PARACETAMOL",
    "CLOPIDOGREL",
    "ACIDE ACETYLSALICYLIQUE",
    "AMLODIPINE",
    "VALSARTAN",
    "AMOXICILLINE",
    "ACIDE CLAVULANIQUE",
    "PSEUDOEPHEDRINE",
    "DOXYLAMINE",
    "ACIDE",
})


class TestSansAccents:
    def test_majuscules_et_accents_retires(self):
        assert sans_accents("Acide acétylsalicylique") == "ACIDE ACETYLSALICYLIQUE"

    def test_rien_ou_none(self):
        assert sans_accents(None) == ""
        assert sans_accents("") == ""


class TestSubstancesDeLIntitule:
    def test_une_substance_sans_la_marque_ni_le_dosage(self):
        assert substances_de_l_intitule(
            "ACIDE ACETYLSALICYLIQUE BIOGARAN 75 mg, comprimé gastro-résistant",
            VOCABULAIRE,
        ) == ("ACIDE ACETYLSALICYLIQUE",)

    def test_une_association_rend_ses_deux_substances(self):
        assert substances_de_l_intitule(
            "CLOPIDOGREL/ACIDE ACETYLSALICYLIQUE ZENTIVA 75 mg/75mg, comprimé",
            VOCABULAIRE,
        ) == ("ACIDE ACETYLSALICYLIQUE", "CLOPIDOGREL")

    def test_le_nom_le_plus_long_gagne(self):
        """<< ACIDE >> est dans le vocabulaire, mais ne doit pas couper l'autre."""
        trouves = substances_de_l_intitule(
            "ACIDE ACETYLSALICYLIQUE BIOGARAN 100 mg", VOCABULAIRE
        )
        assert trouves == ("ACIDE ACETYLSALICYLIQUE",)
        assert "ACIDE" not in trouves

    def test_l_accent_du_document_ne_gene_pas(self):
        assert substances_de_l_intitule(
            "ACIDE ACÉTYLSALICYLIQUE EG LABO CONSEIL 500 mg", VOCABULAIRE
        ) == ("ACIDE ACETYLSALICYLIQUE",)

    def test_un_intitule_de_marque_seule_ne_rend_rien(self):
        assert substances_de_l_intitule(
            "AUGMENTIN 500 mg/62,5 mg, comprimé pelliculé", VOCABULAIRE
        ) == ()


class TestEstUneAssociation:
    @pytest.mark.parametrize("intitule", [
        "CLOPIDOGREL/ACIDE ACETYLSALICYLIQUE ZENTIVA 75 mg/75mg, comprimé",
        "AUGMENTIN 500 mg/62,5 mg, comprimé pelliculé",
        "AUGMENTIN 1 g/125 mg, poudre pour suspension buvable",
        "PARACETAMOL/CAFEINE/CODEINE ARROW 400 mg/50 mg/20 mg",
        "AMOXICILLINE/ACIDE CLAVULANIQUE EG LABO-LABORATOIRES",
    ])
    def test_reconnait_les_associations(self, intitule):
        assert est_une_association(intitule) is True

    @pytest.mark.parametrize("intitule", [
        "ACIDE ACETYLSALICYLIQUE BIOGARAN 75 mg, comprimé gastro-résistant",
        "PARACETAMOL ARROW 500 mg, comprimé",
    ])
    def test_un_produit_simple_n_en_est_pas_une(self, intitule):
        assert est_une_association(intitule) is False

    def test_la_forme_galenique_ne_fait_pas_une_association(self):
        """<< poudre et solvant >> contient << et >>, mais en minuscules.

        Mesure du 04/12/2026 : chercher << ET >> dans tout l'intitule comptait
        9 663 passages comme associations, soit 17 % du corpus francais, a cause
        des formes galeniques. On ne lit donc que la partie en capitales.
        """
        assert est_une_association(
            "CEFTRIAXONE ARROW 1 g, poudre et solvant pour solution injectable"
        ) is False

    def test_la_virgule_entre_deux_substances_en_est_une(self):
        """La virgule separe tantot des substances, tantot la forme galenique.

        Mesure du 04/12/2026 : s'arreter a la premiere virgule coupait
        << DOLIRHUMEPRO PARACETAMOL, PSEUDOEPHEDRINE ET DOXYLAMINE >> apres
        PARACETAMOL, et ses 63 passages repondaient alors a une question sur le
        paracetamol seul -- avec des contre-indications de pseudoephedrine. La
        casse separe les deux cas : les substances sont en capitales, la forme
        galenique ne l'est pas.
        """
        intitule = "DOLIRHUMEPRO PARACETAMOL, PSEUDOEPHEDRINE ET DOXYLAMINE, comprime"
        assert est_une_association(intitule) is True
        assert bases_du_passage(intitule, "PARACETAMOL", VOCABULAIRE) == [
            "DOXYLAMINE", "PARACETAMOL", "PSEUDOEPHEDRINE",
        ]


class TestBasesDuPassage:
    def test_l_intitule_passe_devant_le_dossier_de_collecte(self):
        """Le dossier disait paracetamol ; le document dit trois substances."""
        bases = bases_du_passage(
            "CLOPIDOGREL/ACIDE ACETYLSALICYLIQUE ZENTIVA 75 mg/75mg",
            "ACIDE ACETYLSALICYLIQUE",
            VOCABULAIRE,
        )
        assert bases == ["ACIDE ACETYLSALICYLIQUE", "CLOPIDOGREL"]
        assert SENTINELLE_NON_NOMMEE not in bases

    def test_une_association_mal_nommee_recoit_la_sentinelle(self):
        """AUGMENTIN ne nomme rien, mais son dosage compose trahit l'association.

        Sans la sentinelle, le repli << AMOXICILLINE >> ferait rendre ce passage
        a une question sur l'amoxicilline seule, alors que le produit contient
        aussi de l'acide clavulanique.
        """
        bases = bases_du_passage(
            "AUGMENTIN 500 mg/62,5 mg, comprimé pelliculé",
            "AMOXICILLINE",
            VOCABULAIRE,
        )
        assert bases == ["AMOXICILLINE", SENTINELLE_NON_NOMMEE]

    def test_un_produit_simple_garde_son_repli(self):
        assert bases_du_passage(
            "DAFALGAN 500 mg, comprimé", "PARACETAMOL", VOCABULAIRE
        ) == ["PARACETAMOL"]

    def test_la_sentinelle_empeche_le_filtre_de_prendre_le_passage(self):
        """C'est tout l'interet : le filtre exige un sous-ensemble."""
        from pharmeazor.answer.pipeline import _concerne

        passage = {"dci_bases": bases_du_passage(
            "AUGMENTIN 500 mg/62,5 mg", "AMOXICILLINE", VOCABULAIRE
        )}
        assert _concerne(passage, [], ["AMOXICILLINE"]) is False
        assert _concerne(
            passage, [], ["AMOXICILLINE", SENTINELLE_NON_NOMMEE]
        ) is True

    def test_une_marque_devant_la_substance_annonce_une_association(self):
        """<< DAFALGAN CODEINE >> : ni separateur, ni dosage compose.

        Mais DAFALGAN est une marque, et le produit contient du paracetamol que
        l'intitule ne nomme pas. Sans la sentinelle, ses 147 passages
        repondraient a une question sur la codeine seule.
        """
        bases = bases_du_passage(
            "DAFALGAN CODEINE, comprimé pelliculé", None, VOCABULAIRE | {"CODEINE"}
        )
        assert bases == ["CODEINE", SENTINELLE_NON_NOMMEE]

    def test_la_substance_en_tete_ne_declenche_pas_la_regle(self):
        """Sinon tout produit generique deviendrait une association."""
        assert bases_du_passage(
            "PARACETAMOL ARROW 500 mg, comprimé", None, VOCABULAIRE
        ) == ["PARACETAMOL"]
        assert bases_du_passage(
            "ACIDE ACÉTYLSALICYLIQUE EG LABO CONSEIL 500 mg", None, VOCABULAIRE
        ) == ["ACIDE ACETYLSALICYLIQUE"]

    def test_sans_intitule_ni_repli_on_ne_rend_rien(self):
        assert bases_du_passage("", None, VOCABULAIRE) == []
