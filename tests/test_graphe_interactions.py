from pathlib import Path

import pytest

from pharmeazor.graphe import ontologie as o
from pharmeazor.graphe.interactions import (
    interactions_du_produit,
    niveau_depuis_texte,
    peupler_interactions,
    peupler_retraits,
    substances_hors_catalogue,
)
from pharmeazor.schemas import Authority, InteractionLevel

REF = Path(__file__).resolve().parents[1] / "data" / "reference"
INTER = REF / "interactions_40molecules.csv"
RETRAITS = REF / "retraits_40molecules.csv"

ENTETE = (
    "inn,brand_name,registration_no,substance_cible,type_cible,niveau,niveau_reconnu,"
    "risques,conduite_a_tenir,source_origine,source_relais,autorite_effective,url\n"
)


def _csv(tmp_path, lignes):
    p = tmp_path / "i.csv"
    p.write_text(ENTETE + "\n".join(lignes) + "\n", encoding="utf-8")
    return p


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Précaution d'emploi", 2),
        ("Association déconseillée", 3),
        ("Contre-indication", 4),
    ],
)
def test_niveaux_connus(texte, attendu):
    assert int(niveau_depuis_texte(texte)) == attendu
    assert niveau_depuis_texte(texte) == InteractionLevel(attendu)


@pytest.mark.parametrize("texte", ["", "À prendre en compte", "Contre indication grave"])
def test_niveau_inconnu_leve_une_erreur(texte):
    with pytest.raises(ValueError):
        niveau_depuis_texte(texte)


def test_ligne_sans_url_est_refusee(tmp_path):
    p = _csv(tmp_path, ["A,B,1,C,Substance,Contre-indication,oui,r,c,ANSM,x,Secondaire,"])
    with pytest.raises(ValueError):
        peupler_interactions(o.graphe_vide(), p)


def test_tri_du_plus_grave_au_moins_grave(tmp_path):
    p = _csv(
        tmp_path,
        [
            "SUB,M,1,X,Substance,Précaution d'emploi,oui,r,c,ANSM,x,Secondaire,u",
            "SUB,M,1,Y,Substance,Contre-indication,oui,r,c,ANSM,x,Secondaire,u",
            "SUB,M,1,Z,Classe,Association déconseillée,oui,r,c,ANSM,x,Secondaire,u",
        ],
    )
    g = o.graphe_vide()
    med = o.ajouter_noeud(g, o.MEDICAMENT, "DZ-0001", registration_no="1")
    sub = o.ajouter_noeud(g, o.SUBSTANCE, "SUB")
    o.ajouter_arete(g, o.CONTIENT, med, sub, source="t", autorite=4, pays="DZ")
    peupler_interactions(g, p)
    for depart in ("DZ-0001", med):
        niveaux = [int(d["niveau"]) for _, _, d in interactions_du_produit(g, depart)]
        assert niveaux == [4, 3, 2]


def test_noeud_catalogue_existant_n_est_pas_marque_thesaurus(tmp_path):
    p = _csv(tmp_path, ["SUB,M,1,X,Substance,Contre-indication,oui,r,c,ANSM,x,Secondaire,u"])
    g = o.graphe_vide()
    sub = o.ajouter_noeud(g, o.SUBSTANCE, "SUB", origine="catalogue")
    bilan = peupler_interactions(g, p)
    assert g.nodes[sub]["origine"] == "catalogue"
    assert g.number_of_nodes() == 2  
    assert sorted(d["origine"] for _, d in g.nodes(data=True)) == [
        "catalogue",
        "thesaurus",
    ]
    assert bilan["noeuds_thesaurus_crees"] == {o.SUBSTANCE: 1}


@pytest.mark.skipif(not INTER.exists(), reason="data/reference absent")
def test_interactions_reelles():
    g = o.graphe_vide()
    bilan = peupler_interactions(g, INTER)
    assert o.compter(g)[o.INTERAGIT_AVEC] == 1510
    assert bilan["par_niveau"][2] == 718
    assert bilan["par_niveau"][3] == 639
    assert bilan["par_niveau"][4] == 153
    assert sum(bilan["noeuds_thesaurus_crees"].values()) > 0
    print("Thesaurus nodes created:", bilan["noeuds_thesaurus_crees"])
    aretes = [d for _, _, d in g.edges(data=True) if d.get("type") == o.INTERAGIT_AVEC]
    vers_classe = [
        v for _, v, d in g.edges(data=True)
        if d.get("type") == o.INTERAGIT_AVEC and g.nodes[v]["type"] == o.CLASSE_ATC
    ]
    assert len(vers_classe) == 522
    assert all(d["url"] and d["source_origine"] and d["pays"] == "FR" for d in aretes)
    assert all(d["autorite_source_csv"] == "Secondaire" for d in aretes)
    assert all(d["autorite"] == Authority.PROFESSIONAL for d in aretes)


@pytest.mark.skipif(not RETRAITS.exists(), reason="data/reference absent")
def test_retraits_poses_comme_etat():
    import csv

    with RETRAITS.open(encoding="utf-8-sig", newline="") as f:
        regs = {r["registration_no"] for r in csv.DictReader(f)}
    g = o.graphe_vide()
    for i, reg in enumerate(sorted(regs)):
        o.ajouter_noeud(g, o.MEDICAMENT, f"DZ-{i:04d}", registration_no=reg)
    avant = g.number_of_nodes()
    bilan = peupler_retraits(g, RETRAITS)
    assert bilan["lignes_lues"] == 1007
    assert bilan["lignes_posees"] == 1007
    assert bilan["sans_noeud"] == []
    assert bilan["medicaments_retires"] == 1001
    assert len(regs) == 1001
    assert g.number_of_nodes() == avant
    assert all(d["retire"] is True for _, d in g.nodes(data=True))


def test_substances_hors_catalogue_est_une_vraie_difference(tmp_path):
    p = _csv(tmp_path, ["A,M,1,B,Substance,Contre-indication,oui,r,c,ANSM,x,Secondaire,u"])
    d = tmp_path / "d.csv"
    d.write_text("drug_id,inn\nDZ-1,A\n", encoding="utf-8")
    assert substances_hors_catalogue(p, d) == {"B"}


@pytest.mark.skipif(
    not (INTER.exists() and (REF / "drugs_40molecules.csv").exists()),
    reason="data/reference absent",
)
def test_difference_reelle_avec_le_catalogue():
    manquantes = substances_hors_catalogue(INTER, REF / "drugs_40molecules.csv")
    print("Substances citées hors catalogue:", len(manquantes))