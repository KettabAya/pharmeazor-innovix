"""Un marqueur de citation n'est pas une dose.

Premier vrai appel au modele, 03/12/2026, sur << What are the
contraindications of DOLIPRANE? >>. Le modele a rendu une reponse juste et
citee :

    - Hypersensibilite a la substance active (paracetamol) [1]
    - Formes severes d'insuffisance hepatique [1]
    - Hepatite aigue [1]

`check_numbers` l'a BLOQUEE : << 0/1 verifies -- BLOQUE : 1 introuvable >>.

Le seul << chiffre >> de cette reponse est le 1 du marqueur [1]. Le motif du
garde accepte un nombre nu, sans unite, et le prompt du systeme reclame lui-
meme ces marqueurs : << Cite [n] for each fact >>. Le systeme bloquait donc
ses propres bonnes reponses a cause de sa propre convention de citation --
et toute reponse citee sans autre chiffre tombait de la meme facon.

Les marqueurs sont retires de la reponse AVANT le controle. Rien d'autre ne
l'est : un vrai chiffre reste verifie, et une reference de rubrique comme
<< [voir rubrique 4.4] >> ne ressemble pas a un marqueur.
"""

import pytest

from pharmeazor.answer.checks import Verdict, check_numbers, sans_marqueurs_de_citation
from pharmeazor.answer.pipeline import _make_citations


def _citations(*textes):
    return _make_citations(
        [
            {"passage_id": str(i), "text": t, "country": "DZ", "authority": "4"}
            for i, t in enumerate(textes, 1)
        ]
    )


class TestSansMarqueursDeCitation:
    @pytest.mark.parametrize(
        "avant, apres",
        [
            ("Contre-indique [1].", "Contre-indique ."),
            ("Deux sources [1][2].", "Deux sources ."),
            ("Une liste [1, 2].", "Une liste ."),
            ("Avec des espaces [ 3 ].", "Avec des espaces ."),
            # La forme que le modele rend reellement, mesuree le 03/12/2026.
            ("Tres rare【2】.", "Tres rare ."),
            ("Bronchospasme【2】【3】.", "Bronchospasme ."),
            ("Reactions allergiques【1†L1-L4】.", "Reactions allergiques ."),
            ("Vasculite 【1†L4-L6】.", "Vasculite ."),
        ],
    )
    def test_le_marqueur_disparait(self, avant, apres):
        assert " ".join(sans_marqueurs_de_citation(avant).split()) == " ".join(apres.split())

    @pytest.mark.parametrize(
        "texte",
        [
            "La dose est de 500 mg [1].",
            "Voir [rubrique 4.4] pour le detail.",
            "Un intervalle de 4,4 a 6,1 g.",
        ],
    )
    def test_un_vrai_chiffre_reste(self, texte):
        garde = sans_marqueurs_de_citation(texte)
        for chiffre in ("500", "4.4", "4,4", "6,1"):
            if chiffre in texte:
                assert chiffre in garde

    def test_un_texte_sans_marqueur_ne_bouge_pas(self):
        texte = "Une phrase ordinaire."
        assert sans_marqueurs_de_citation(texte) == texte


class TestCheckNumbers:
    def test_une_reponse_citee_sans_chiffre_n_est_plus_bloquee(self):
        """Le cas reel du 03/12/2026."""
        resultat = check_numbers(
            "- Hypersensibilite a la substance active (paracetamol) [1]\n"
            "- Formes severes d'insuffisance hepatique [1]",
            _citations("Hypersensibilite a la substance active. Insuffisance hepatique."),
        )
        assert resultat.verdict is Verdict.PASS

    def test_un_chiffre_invente_est_toujours_bloque(self):
        # Le garde garde son travail : seuls les marqueurs sont retires.
        resultat = check_numbers(
            "La posologie est de 999 mg [1].",
            _citations("La posologie est de 500 mg par prise."),
        )
        assert resultat.verdict is Verdict.BLOCK

    def test_un_chiffre_present_dans_le_passage_passe(self):
        resultat = check_numbers(
            "La posologie est de 500 mg [1].",
            _citations("La posologie est de 500 mg par prise."),
        )
        assert resultat.verdict is Verdict.PASS

    def test_la_forme_de_citation_du_modele_ne_bloque_plus(self):
        """Le cas reel du 03/12/2026, sur les effets du BIOPAMOX.

        La reponse etait juste, longue et entierement citee -- a la facon du
        modele, en crochets pleine largeur avec intervalle de lignes. Le garde
        a releve huit << introuvables >> : 1 g, 1, 4, 6, 7, 12 jours, 2, 3.
        Six d'entre eux etaient les numeros de ces marqueurs.
        """
        resultat = check_numbers(
            "- Reactions allergiques tres rares【1†L1-L4】.\n"
            "- Vasculite des vaisseaux sanguins【1†L4-L6】.\n"
            "- Erytheme polymorphe【2†L4-L7】.",
            _citations(
                "Reactions allergiques tres rares. Vasculite des vaisseaux sanguins.",
                "Erytheme polymorphe : plaques rougeatres.",
            ),
        )
        assert resultat.verdict is Verdict.PASS
