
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
from pharmeazor.schemas import Authority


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


# --- R2 : le retrait, et les trois raisons pour lesquelles elle ne sortait rien ---


def _graphe_retire(**ecarts):
    """Un medicament explicitement retire, avec la provenance du retrait."""
    g = nx.MultiDiGraph()
    noeud = ajouter_noeud(g, MEDICAMENT, "D1")
    attributs = {
        "retire": True,
        "withdrawal_date": "2024-06-30",
        "withdrawal_reason": "Suspension d'enregistrement",
        "source_retrait": "nomenclature",
        "autorite_retrait": Authority.NOMENCLATURE,
        "pays_retrait": "DZ",
    }
    attributs.update(ecarts)
    g.nodes[noeud].update(attributs)
    return g


def test_r2_avertit_quand_le_medicament_est_retire():
    """Aucun document ne porte la rubrique << retrait >>.

    Mesure du 04/12/2026 : les aretes DECRIT_PAR du graphe reel ne portent que
    les cinq rubriques cliniques. R2 exigeait une citation de rubrique
    << retrait >> et ne pouvait donc jamais avertir, meme sur un produit
    explicitement retire. C'est la nomenclature qui atteste un retrait.
    """
    (avertissement,) = raisonnement.regle_r2(_graphe_retire(), "D1")

    assert avertissement["regle"] == "R2"
    assert avertissement["date_retrait"] == "2024-06-30"
    assert avertissement["motif_retrait"] == "Suspension d'enregistrement"
    assert avertissement["source"] == "nomenclature"
    assert avertissement["pays"] == "DZ"


def test_r2_se_tait_sans_provenance_du_retrait():
    """Pas de source, pas d'avertissement : la regle du projet."""
    assert raisonnement.regle_r2(_graphe_retire(source_retrait=None), "D1") == []
    assert raisonnement.regle_r2(_graphe_retire(pays_retrait=""), "D1") == []


def test_r2_ne_deduit_jamais_un_retrait_du_code_statut():
    """``code_statut`` vaut F ou I -- fabrique ou importe, pas retire."""
    g = nx.MultiDiGraph()
    noeud = ajouter_noeud(g, MEDICAMENT, "D1")
    g.nodes[noeud].update(code_statut="I", source_retrait="nomenclature",
                          autorite_retrait=Authority.NOMENCLATURE, pays_retrait="DZ")

    assert raisonnement.regle_r2(g, "D1") == []
