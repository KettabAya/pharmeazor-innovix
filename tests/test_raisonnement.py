
import networkx as nx

from pharmeazor.graphe import raisonnement
from pharmeazor.graphe.ontologie import (
    APPARTIENT_A,
    CLASSE_ATC,
    CONTIENT,
    INTERAGIT_AVEC,
    MEDICAMENT,
    SUBSTANCE,
    ajouter_arete,
    ajouter_noeud,
)


def creer_graphe_interaction(niveau=4):
    g = nx.MultiDiGraph()

    medicament = ajouter_noeud(g, MEDICAMENT, "D1")
    substance = ajouter_noeud(g, SUBSTANCE, "LOSARTAN")
    classe = ajouter_noeud(g, CLASSE_ATC, "C09CA01")

    ajouter_arete(
        g, CONTIENT, medicament, substance,
        source="ANPP", autorite=4, pays="DZ"
    )

    ajouter_arete(
        g, APPARTIENT_A, substance, classe,
        source="ATC", autorite=3, pays="DZ"
    )

    ajouter_arete(
        g, INTERAGIT_AVEC, classe, classe,
        source="ANSM", autorite=1, pays="DZ",
        inn="LOSARTAN",
        cible="ANTI-INFLAMMATOIRES NON STEROIDIENS",
        type_cible="Classe",
        niveau=niveau,
        niveau_texte="Contre-indication" if niveau == 4 else "Précaution",
        risques="Risque de test",
        conduite_a_tenir="Surveillance",
        source_origine="ANSM",
        source_relais="dzair_pharma",
        url="https://example.com",
    )

    return g


def test_r1_detecte_une_contre_indication(monkeypatch):
    g = creer_graphe_interaction(niveau=4)

    monkeypatch.setattr(
        raisonnement,
        "citations_pour",
        lambda *args: [{"passage_id": "P1", "source": "ANPP"}],
    )

    resultat = raisonnement.regle_r1(g, "D1")

    assert len(resultat) == 1
    assert resultat[0]["regle"] == "R1"
    assert resultat[0]["niveau"] == 4
    assert resultat[0]["preuves"]


def test_r1_refuse_une_affirmation_sans_preuve(monkeypatch):
    g = creer_graphe_interaction(niveau=4)

    monkeypatch.setattr(
        raisonnement,
        "citations_pour",
        lambda *args: [],
    )

    assert raisonnement.regle_r1(g, "D1") == []


def test_r5_herite_interaction_de_classe_atc():
    g = creer_graphe_interaction(niveau=2)

    resultat = raisonnement.regle_r5(g, "D1")

    assert len(resultat) == 1
    assert resultat[0]["regle"] == "R5"
    assert resultat[0]["classe_atc"] == "C09CA01"
    assert resultat[0]["niveau"] == 2


def test_chemin_retourne_les_etapes():
    g = nx.MultiDiGraph()

    medicament = ajouter_noeud(g, MEDICAMENT, "D1")
    substance = ajouter_noeud(g, SUBSTANCE, "LOSARTAN")
    classe = ajouter_noeud(g, CLASSE_ATC, "C09CA01")

    ajouter_arete(
        g, CONTIENT, medicament, substance,
        source="ANPP", autorite=4, pays="DZ"
    )

    ajouter_arete(
        g, APPARTIENT_A, substance, classe,
        source="ATC", autorite=3, pays="DZ"
    )

    resultat = raisonnement.chemin(g, medicament, classe)

    assert len(resultat) == 2
    assert resultat[0]["type_relation"] == CONTIENT
    assert resultat[1]["type_relation"] == APPARTIENT_A


def test_chemin_retourne_vide_si_aucun_chemin():
    g = nx.MultiDiGraph()

    a = ajouter_noeud(g, MEDICAMENT, "D1")
    b = ajouter_noeud(g, SUBSTANCE, "LOSARTAN")

    assert raisonnement.chemin(g, a, b) == []
