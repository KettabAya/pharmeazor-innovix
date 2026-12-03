"""Ce qui fait remonter un passage : sa rubrique, puis son autorité.

BM25 ne distingue pas les rubriques. Sur « contre-indications de MIBRAL », les
dix premiers résultats étaient des passages de posologie notés 12 à 20, et la
première contre-indication arrivait au rang 38 avec 8,4. Ces deux poids
corrigent cela sans jamais écarter une source.
"""

import pytest

from pharmeazor.answer.pipeline import (
    POIDS_AUTORITE,
    POIDS_RUBRIQUE,
    _poids,
    rubrique_demandee,
)


class TestRubriqueDemandee:
    @pytest.mark.parametrize(
        "question, attendue",
        [
            ("Quelles sont les contre-indications du MIBRAL ?", "contre_indications"),
            ("What are the contraindications of MIBRAL?", "contre_indications"),
            ("Quelle est la posologie du DOLIPRANE ?", "posologie"),
            ("What is the dosage of DOLIPRANE?", "posologie"),
            ("Quels sont les effets indésirables ?", "effets_indesirables"),
            ("What are the side effects?", "effets_indesirables"),
            ("Y a-t-il des interactions avec d'autres médicaments ?", "interactions"),
        ],
    )
    def test_la_rubrique_se_lit_dans_la_question(self, question, attendue):
        assert rubrique_demandee(question) == attendue

    def test_les_accents_ne_comptent_pas(self):
        # Une question tapée sans accents demande la même rubrique.
        assert rubrique_demandee("effets indesirables ?") == "effets_indesirables"

    def test_une_question_sans_rubrique_n_en_designe_aucune(self):
        assert rubrique_demandee("Ce médicament existe-t-il en Algérie ?") is None


class TestPoids:
    def test_la_bonne_rubrique_passe_devant(self):
        bonne = {"section_type": "posologie", "authority": 2}
        autre = {"section_type": "indications", "authority": 2}
        assert _poids(bonne, "posologie") > _poids(autre, "posologie")

    def test_l_autorite_departage_a_rubrique_egale(self):
        officielle = {"section_type": "posologie", "authority": 5}
        etrangere = {"section_type": "posologie", "authority": 2}
        assert _poids(officielle, "posologie") > _poids(etrangere, "posologie")

    def test_une_source_etrangere_reste_atteignable(self):
        # « complément, jamais substitut » : le poids ne doit pas ecarter une
        # source, seulement la departager a pertinence proche.
        etrangere = {"section_type": "posologie", "authority": 2}
        assert _poids(etrangere, "posologie") > 0

    def test_sans_rubrique_demandee_seule_l_autorite_compte(self):
        p = {"section_type": "posologie", "authority": 4}
        assert _poids(p, None) == pytest.approx(1 + POIDS_AUTORITE * 4)

    def test_un_passage_sans_autorite_garde_un_poids_positif(self):
        assert _poids({"section_type": "posologie"}, "posologie") == pytest.approx(
            POIDS_RUBRIQUE
        )


class TestDeduplicationEntreSources:
    """Deux sources portent le même texte : la mieux classée doit rester.

    Le même paragraphe figure souvent dans le RCP et dans la notice d'un même
    produit. En gardant le premier lu, l'index retenait 131 fois la notice
    française (rang 3) et jetait le RCP algérien officiel (rang 5) — l'inverse
    de la règle du projet, par le seul effet de l'ordre de lecture.
    """

    @staticmethod
    def _remplacer(retenu, venu):
        import importlib.util
        from pathlib import Path

        chemin = Path(__file__).resolve().parents[1] / "scripts" / "build_unified_index.py"
        spec = importlib.util.spec_from_file_location("bui", chemin)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module._remplacer(retenu, venu)

    def test_la_source_mieux_classee_prend_la_place(self):
        retenu = {"source_id": "ansm", "authority": 3, "text": "x"}
        venu = {"source_id": "anpp_rcp", "authority": 5, "text": "x"}
        assert self._remplacer(retenu, venu) is True
        assert retenu["source_id"] == "anpp_rcp"

    def test_aucune_provenance_ne_disparait(self):
        retenu = {"source_id": "ansm", "authority": 3, "text": "x"}
        venu = {"source_id": "anpp_rcp", "authority": 5, "text": "x"}
        self._remplacer(retenu, venu)
        assert sorted(retenu["sources_identiques"]) == ["anpp_rcp", "ansm"]

    def test_une_source_moins_bien_classee_ne_prend_pas_la_place(self):
        retenu = {"source_id": "anpp_rcp", "authority": 5, "text": "x"}
        venu = {"source_id": "bdm_france", "authority": 2, "text": "x"}
        assert self._remplacer(retenu, venu) is False
        assert retenu["source_id"] == "anpp_rcp"
        # Elle est tout de même nommée : la provenance ne se perd jamais.
        assert "bdm_france" in retenu["sources_identiques"]

    def test_a_rang_egal_le_premier_lu_reste(self):
        retenu = {"source_id": "ansm", "authority": 3, "text": "x"}
        venu = {"source_id": "nomenclature", "authority": 3, "text": "x"}
        assert self._remplacer(retenu, venu) is False
        assert retenu["source_id"] == "ansm"
