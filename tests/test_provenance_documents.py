"""La provenance d'un document se lit a cote du document, pas dans son nom.

Mesure du 03/12/2026. `data/reference/source_rules.yaml` etiquette un document
par une sous-chaine de son NOM :

    - match: "_rcp"      -> source_name: anpp_rcp, authority: 5
    - match: "_notice"   -> source_name: ansm,     authority: 3

Or chaque document de `data/raw/notices/` est accompagne d'un `.json` qui dit
d'ou il vient, et ce que ces fichiers declarent est tout autre :

    64 documents
    source_id : ansm_bdpm 60, anpp_rcp 3, pharmnet 1
    pays      : FR 60, DZ 4
    autorite  : INSTITUTIONAL 54, OFFICIAL 9, PROFESSIONAL 1

Exemple, `acide_acetylsalicylique_biogaran_75mg_rcp.json` :

    source_id : ansm_bdpm
    url       : https://base-donnees-publique.medicaments.gouv.fr/...
    authority : INSTITUTIONAL
    country   : FR

La regle sur le nom en faisait un << anpp_rcp >> d'autorite 5. Resultat :
3 745 des 4 373 passages portant l'etiquette du RCP officiel algerien sont
des documents francais, et ils coiffaient les sources algeriennes au
classement -- l'inverse exact de la regle du projet, << etrangeres :
complement, jamais substitut >>.

`lire_provenance()` lisait deja ces fichiers, mais n'en gardait que la langue,
la date, l'url et le pays : les deux champs qui decident du rang etaient
ignores.

Deuxieme defaut, du meme endroit : `authority: 5` n'existe pas. L'echelle du
projet (`schemas.Authority`) s'arrete a OFFICIAL = 4. La regle inventait un
rang hors echelle, au-dessus de tout.
"""

import pytest
from scripts.build_documents_index import load_rules, source_du_document

from pharmeazor.schemas import Authority

REGLE_RCP = {"match": "_rcp", "source_name": "anpp_rcp", "authority": 4}
REGLE_NOTICE = {"match": "_notice", "source_name": "ansm", "authority": 2}


class TestSourceDuDocument:
    def test_la_provenance_declaree_l_emporte_sur_le_nom_du_fichier(self):
        # Le cas des 60 documents francais nommes « _rcp ».
        nom, autorite = source_du_document(
            {"source_id": "ansm_bdpm", "authority": "INSTITUTIONAL"}, REGLE_RCP
        )
        assert nom == "ansm_bdpm"
        assert autorite == Authority.INSTITUTIONAL == 2

    def test_un_document_vraiment_algerien_garde_son_rang(self):
        nom, autorite = source_du_document(
            {"source_id": "anpp_rcp", "authority": "OFFICIAL"}, REGLE_RCP
        )
        assert nom == "anpp_rcp"
        assert autorite == Authority.OFFICIAL == 4

    def test_l_etranger_ne_passe_jamais_devant_l_algerien(self):
        # La regle du projet, verifiee sur les deux cas reels du corpus.
        _, francais = source_du_document(
            {"source_id": "ansm_bdpm", "authority": "INSTITUTIONAL"}, REGLE_RCP
        )
        _, algerien = source_du_document(
            {"source_id": "anpp_rcp", "authority": "OFFICIAL"}, REGLE_RCP
        )
        assert algerien > francais

    def test_sans_provenance_la_regle_sur_le_nom_sert_de_repli(self):
        # Un document sans `.json` a cote : mieux vaut la regle que rien.
        assert source_du_document({}, REGLE_NOTICE) == ("ansm", 2)

    def test_une_provenance_partielle_complete_ce_qui_manque(self):
        nom, autorite = source_du_document({"source_id": "pharmnet"}, REGLE_NOTICE)
        assert nom == "pharmnet"
        assert autorite == 2  # le rang vient de la regle, faute de mieux

    @pytest.mark.parametrize("declare", ["INCONNUE", "", None, 7])
    def test_une_autorite_que_l_echelle_ignore_retombe_sur_la_regle(self, declare):
        # Rien d'invente : une valeur hors echelle n'est pas convertie en rang.
        _, autorite = source_du_document(
            {"source_id": "ansm_bdpm", "authority": declare}, REGLE_RCP
        )
        assert autorite == REGLE_RCP["authority"]

    def test_un_rang_numerique_declare_est_accepte(self):
        _, autorite = source_du_document(
            {"source_id": "x", "authority": 2}, REGLE_RCP
        )
        assert autorite == 2


class TestPlafondParPays:
    """Les deux rangs du haut sont algeriens par definition.

    L'echelle du projet les definit ainsi :

        NOMENCLATURE = 3  # official registry, Ministry of Pharmaceutical Industry
        OFFICIAL     = 4  # RCP and patient leaflets validated by the ANPP

    Et `Authority.is_official_tier` porte deja l'avertissement, en toutes
    lettres : << The property used to be called `is_algerian_official`, and
    the name was not harmless: a French notice registered at the OFFICIAL rank
    was read as Algerian and overrode the Algerian value. >>

    Mesure du 03/12/2026 : cinq documents `ansm_bdpm` francais declarent
    `authority: OFFICIAL` dans leur `.json`. Les reprendre tels quels les
    placait au rang 4, au-dessus de la nomenclature algerienne au rang 3.
    """

    def test_un_document_etranger_ne_tient_pas_un_rang_algerien(self):
        _, autorite = source_du_document(
            {"source_id": "ansm_bdpm", "authority": "OFFICIAL", "country": "FR"},
            REGLE_RCP,
        )
        assert autorite == Authority.INSTITUTIONAL

    def test_la_nomenclature_est_algerienne_aussi(self):
        _, autorite = source_du_document(
            {"source_id": "x", "authority": "NOMENCLATURE", "country": "US"}, REGLE_RCP
        )
        assert autorite == Authority.INSTITUTIONAL

    def test_un_document_algerien_garde_son_rang_entier(self):
        _, autorite = source_du_document(
            {"source_id": "anpp_rcp", "authority": "OFFICIAL", "country": "DZ"},
            REGLE_RCP,
        )
        assert autorite == Authority.OFFICIAL

    def test_un_rang_etranger_bas_n_est_pas_touche(self):
        # Le plafond ne fait que plafonner : il ne remonte rien.
        _, autorite = source_du_document(
            {"source_id": "dzair", "authority": "PROFESSIONAL", "country": "FR"},
            REGLE_RCP,
        )
        assert autorite == Authority.PROFESSIONAL

    def test_un_pays_inconnu_laisse_la_regle_decider(self):
        # On ne plafonne que ce qu'on SAIT etranger. Le garde des sources
        # signale deja une citation dont le pays est inconnu.
        _, autorite = source_du_document(
            {"source_id": "anpp_rcp", "authority": "OFFICIAL"}, REGLE_RCP
        )
        assert autorite == Authority.OFFICIAL


class TestEchelleDesRegles:
    def test_aucune_regle_ne_sort_de_l_echelle_du_projet(self):
        """`authority: 5` n'existe pas : l'echelle s'arrete a OFFICIAL = 4."""
        rangs = [r["authority"] for r in load_rules()]
        assert rangs, "aucune regle lue"
        for rang in rangs:
            assert rang in list(Authority), f"rang {rang} hors de l'echelle du projet"
