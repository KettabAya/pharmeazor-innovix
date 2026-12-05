"""Les requetes d'exemple sur le graphe.

Le graphe est bati ici avec `ajouter_noeud` / `ajouter_arete`, donc avec les
garde-fous de provenance de l'ontologie : un test qui construirait ses noeuds
autrement ne prouverait rien sur le graphe reel.
"""

import networkx as nx
import pytest

from pharmeazor.graphe import requetes
from pharmeazor.graphe.ontologie import (
    APPARTIENT_A,
    CLASSE_ATC,
    CONTIENT,
    FABRIQUE_PAR,
    GROUPE_EQUIVALENCE,
    LABORATOIRE,
    MEDICAMENT,
    MEMBRE_DE,
    SUBSTANCE,
    ajouter_arete,
    ajouter_noeud,
    cle,
)
from pharmeazor.schemas import Authority

PROVENANCE = {"source": "nomenclature", "autorite": Authority.NOMENCLATURE, "pays": "DZ"}


@pytest.fixture
def graphe():
    g = nx.MultiDiGraph()
    medicament = ajouter_noeud(g, MEDICAMENT, "DZ-0001", marque="TESTOL", dosage="500MG",
                               forme="COMPRIME")
    substance = ajouter_noeud(g, SUBSTANCE, "PARACETAMOL")
    laboratoire = ajouter_noeud(g, LABORATOIRE, "LABO DZ", pays_declares=("ALGERIE",))
    groupe = ajouter_noeud(g, GROUPE_EQUIVALENCE, "EQ-0001")
    classe = ajouter_noeud(g, CLASSE_ATC, "N02BE01")

    ajouter_arete(g, CONTIENT, medicament, substance, **PROVENANCE)
    ajouter_arete(g, FABRIQUE_PAR, medicament, laboratoire,
                  pays_fabricant="ALGERIE", **PROVENANCE)
    ajouter_arete(g, MEMBRE_DE, medicament, groupe, **PROVENANCE)
    # La classe pend a la substance, pas au medicament : c'est le cas le plus
    # frequent dans le graphe reel.
    ajouter_arete(g, APPARTIENT_A, substance, classe, **PROVENANCE)
    return g


class TestInformationDuMedicament:
    def test_remonte_les_quatre_relations(self, graphe, monkeypatch):
        monkeypatch.setattr(requetes, "identifiants_pour_nom", lambda nom: ["DZ-0001"])
        (info,) = requetes.information_du_medicament(graphe, "TESTOL")
        assert info["marque"] == "TESTOL"
        assert info["substances"] == ["PARACETAMOL"]
        assert info["laboratoires"] == ["LABO DZ"]
        assert info["groupes_equivalence"] == ["EQ-0001"]
        assert info["pays_fabrication"] == ["ALGERIE"]

    def test_trouve_la_classe_atc_portee_par_la_substance(self, graphe, monkeypatch):
        monkeypatch.setattr(requetes, "identifiants_pour_nom", lambda nom: ["DZ-0001"])
        (info,) = requetes.information_du_medicament(graphe, "TESTOL")
        assert info["classes_atc"] == ["N02BE01"]

    def test_un_nom_inconnu_ne_rend_rien(self, graphe, monkeypatch):
        monkeypatch.setattr(requetes, "identifiants_pour_nom", lambda nom: [])
        assert requetes.information_du_medicament(graphe, "INCONNU") == []

    def test_un_identifiant_absent_du_graphe_est_ignore(self, graphe, monkeypatch):
        monkeypatch.setattr(requetes, "identifiants_pour_nom", lambda nom: ["DZ-9999"])
        assert requetes.information_du_medicament(graphe, "TESTOL") == []


class TestMedicamentsParPays:
    def test_trouve_le_pays_sans_accent_ni_casse(self, graphe):
        for ecriture in ("ALGERIE", "algerie", "Algérie"):
            resultats = requetes.medicaments_par_pays(graphe, ecriture)
            assert [r["drug_id"] for r in resultats] == ["DZ-0001"], ecriture

    def test_porte_la_provenance(self, graphe):
        (resultat,) = requetes.medicaments_par_pays(graphe, "ALGERIE")
        assert resultat["source"] == "nomenclature"
        assert resultat["autorite"] == Authority.NOMENCLATURE
        assert resultat["laboratoire"] == "LABO DZ"

    def test_un_autre_pays_ne_rend_rien(self, graphe):
        assert requetes.medicaments_par_pays(graphe, "FRANCE") == []

    def test_lit_le_pays_de_l_arete_et_non_celui_du_laboratoire(self):
        """Un laboratoire peut declarer deux pays ; l'usine du produit, une.

        Quatre laboratoires du catalogue declarent deux pays. Lire
        ``pays_declares`` attribuerait au produit un pays ou il n'est pas
        fabrique.
        """
        g = nx.MultiDiGraph()
        medicament = ajouter_noeud(g, MEDICAMENT, "DZ-0002", marque="IMPORTE")
        laboratoire = ajouter_noeud(g, LABORATOIRE, "LABO MIXTE",
                                    pays_declares=("ALGERIE", "FRANCE"))
        ajouter_arete(g, FABRIQUE_PAR, medicament, laboratoire,
                      pays_fabricant="FRANCE", **PROVENANCE)

        assert requetes.medicaments_par_pays(g, "FRANCE")[0]["drug_id"] == "DZ-0002"
        assert requetes.medicaments_par_pays(g, "ALGERIE") == []


class TestVoisinageDuMedicament:
    def test_rend_les_noeuds_et_les_aretes(self, graphe):
        v = requetes.voisinage_du_medicament(graphe, "DZ-0001")
        assert v["centre"] == cle(MEDICAMENT, "DZ-0001")
        assert len(v["noeuds"]) == 4
        assert {a["type"] for a in v["aretes"]} == {CONTIENT, FABRIQUE_PAR, MEMBRE_DE}

    def test_chaque_arete_porte_sa_source(self, graphe):
        v = requetes.voisinage_du_medicament(graphe, "DZ-0001")
        assert v["aretes"]
        for arete in v["aretes"]:
            assert arete["source"]
            assert arete["autorite"] is not None
            assert arete["pays"]

    def test_un_medicament_absent_rend_un_voisinage_vide(self, graphe):
        v = requetes.voisinage_du_medicament(graphe, "DZ-9999")
        assert v == {"centre": None, "noeuds": [], "aretes": []}


class TestIdentifiantsPourNom:
    def test_le_tiret_est_reessaye_comme_une_espace(self, monkeypatch):
        appels = []

        def faux_resolve(nom):
            appels.append(nom)
            return ["DZ-0008"] if nom == "DOLI BIEN" else []

        monkeypatch.setattr(requetes, "resolve_drug_ids", faux_resolve)
        assert requetes.identifiants_pour_nom("DOLI-BIEN") == ["DZ-0008"]
        assert appels == ["DOLI-BIEN", "DOLI BIEN"]
