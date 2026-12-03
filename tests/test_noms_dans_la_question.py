"""Le nom que la question ecrit en clair ne doit pas se perdre.

Mesure du 03/12/2026, sur le vrai modele. Sur << Which drug interactions are
mentioned for DOLIPRANE 2.4% ? >>, le modele qui lit la question a rendu une
liste de medicaments VIDE. La question nomme pourtant le produit, et les
quatre autres questions sur le meme produit etaient bien lues.

Ce qui suit est silencieux, et c'est le plus grave : sans identifiant resolu,

    - `retrieve()` ne filtre plus sur le produit ;
    - il ne complete plus la rubrique demandee (`if rubrique and drug_ids`) ;
    - sa profondeur tombe de 200 a 15 resultats.

La question avait l'air traitee. Les cinq passages rendus etaient trois
fragments de frequence d'effets indesirables venus de notices francaises
d'autres marques, une indication, et une equivalence -- aucune interaction.
Le modele a repondu, a juste titre, n'avoir rien trouve.

Le catalogue algerien, lui, ecrit ces noms : 606 noms de marque et de
substance. Les y chercher est une lecture du referentiel du projet, et non un
ajustement de l'adaptateur de mots-cles sur les questions du jeu de test --
aucune requete n'est reecrite, aucun mot n'est ajoute a la recherche. Le
secours ne sert que quand le modele n'a rien rendu.

Mesure sur les 19 questions : une marque trouvee pour les 17 qui nomment un
produit, rien pour les deux qui demandent un conseil personnel. 0,4 s pour
les 19.
"""

import pytest

from pharmeazor.registry import LONGUEUR_NOM_CHERCHE, noms_dans, resolve_drug_ids


class TestNomsDans:
    @pytest.mark.parametrize(
        "question, attendu",
        [
            ("Which drug interactions are mentioned for DOLIPRANE 2.4%?", "doliprane"),
            ("What are the therapeutic indications of BIOPAMOX 1 g?", "biopamox"),
            ("What adverse effects are reported for MIBRAL 5 mg?", "mibral"),
            ("Quelles sont les contre-indications du doliprane ?", "doliprane"),
        ],
    )
    def test_le_nom_est_trouve(self, question, attendu):
        assert attendu in noms_dans(question)

    def test_le_cas_reel_du_03_12_2026(self):
        """Le nom trouve doit se resoudre en identifiants, sinon il ne sert a rien."""
        noms = noms_dans("Which drug interactions are mentioned for DOLIPRANE 2.4%?")
        assert noms
        assert resolve_drug_ids(noms[0])

    @pytest.mark.parametrize(
        "question",
        [
            "Which antibiotic should a particular patient take instead?",
            "Which antihypertensive is best for a specific patient?",
        ],
    )
    def test_une_question_sans_produit_ne_rend_rien(self, question):
        assert noms_dans(question) == []

    def test_un_nom_dans_un_mot_plus_long_n_est_pas_trouve(self):
        assert "mibral" not in noms_dans("Le mibralisateur n'existe pas.")

    def test_le_nom_precis_vient_avant_le_nom_large(self):
        """<< PARACETAMOL DBF >> ne doit pas etre reduit a << PARACETAMOL >>."""
        noms = noms_dans("Quelles sont les indications du PARACETAMOL DBF ?")
        assert noms == ["paracetamol dbf"]

    def test_un_texte_vide_ne_rend_rien(self):
        assert noms_dans("") == []
        assert noms_dans(None) == []

    def test_aucun_nom_trop_court_n_est_cherche(self):
        from pharmeazor.registry import _noms_du_catalogue

        assert all(len(n) >= LONGUEUR_NOM_CHERCHE for n in _noms_du_catalogue())
