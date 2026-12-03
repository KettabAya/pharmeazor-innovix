"""Chaque citation nomme sa source ET son pays.

L'enseignant demande, mot pour mot : « vous affichez les deux avec le pays et
la source ». Le garde `check_sources_algeriennes` signale déjà une réponse
qui ne tient qu'à des sources étrangères, mais l'affichage, lui, ne le disait
pas.

Mesuré le 03/12/2026 sur `passages_all.jsonl` : 60 840 des 69 035 passages
n'écrivent aucun `source_name` — seulement un `source_id`. La citation sortait
donc avec `source_name: ""` pour 88 % du corpus, et sans pays du tout. Un
pharmacien lisait une contre-indication sans savoir si elle venait du RCP
algérien ou d'une notice française.

Les noms ne sont pas réécrits ici : ils sont lus au registre des sources, qui
est déjà la seule autorité sur ce point.
"""

from pharmeazor.answer.checks import CheckResult, Verdict
from pharmeazor.answer.pipeline import citation_affichee, format_answer, source_et_pays


class TestSourceEtPays:
    def test_le_registre_nomme_la_source_que_le_passage_ne_nomme_pas(self):
        # 88 % du corpus : un source_id, pas de source_name.
        nom, pays = source_et_pays({"source_id": "anpp_rcp"})
        assert "ANPP" in nom
        assert pays == "DZ"

    def test_le_nom_ecrit_dans_le_passage_passe_devant_le_registre(self):
        # Si la collecte a noté un nom, c'est le sien qu'on affiche.
        nom, _ = source_et_pays({"source_id": "anpp_rcp", "source_name": "RCP — ANPP 2026"})
        assert nom == "RCP — ANPP 2026"

    def test_ansm_designe_le_thesaurus_au_registre(self):
        # Les passages écrivent « ansm », le registre dit « ansm_thesaurus ».
        nom, pays = source_et_pays({"source_id": "ansm"})
        assert nom and pays == "FR"

    def test_bdm_france_designe_la_base_publique_au_registre(self):
        # Même décalage pour la base de données publique française.
        nom, pays = source_et_pays({"source_id": "bdm_france"})
        assert nom and pays == "FR"

    def test_le_pays_du_passage_passe_devant_celui_du_registre(self):
        _, pays = source_et_pays({"source_id": "bdm_france", "country": "DZ"})
        assert pays == "DZ"

    def test_un_identifiant_ecrit_dans_source_name_n_est_pas_un_nom(self):
        """Mesure du 03/12/2026 : `source_name` ne contient JAMAIS un nom.

        Les deux seules valeurs du corpus sont 'anpp_rcp' (4 205 passages) et
        'ansm' (3 990) -- les identifiants, recopies. Preferer ce champ au
        registre faisait afficher « anpp_rcp » a la place de « RCP et notices
        officiels - ANPP », et sur les sources algeriennes justement, celles
        qui comptent le plus.
        """
        nom, pays = source_et_pays({"source_id": "anpp_rcp", "source_name": "anpp_rcp"})
        assert nom != "anpp_rcp"
        assert "ANPP" in nom and pays == "DZ"

    def test_un_identifiant_de_la_table_de_traduction_non_plus(self):
        nom, _ = source_et_pays({"source_id": "ansm", "source_name": "ansm"})
        assert nom != "ansm" and nom

    def test_une_source_inconnue_du_registre_s_affiche_par_son_identifiant(self):
        # Mieux vaut « source_inedite » qu'une citation sans provenance.
        nom, _ = source_et_pays({"source_id": "source_inedite"})
        assert nom == "source_inedite"

    def test_un_passage_sans_source_ne_fait_pas_tomber_l_affichage(self):
        assert source_et_pays({}) == ("", "")


class TestCitationAffichee:
    def test_la_citation_porte_le_pays_et_la_source(self):
        citation = citation_affichee(
            {
                "passage_id": "p1",
                "text": "Contre-indiqué.",
                "source_id": "anpp_rcp",
                "authority": "5",
            }
        )
        assert citation["country"] == "DZ"
        assert "ANPP" in citation["source_name"]
        assert citation["authority"] == "5"

    def test_les_deux_sources_d_un_passage_dedoublonne_sont_nommees(self):
        # 4 528 passages portent le même texte dans deux sources. La règle du
        # projet garde la mieux classée ; l'enseignant veut voir les deux.
        citation = citation_affichee(
            {
                "passage_id": "p2",
                "text": "Posologie.",
                "source_id": "anpp_rcp",
                "sources_identiques": ["bdm_france", "anpp_rcp"],
            }
        )
        assert len(citation["sources_identiques"]) == 2
        pays = {s["country"] for s in citation["sources_identiques"]}
        assert pays == {"DZ", "FR"}

    def test_une_source_seule_n_encombre_pas_la_citation(self):
        citation = citation_affichee(
            {"passage_id": "p3", "text": "Indications.", "source_id": "anpp_rcp"}
        )
        assert "sources_identiques" not in citation

    def test_le_texte_reste_coupe_a_deux_cents_caracteres(self):
        citation = citation_affichee({"passage_id": "p4", "text": "a" * 500})
        assert len(citation["text"]) == 200


class TestFormatAnswer:
    @staticmethod
    def _passages():
        return [
            {
                "passage_id": "p1",
                "text": "Contre-indiqué chez l'enfant.",
                "source_id": "anpp_rcp",
                "authority": "5",
            },
            {"passage_id": "p2", "text": "Prudence.", "source_id": "bdm_france", "authority": "2"},
        ]

    def test_chaque_citation_de_la_reponse_dit_son_pays(self):
        sortie = format_answer(
            "Contre-indications ?",
            "Contre-indiqué [1].",
            self._passages(),
            [CheckResult(Verdict.PASS, "ok")],
        )
        assert [c["country"] for c in sortie["citations"]] == ["DZ", "FR"]

    def test_aucune_citation_ne_sort_sans_source_nommee(self):
        # Le défaut corrigé : 88 % des citations sortaient avec une source vide.
        sortie = format_answer(
            "Contre-indications ?",
            "Contre-indiqué [1].",
            self._passages(),
            [CheckResult(Verdict.PASS, "ok")],
        )
        assert all(c["source_name"] for c in sortie["citations"])

    def test_le_reste_de_la_reponse_ne_change_pas(self):
        sortie = format_answer(
            "Contre-indications ?",
            "Contre-indiqué [1].",
            self._passages(),
            [CheckResult(Verdict.PASS, "ok")],
        )
        assert sortie["status"] == "answered"
        assert sortie["answer"] == "Contre-indiqué [1]."
        assert sortie["question"] == "Contre-indications ?"
