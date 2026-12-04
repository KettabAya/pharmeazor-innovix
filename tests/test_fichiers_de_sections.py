"""Un suffixe dans un nom de fichier ne doit pas retirer une source du corpus.

Mesure du 03/12/2026. Le dossier `data/processed/sections/` portait 66
fichiers, et la chaine n'en voyait que 65. Les deux lecteurs -- le
constructeur de l'index des documents et celui des passages -- cherchaient
exactement `*_sections.json`, et ce fichier-la ne repond pas au motif :

    ciprofloxacine_beker_750mg_rcp_sections_corrected.json

C'etait le RCP OFFICIEL ALGERIEN du CIPROFLOXACINE BEKER 750 mg, de rang 4,
corrige a la main, ses cinq rubriques pleines :

    indications          2 919 caracteres
    posologie            7 146
    contre_indications     185
    interactions         7 972
    effets_indesirables  7 241
                        ------
                        25 463

Le corpus ne comptait alors que 282 passages d'officiel algerien, sur 69 035
-- 0,4 %. Un suffixe dans un nom de fichier en retirait un tiers de plus,
sans un mot, sans une erreur, sans une ligne de journal.

Une version corrigee a la main vaut mieux que l'extraction automatique du
meme document : quand les deux existent, c'est elle qui est lue.
"""

import json

from pharmeazor.extract.sections import fichiers_de_sections, nom_du_document


class TestNomDuDocument:
    def test_un_fichier_ordinaire(self):
        from pathlib import Path

        assert nom_du_document(Path("amlodipine_mibral_rcp_sections.json")) == (
            "amlodipine_mibral_rcp"
        )

    def test_un_fichier_corrige(self):
        from pathlib import Path

        assert (
            nom_du_document(Path("ciprofloxacine_beker_750mg_rcp_sections_corrected.json"))
            == "ciprofloxacine_beker_750mg_rcp"
        )


class TestFichiersDeSections:
    @staticmethod
    def _ecrire(dossier, nom, texte="x"):
        chemin = dossier / nom
        chemin.write_text(json.dumps({"sections": {"indications": texte}}), encoding="utf-8")
        return chemin

    def test_un_fichier_corrige_est_lu(self, tmp_path):
        """Le cas reel du 03/12/2026."""
        self._ecrire(tmp_path, "ciprofloxacine_beker_750mg_rcp_sections_corrected.json")
        trouves = fichiers_de_sections(tmp_path)
        assert [f.name for f in trouves] == [
            "ciprofloxacine_beker_750mg_rcp_sections_corrected.json"
        ]

    def test_la_version_corrigee_gagne_sur_l_automatique(self, tmp_path):
        self._ecrire(tmp_path, "doc_rcp_sections.json", "automatique")
        self._ecrire(tmp_path, "doc_rcp_sections_corrected.json", "a la main")
        trouves = fichiers_de_sections(tmp_path)
        assert len(trouves) == 1
        assert "corrected" in trouves[0].name
        
    def test_un_fichier_incomplet_est_ignore(self, tmp_path):
        self._ecrire(tmp_path, "doc_rcp_sections.incomplete.json")
        self._ecrire(tmp_path, "doc_rcp_sections.json", "version valide")

        trouves = fichiers_de_sections(tmp_path)

        assert len(trouves) == 1
        assert trouves[0].name == "doc_rcp_sections.json"    

    def test_un_document_n_est_lu_qu_une_fois(self, tmp_path):
        self._ecrire(tmp_path, "doc_rcp_sections.json")
        self._ecrire(tmp_path, "doc_rcp_sections_corrected.json")
        self._ecrire(tmp_path, "doc_rcp_sections_corrige.json")
        assert len(fichiers_de_sections(tmp_path)) == 1

    def test_deux_documents_restent_deux(self, tmp_path):
        self._ecrire(tmp_path, "un_rcp_sections.json")
        self._ecrire(tmp_path, "deux_notice_sections.json")
        assert len(fichiers_de_sections(tmp_path)) == 2

    def test_un_fichier_sans_sections_dans_son_nom_est_ignore(self, tmp_path):
        self._ecrire(tmp_path, "autre_chose.json")
        assert fichiers_de_sections(tmp_path) == []

    def test_un_dossier_vide_ne_rend_rien(self, tmp_path):
        assert fichiers_de_sections(tmp_path) == []


class TestLeDossierDuProjet:
    def test_tous_les_fichiers_de_sections_du_projet_sont_lus(self):
        """Aucun document du depot ne doit rester invisible a la chaine."""
        from pharmeazor.config import ROOT

        dossier = ROOT / "data" / "processed" / "sections"
        if not dossier.is_dir():
            import pytest

            pytest.skip("le dossier des sections n'est pas construit ici")

        sur_le_disque = {nom_du_document(f) for f in dossier.glob("*_sections*.json")}
        lus = {nom_du_document(f) for f in fichiers_de_sections(dossier)}
        assert sur_le_disque == lus
