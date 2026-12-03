import json

import pytest

from pharmeazor.graphe.documents import (
    PAYS_INCONNU,
    citations_pour,
    interactions_algeriennes,
    normaliser_rubrique,
    peupler_documents,
    rang_autorite,
)
from pharmeazor.graphe.ontologie import MEDICAMENT, ajouter_noeud, compter, graphe_vide


def _doc(drug_id, source, autorite, pays, url):
    return {
        "drug_id": drug_id, "source_name": source, "authority": autorite,
        "country": pays, "url": url, "document_type": "RCP",
    }


def _fixtures(tmp_path, docs=None):
    docs = docs or [
        _doc("DZ-0001", "ANPP", 4, "DZ", "u1"),
        _doc("DZ-0001", "ANSM", 2, "FR", "u2"),
        _doc("DZ-0002", "X", 2, "", "u3"),
    ]
    passages = [
        ("P1", "DZ-0001", "interactions", "ANPP"),
        ("P2", "DZ-0001", "posologie", "ANPP"),
        ("P3", "DZ-0001", "Interactions médicamenteuses", "ANSM"),
        ("P4", "DZ-0002", "interactions", "X"),
        ("P5", "DZ-0001", "emballage", "ANPP"),
    ]
    lignes = [
        json.dumps({"passage_id": a, "drug_id": b, "section_type": c, "source_name": d})
        for a, b, c, d in passages
    ]
    (tmp_path / "docs.json").write_text(json.dumps(docs), encoding="utf-8")
    (tmp_path / "p.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    g = graphe_vide()
    for d in ("DZ-0001", "DZ-0002"):
        ajouter_noeud(g, MEDICAMENT, d)
    return g, tmp_path / "docs.json", tmp_path / "p.jsonl"


def test_rapport_et_repartition(tmp_path):
    g, d, p = _fixtures(tmp_path)
    r = peupler_documents(g, d, p)
    assert r["documents"] == 3 and r["relies"] == 3 and not r["orphelins"]
    assert r["repartition"] == {"DZ": 1, "FR": 1, PAYS_INCONNU: 1}
    assert r["rubriques_ignorees"] == {"emballage": 1}
    assert compter(g)["Document"] == 3 and compter(g)["DECRIT_PAR"] == r["aretes"]


def test_algerien_en_premier(tmp_path):
    g, d, p = _fixtures(tmp_path)
    peupler_documents(g, d, p)
    c = citations_pour(g, "DZ-0001", "interactions")
    assert [x["passage_id"] for x in c] == ["P1", "P3"] and c[0]["pays"] == "DZ"
    assert list(interactions_algeriennes(g)) == ["DZ-0001"]


def test_pays_vide_jamais_dz(tmp_path):
    g, d, p = _fixtures(tmp_path)
    r = peupler_documents(g, d, p)
    assert len(r["sans_pays"]) == 1
    assert citations_pour(g, "DZ-0002", "interactions")[0]["pays"] == PAYS_INCONNU


def test_orphelin_signale(tmp_path):
    docs = [_doc("DZ-9999", "S", 1, "FR", "u")]
    g, d, p = _fixtures(tmp_path, docs)
    assert peupler_documents(g, d, p)["orphelins"] == ["DOC-001"]


def test_autorite_inconnue_leve():
    with pytest.raises(ValueError):
        rang_autorite("n'importe quoi")
    with pytest.raises(ValueError):
        rang_autorite(None)


def test_normaliser_rubrique():
    assert normaliser_rubrique("Contre-indications") == "contre_indications"
    assert normaliser_rubrique("effets_indésirables") == "effets_indesirables"
    assert normaliser_rubrique("xyz") is None


def test_index_en_dict_et_autorite_hors_echelle(tmp_path):
    from pharmeazor.graphe.documents import charger_documents

    f = tmp_path / "idx.json"
    fiche = {"doc_a": {"drug_id": "DZ-0001", "authority": 4}}
    f.write_text(json.dumps(fiche), encoding="utf-8")
    assert charger_documents(f)[0]["document_id"] == "doc_a"
    with pytest.raises(ValueError):
        rang_autorite(5)


def test_documents_qui_partagent_drug_et_source(tmp_path):
    docs = [
        _doc("DZ-0631", "ansm_bdpm", 2, "FR", "u1") | {"document_id": "asp_notice"},
        _doc("DZ-0631", "ansm_bdpm", 2, "FR", "u2") | {"document_id": "asp_rcp"},
    ]
    passages = [
        ("asp_rcp::interactions::0", "interactions"),
        ("asp_notice::posologie::0", "posologie"),
        ("orphelin::0", "posologie"),
    ]
    (tmp_path / "d.json").write_text(json.dumps(docs), encoding="utf-8")
    lignes = [
        json.dumps({"passage_id": a, "drug_id": "DZ-0631", "section_type": b,
                    "source_name": "ansm_bdpm"})
        for a, b in passages
    ]
    (tmp_path / "p.jsonl").write_text("\n".join(lignes), encoding="utf-8")
    g = graphe_vide()
    ajouter_noeud(g, MEDICAMENT, "DZ-0631")
    r = peupler_documents(g, tmp_path / "d.json", tmp_path / "p.jsonl")
    assert r["passages_non_rattaches"] == 1
    assert [c["document"] for c in citations_pour(g, "DZ-0631", "interactions")] == ["asp_rcp"]
    assert [c["document"] for c in citations_pour(g, "DZ-0631", "posologie")] == ["asp_notice"]


def test_officiel_sans_pays_signale_et_exclu(tmp_path):
    docs = [_doc("DZ-0024", "anpp_rcp", 4, "", "")]
    g, d, p = _fixtures(tmp_path, docs)
    ajouter_noeud(g, MEDICAMENT, "DZ-0024")
    (tmp_path / "p.jsonl").write_text(
        json.dumps({"passage_id": "P9", "drug_id": "DZ-0024",
                    "section_type": "interactions", "source_name": "anpp_rcp"}),
        encoding="utf-8",
    )
    r = peupler_documents(g, d, p)
    assert r["officiels_sans_pays"] == ["DOC-001"]
    assert interactions_algeriennes(g) == {}
    assert list(interactions_algeriennes(g, inclure_pays_inconnu=True)) == ["DZ-0024"]
