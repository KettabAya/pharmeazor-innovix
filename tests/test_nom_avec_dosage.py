"""Un nom suivi de son dosage designe le meme produit.

Mesure du 03/12/2026 :

    resolve_drug_ids("DOLIPRANE")      -> 7 produits
    resolve_drug_ids("DOLIPRANE 2.4%") -> 0
    resolve_drug_ids("MIBRAL 5 mg")    -> 0
    resolve_drug_ids("BIOPAMOX 1 g")   -> 0

Le `name_index` n'ecrit que la marque nue -- 'doliprane' sept fois, une par
presentation -- et la comparaison est une egalite. Un nom avec son dosage ne
correspond donc a rien.

Ce qui en decoule est pire que la simple absence de reponse. `retrieve()`
filtre sur les identifiants resolus ; sans aucun, il ne filtre plus du tout,
et la profondeur de recherche tombe de 200 a 15 resultats. Le systeme ne
signale rien : il repond moins bien, en silence.

Il tenait jusqu'ici au fait que le modele rend la marque nue -- le cache
porte `{"drugs": ["DOLIPRANE"], "question_type": "dosage"}`. Rien ne le
garantit, et une question posee comme << DOLIPRANE 500 mg >> suffit.

Seule la queue de dosage est retiree, et seulement quand l'egalite a echoue :
un nom qui se resout deja ne change pas de sens.
"""

import pytest

from pharmeazor.registry import resolve_dci, resolve_drug_ids


class TestNomAvecDosage:
    @pytest.mark.parametrize(
        "avec, nu",
        [
            ("DOLIPRANE 2.4%", "DOLIPRANE"),
            ("MIBRAL 5 mg", "MIBRAL"),
            ("BIOPAMOX 1 g", "BIOPAMOX"),
            ("doliprane 500mg", "DOLIPRANE"),
            ("DOLIPRANE 2.4% suspension buvable", "DOLIPRANE"),
        ],
    )
    def test_le_dosage_ne_cache_plus_le_produit(self, avec, nu):
        assert resolve_drug_ids(avec) == resolve_drug_ids(nu)
        assert resolve_drug_ids(avec), f"{avec} ne resout rien"

    def test_la_substance_se_lit_aussi_a_travers_le_dosage(self):
        assert resolve_dci("MIBRAL 5 mg") == resolve_dci("MIBRAL")
        assert resolve_dci("MIBRAL 5 mg")

    def test_un_nom_qui_se_resout_deja_n_est_pas_touche(self):
        # L'egalite reussit : rien n'est retire, le resultat est inchange.
        assert len(resolve_drug_ids("DOLIPRANE")) == 7

    @pytest.mark.parametrize(
        "nom",
        [
            "ACIDE 5-AMINOSALICYLIQUE",  # le chiffre appartient au nom
            "VITAMINE B12",  # pas d'espace avant le chiffre
            "PRODUIT QUI N'EXISTE PAS",
        ],
    )
    def test_un_chiffre_qui_fait_partie_du_nom_ne_le_tronque_pas(self, nom):
        # Aucun de ces noms ne doit etre ramene a un produit par erreur :
        # tronquer « ACIDE 5-... » en « ACIDE » designerait n'importe quoi.
        assert resolve_drug_ids(nom) == []

    def test_un_dosage_seul_ne_designe_aucun_produit(self):
        # Ne rien laisser du nom ne doit pas rendre le catalogue entier.
        assert resolve_drug_ids("500 mg") == []
        assert resolve_drug_ids("2.4%") == []
