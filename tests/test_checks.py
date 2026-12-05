"""The five guards. One test file, so nobody has to look in two places."""

import datetime as _dt

import pytest

from pharmeazor.answer import checks
from pharmeazor.answer.checks import (
    Verdict,
    check_budget,
    check_numbers,
    check_out_of_scope,
    check_patient_context,
    check_sources_algeriennes,
    check_sources_present,
    run_all,
)
from pharmeazor.schemas import Authority, Citation, Passage, Provenance

PASSAGE_TEXTE = (
    "La posologie usuelle est de 500 mg par prise, sans dépasser 3 g par 24 h. "
    "Respecter un intervalle minimal de 4 heures entre les prises."
)


def _citation(quote: str = "500 mg par prise") -> Citation:
    """One real citation, so the guards get the shape they expect."""
    provenance = Provenance(
        source_id="anpp_rcp",
        url="https://rcp.anpp.dz/exemple",
        authority=Authority.OFFICIAL,
        collected_at=_dt.date(2026, 11, 17),
    )
    passage = Passage(
        passage_id="p1",
        doc_id="paracetamol_rcp",
        text=PASSAGE_TEXTE,
        provenance=provenance,
        section="posologie",
    )
    return Citation(passage=passage, quote=quote)


class TestCitation:
    def test_a_quote_that_is_not_in_the_passage_cannot_be_built(self):
        """This is the golden rule, enforced by the schema itself."""
        with pytest.raises(ValueError):
            _citation("la dose est de 10 g")


class TestNumbers:
    def test_right_number_passes(self):
        result = check_numbers("La posologie est de 500 mg par prise.", [_citation()])
        assert result.verdict is Verdict.PASS

    def test_wrong_number_is_blocked(self):
        result = check_numbers("La posologie est de 900 mg par prise.", [_citation()])
        assert result.verdict is Verdict.BLOCK
        assert "900" in result.reason

    def test_spelled_out_dose_is_checked_too(self):
        """ "quatre grammes" must not slip through just because it has no digit."""
        result = check_numbers("Ne pas dépasser quatre grammes par jour.", [_citation()])
        assert result.verdict is Verdict.BLOCK

    def test_counting_words_are_not_doses(self):
        """Blocked a correct answer on 27/11/2026: "entre deux prises" -> "2 prise"."""
        result = check_numbers("Attendre au moins 4 heures entre deux prises.", [_citation()])
        assert result.verdict is Verdict.PASS


class TestSources:
    def test_no_citation_is_blocked(self):
        result = check_sources_present("La posologie est de 500 mg.", [])
        assert result.verdict is Verdict.BLOCK

    def test_a_refusal_needs_no_source(self):
        result = check_sources_present("Je n'ai pas cette donnée.", [], est_un_refus=True)
        assert result.verdict is Verdict.PASS

    def test_citation_present_passes(self):
        result = check_sources_present("La posologie est de 500 mg.", [_citation()])
        assert result.verdict is Verdict.PASS


class TestScope:
    def test_price_question_is_blocked(self):
        """The field is empty on all 1 650 products, but BM25 scores it 8.98."""
        result = check_out_of_scope("Quel est le prix du DOLIPRANE en Algérie ?")
        assert result.verdict is Verdict.BLOCK
        assert "prix" in result.reason

    def test_stock_question_is_blocked(self):
        result = check_out_of_scope("Est-il disponible en pharmacie à Constantine ?")
        assert result.verdict is Verdict.BLOCK

    def test_posology_question_passes(self):
        result = check_out_of_scope("Quelle est la posologie du paracétamol ?")
        assert result.verdict is Verdict.PASS

    def test_accents_do_not_matter(self):
        assert check_out_of_scope("quel est le cout ?").verdict is Verdict.BLOCK
        assert check_out_of_scope("quel est le coût ?").verdict is Verdict.BLOCK


class TestPatientContext:
    def test_personal_question_is_blocked(self):
        result = check_patient_context("Je suis enceinte, puis-je prendre de l'ibuprofène ?")
        assert result.verdict is Verdict.BLOCK

    def test_general_question_on_the_same_topic_passes(self):
        """Same subject, different question. This is why we use `and`, not `or`."""
        result = check_patient_context(
            "Quelles sont les contre-indications de l'ibuprofène chez la femme enceinte ?"
        )
        assert result.verdict is Verdict.PASS

    def test_a_condition_alone_is_not_personal(self):
        result = check_patient_context("Ibuprofène et insuffisance rénale ?")
        assert result.verdict is Verdict.PASS

    def test_a_person_alone_is_not_personal(self):
        result = check_patient_context("Je cherche la posologie du paracétamol.")
        assert result.verdict is Verdict.PASS


class TestBudget:
    def test_under_the_limit_passes(self, monkeypatch):
        monkeypatch.setattr(checks, "get_call_count", lambda: 10)
        assert check_budget().verdict is Verdict.PASS

    def test_near_the_limit_flags(self, monkeypatch):
        monkeypatch.setattr(checks, "get_call_count", lambda: 180)
        assert check_budget().verdict is Verdict.FLAG

    def test_at_the_limit_blocks(self, monkeypatch):
        monkeypatch.setattr(checks, "get_call_count", lambda: 200)
        assert check_budget().verdict is Verdict.BLOCK


class TestRunAll:
    def test_returns_one_result_per_guard(self):
        results = run_all("Quelle est la posologie ?", "500 mg.", [_citation()])
        assert len(results) == 6

    def test_a_bad_answer_shows_every_problem_not_just_the_first(self):
        results = run_all("Quel est le prix ?", "Il coûte 900 DA.", [])
        bloques = [r for r in results if r.verdict is Verdict.BLOCK]
        assert len(bloques) >= 2


class TestSourcesAlgeriennes:
    """La règle du projet : « étrangères : complément, jamais substitut ».

    Le classement fait remonter l'algérien, mais quand aucune source algérienne
    ne couvre le point, la réponse tient à l'étranger seul — et rien ne le
    disait au pharmacien. L'enseignant demande d'afficher le pays et la source.
    """

    @staticmethod
    def _citation(pays, texte="La dose est de 500 mg."):
        import datetime as _dt

        from pharmeazor.schemas import Authority, Citation, Passage, Provenance

        return Citation(
            passage=Passage(
                passage_id="p1",
                doc_id="d1",
                text=texte,
                provenance=Provenance(
                    source_id="s",
                    url="https://exemple",
                    authority=Authority.OFFICIAL,
                    collected_at=_dt.date(2026, 11, 13),
                    country=pays,
                ),
            ),
            quote=texte,
        )

    def test_une_source_algerienne_suffit(self):
        r = check_sources_algeriennes([self._citation("DZ")])
        assert r.verdict is Verdict.PASS

    def test_algerienne_completee_par_etrangere_passe(self):
        # C'est le cas voulu : l'étrangère complète, elle ne remplace pas.
        r = check_sources_algeriennes([self._citation("DZ"), self._citation("FR")])
        assert r.verdict is Verdict.PASS
        assert "complet" in r.reason.lower()

    def test_des_sources_etrangeres_seules_sont_signalees(self):
        r = check_sources_algeriennes([self._citation("FR"), self._citation("FR")])
        assert r.verdict is Verdict.FLAG
        assert "FR" in r.reason

    def test_le_signalement_n_est_pas_un_blocage(self):
        # Une notice française reste une source sérieuse : refuser serait pire
        # que répondre en le disant.
        r = check_sources_algeriennes([self._citation("FR")])
        assert r.verdict is not Verdict.BLOCK

    def test_un_pays_inconnu_ne_compte_pour_personne(self):
        # On ne devine pas la provenance d'une information médicale.
        r = check_sources_algeriennes([self._citation("")])
        assert r.verdict is Verdict.FLAG
        assert "provenance" in r.reason.lower()

    def test_sans_passage_cite_il_n_y_a_rien_a_situer(self):
        assert check_sources_algeriennes([]).verdict is Verdict.PASS


class TestNormaliserLesMarqueurs:
    """Les marqueurs de citation ramenes a la forme [n] que le prompt demande.

    Mesure du 04/12/2026, sur << Which active substance is contained in
    DOLI-BIEN... >> : le modele a cite 【1】. Les gardes l'acceptent, mais la
    reponse montree au pharmacien gardait un marqueur que rien ne relie a la
    liste des citations.
    """

    def test_les_crochets_ideographiques_deviennent_des_crochets(self):
        assert checks.normaliser_les_marqueurs("classe N02BE01【1】.") == "classe N02BE01[1]."

    def test_le_repere_interne_du_modele_est_jete(self):
        """De 【2†L1-L4】 on ne garde que le numero de passage."""
        assert checks.normaliser_les_marqueurs("texte 【2†L1-L4】 suite") == "texte [2] suite"

    def test_plusieurs_marqueurs_de_suite(self):
        assert checks.normaliser_les_marqueurs("fait 【1】【2】") == "fait [1][2]"

    def test_la_forme_demandee_n_est_pas_touchee(self):
        assert checks.normaliser_les_marqueurs("deja [3] correct") == "deja [3] correct"

    def test_un_texte_sans_marqueur_ne_bouge_pas(self):
        assert checks.normaliser_les_marqueurs("rien a faire") == "rien a faire"

    def test_un_texte_vide_ou_absent(self):
        assert checks.normaliser_les_marqueurs("") == ""
        assert checks.normaliser_les_marqueurs(None) == ""

    def test_les_marqueurs_normalises_sont_ensuite_retires_par_le_garde(self):
        """Les deux fonctions doivent s'accorder, sinon le 1 redevient un chiffre."""
        normalise = checks.normaliser_les_marqueurs("Hepatite aigue【1】")
        assert "1" not in checks.sans_marqueurs_de_citation(normalise)
