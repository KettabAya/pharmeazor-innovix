"""Le dosage colle au nom du produit n'est pas une affirmation chiffree.

Mesure du 03/12/2026, sur le vrai modele. Sur << Which drug interactions are
mentioned for BIOPAMOX 1 g ? >>, le modele a rendu une reponse juste, courte
et entierement citee :

    Les seules interactions mentionnees specifiquement pour BIOPAMOX 1 g
    concernent le methotrexate : association deconseillee, risque
    d'augmentation de la toxicite hematologique [5][6][7].

Le garde des chiffres l'a BLOQUEE sur un seul introuvable : << 1 g >>.

Ce << 1 g >> ne sort pas des passages, et ce n'est pas une posologie : c'est
la designation du produit, telle que la question l'ecrit. Le meme defaut
bloquait << Doliprane 2,4 % >> sur trois autres questions.

Le garde ne lache le nombre que si DEUX conditions tiennent : il est colle a
un nom de marque resolu par le catalogue algerien, ET la question elle-meme
le porte. La seconde interdit de cacher une dose inventee -- une dose que le
modele invente n'est pas dans la question.
"""

import pytest

from pharmeazor.answer.checks import Verdict, check_numbers, sans_le_dosage_du_nom
from pharmeazor.answer.pipeline import _make_citations


def _citations(*textes):
    return _make_citations(
        [
            {"passage_id": str(i), "text": t, "country": "DZ", "authority": "4"}
            for i, t in enumerate(textes, 1)
        ]
    )


class TestSansLeDosageDuNom:
    @pytest.mark.parametrize(
        "reponse, question, attendu",
        [
            ("BIOPAMOX 1 g contient de l'amoxicilline.", "BIOPAMOX 1 g ?", "BIOPAMOX"),
            ("Le Doliprane 2,4 % est un paracetamol.", "DOLIPRANE 2.4% ?", "Doliprane"),
            ("DOLIPRANE 2.4% en suspension.", "DOLIPRANE 2.4% ?", "DOLIPRANE"),
            ("Le **BIOPAMOX 1 g** est un antibiotique.", "BIOPAMOX 1 g ?", "BIOPAMOX"),
        ],
    )
    def test_le_dosage_du_nom_disparait(self, reponse, question, attendu):
        propre = sans_le_dosage_du_nom(reponse, ["BIOPAMOX", "DOLIPRANE"], question)
        assert attendu in propre
        assert "1 g" not in propre and "2,4" not in propre and "2.4" not in propre

    def test_un_nombre_que_la_question_ne_porte_pas_reste(self):
        """La condition qui empeche de cacher une dose inventee."""
        propre = sans_le_dosage_du_nom(
            "Le DOLIPRANE 999 mg est dangereux.", ["DOLIPRANE"], "DOLIPRANE 2.4% ?"
        )
        assert "999" in propre

    def test_une_posologie_loin_du_nom_reste(self):
        propre = sans_le_dosage_du_nom(
            "Prendre 500 mg toutes les 6 heures.", ["DOLIPRANE"], "DOLIPRANE 500 mg ?"
        )
        assert "500" in propre and "6" in propre

    def test_sans_marque_connue_rien_ne_change(self):
        texte = "Le produit 1 g contient de l'amoxicilline."
        assert sans_le_dosage_du_nom(texte, [], "un produit 1 g ?") == texte

    def test_une_marque_vide_est_ignoree(self):
        texte = "BIOPAMOX 1 g."
        assert sans_le_dosage_du_nom(texte, ["", "   "], "BIOPAMOX 1 g ?") == texte


class TestCheckNumbers:
    def test_le_cas_reel_du_biopamox_ne_bloque_plus(self):
        resultat = check_numbers(
            "Les seules interactions mentionnees pour **BIOPAMOX 1 g** concernent "
            "le methotrexate : association deconseillee [5][6][7].",
            _citations(
                "Amoxicilline + methotrexate : association deconseillee. Risque "
                "d'augmentation de la toxicite hematologique du methotrexate."
            ),
            ["BIOPAMOX"],
            "Which drug interactions are mentioned for BIOPAMOX 1 g?",
        )
        assert resultat.verdict is Verdict.PASS

    def test_une_dose_inventee_est_toujours_bloquee(self):
        """Le garde garde son travail : seul le nom du produit est mis de cote."""
        resultat = check_numbers(
            "La posologie du BIOPAMOX 1 g est de 999 mg par prise.",
            _citations("La posologie est de 500 mg par prise."),
            ["BIOPAMOX"],
            "What dosage for BIOPAMOX 1 g?",
        )
        assert resultat.verdict is Verdict.BLOCK

    def test_le_dosage_colle_au_nom_de_la_substance_ne_bloque_plus(self):
        """Le cas reel du 03/12/2026, sur << interactions du MIBRAL 5 mg >>.

        Le modele a ecrit << MIBRAL 5 mg (amlodipine 5 mg) >>. Le premier
        5 mg etait mis de cote, le second non : il est colle au nom de la
        SUBSTANCE, pas a celui de la marque. Une reponse juste, longue et
        entierement citee etait bloquee sur ce seul chiffre.

        La substance est resolue par le catalogue, comme la marque, et le
        5 mg est dans la question. Les deux conditions tiennent.
        """
        resultat = check_numbers(
            "Interactions pour MIBRAL 5 mg (amlodipine 5 mg) : les inhibiteurs "
            "du CYP3A4 augmentent la concentration plasmatique [1].",
            _citations(
                "Les inhibiteurs du CYP3A4 augmentent la concentration "
                "plasmatique d'amlodipine."
            ),
            ["MIBRAL", "AMLODIPINE"],
            "Which drug interactions are mentioned for MIBRAL 5 mg?",
        )
        assert resultat.verdict is Verdict.PASS

    def test_une_dose_absente_de_la_question_reste_bloquee_meme_pres_du_nom(self):
        resultat = check_numbers(
            "L'amlodipine 10 mg est la dose maximale [1].",
            _citations("L'amlodipine est un inhibiteur calcique."),
            ["MIBRAL", "AMLODIPINE"],
            "Which drug interactions are mentioned for MIBRAL 5 mg?",
        )
        assert resultat.verdict is Verdict.BLOCK

    def test_sans_marque_le_garde_se_comporte_comme_avant(self):
        resultat = check_numbers(
            "La dose est de 999 mg.", _citations("La dose est de 500 mg.")
        )
        assert resultat.verdict is Verdict.BLOCK
