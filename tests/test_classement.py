"""Ce qui fait remonter un passage : sa rubrique, puis son autorité.

BM25 ne distingue pas les rubriques. Sur « contre-indications de MIBRAL », les
dix premiers résultats étaient des passages de posologie notés 12 à 20, et la
première contre-indication arrivait au rang 38 avec 8,4. Ces deux poids
corrigent cela sans jamais écarter une source.
"""

import pytest

from pharmeazor.answer import pipeline
from pharmeazor.answer.pipeline import (
    POIDS_AUTORITE,
    POIDS_RUBRIQUE,
    _poids,
    rubrique_demandee,
    rubrique_par_les_mots,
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

    def test_les_mots_seuls_n_en_designent_aucune(self):
        """La question ne nomme aucune rubrique : les mots s'abstiennent.

        Ce test interroge `rubrique_par_les_mots` et non `rubrique_demandee`,
        et c'est volontaire : il mesure l'abstention des MOTS, qui ne dépend
        d'aucun modèle. Il donne donc le même résultat sur toutes les machines.
        """
        assert rubrique_par_les_mots("Ce médicament existe-t-il en Algérie ?") is None

    def test_le_sens_reconnait_une_question_de_catalogue(self, monkeypatch):
        """Là où les mots s'abstiennent, le sens tranche — et il a raison.

        Mesure du 04/12/2026, modèle chargé : « Ce médicament existe-t-il en
        Algérie ? » obtient 0,845 pour `produit`, devant `indications` (0,814)
        et `equivalents` (0,810). La description de `produit` dit « fiche
        catalogue du produit : son laboratoire, sa forme, son numéro
        d'enregistrement en Algérie » : c'est exactement la question posée.

        Ce test affirmait auparavant que `rubrique_demandee` rend None. Il
        datait d'avant la voie sémantique, quand le routeur ne connaissait que
        les cinq rubriques cliniques et n'avait aucune description de
        `produit`. Il passait sur une machine sans `sentence-transformers` --
        où `_descriptions_encodees()` rend None et la voie sémantique ne
        s'exécute jamais -- et échouait sur une machine équipée. Le même dépôt
        donnait donc deux résultats selon la machine, et personne ne le voyait.

        Les vecteurs sont fournis ici, donc le test s'exécute à l'identique
        dans les deux environnements.
        """
        import numpy as np

        sections = ["produit", "posologie"]
        # 'produit' aligné sur la question, 'posologie' orthogonal.
        vecteurs = np.array([[1.0, 0.0], [0.0, 1.0]])
        monkeypatch.setattr(
            pipeline, "_descriptions_encodees", lambda: (sections, vecteurs)
        )

        class FauxModele:
            def encode(self, textes, **kwargs):
                return np.array([[0.9, 0.1]])

        monkeypatch.setattr(
            pipeline, "load_emb_index", lambda: type("I", (), {"model": FauxModele()})()
        )

        assert pipeline.rubrique_par_le_sens("Ce médicament existe-t-il en Algérie ?") == "produit"
        assert pipeline.rubrique_demandee("Ce médicament existe-t-il en Algérie ?") == "produit"

    def test_sans_modele_le_sens_s_abstient_au_lieu_de_deviner(self, monkeypatch):
        """Sur une machine sans `sentence-transformers`, la voie sémantique se tait.

        C'est le repli silencieux : il ne casse rien, mais il change le
        résultat. Mieux vaut qu'un test le dise que de le découvrir en
        comparant deux machines.
        """
        monkeypatch.setattr(pipeline, "_descriptions_encodees", lambda: None)
        q = "Ce médicament existe-t-il en Algérie ?"
        assert pipeline.rubrique_par_le_sens(q) is None
        assert pipeline.rubrique_demandee(q) is None

    def test_une_rubrique_hors_des_cinq_cliniques_ne_filtre_rien(self):
        """`produit` ne doit pas déclencher le filtre de catalogue.

        Sinon une question d'enregistrement écarterait précisément les lignes
        de catalogue qui y répondent -- les seules sources algériennes.
        """
        catalogue = {"section_type": "produit"}
        assert pipeline._ecarte_du_catalogue(catalogue, "produit") is False
        assert pipeline._ecarte_du_catalogue(catalogue, "contre_indications") is True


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
        assert _poids({"section_type": "posologie"}, "posologie") == pytest.approx(POIDS_RUBRIQUE)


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
