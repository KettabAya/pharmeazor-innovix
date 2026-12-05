"""Le jeu de questions dit-il encore la verite sur le corpus ?

Mesure du 04/12/2026. Les trois references ecrites le 15/11/2026 pointaient
TOUTES le mauvais passage :

    Q010  PLANADIX CONFORT +   nom-produit-DZ-0033 -> PARACETAMOL CODEINE PHYSIOPHARM
    Q011  equivalents BIOPAMOX nom-equiv-EQ-0009   -> CO SARTEG (valsartan)
    Q012  DOLIRHUME            interaction-0072    -> ACIDE ACETYLSALICYLIQUE + NICORANDIL

Les identifiants du catalogue sont POSITIONNELS : ils suivent l'ordre des
groupes dans les tables. Quand le corpus est passe de 417 a 69 278 passages,
chaque identifiant a glisse vers un autre produit. Rien ne l'a signale --
l'identifiant existait toujours, il ne designait simplement plus la meme chose.

Une evaluation lancee dans cet etat aurait mesure la justesse des citations
contre le mauvais passage de reference : un systeme qui cite le BON passage
aurait ete compte en erreur.
"""

import json
from pathlib import Path

import pytest
import yaml

QUESTIONS = Path("eval/questions.yaml")
CORPUS = Path("data/processed/passages_all.jsonl")


@pytest.fixture(scope="module")
def jeu():
    return yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["questions"]


@pytest.fixture(scope="module")
def textes_du_corpus():
    """Les passages references, lus en UNE passe sur les 69 278."""
    if not CORPUS.exists():
        pytest.skip(
            f"{CORPUS} absent : lancer `python scripts/build_unified_index.py`"
        )
    voulus = set()
    for q in yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["questions"]:
        ref = q.get("reference_passage")
        if ref and ref != "TODO":
            voulus.add(str(ref))

    trouves = {}
    with CORPUS.open(encoding="utf-8") as fh:
        for ligne in fh:
            p = json.loads(ligne)
            pid = str(p.get("passage_id"))
            if pid in voulus:
                trouves[pid] = " ".join((p.get("text") or "").split())
    return trouves


def references_citables(jeu):
    return [q for q in jeu
            if q.get("reference_passage") and q["reference_passage"] != "TODO"]


class TestLesReferences:
    def test_chaque_passage_de_reference_existe(self, jeu, textes_du_corpus):
        manquants = [
            q["id"] for q in references_citables(jeu)
            if str(q["reference_passage"]) not in textes_du_corpus
        ]
        assert not manquants, f"references introuvables dans le corpus : {manquants}"

    def test_chaque_passage_porte_ses_ancres(self, jeu, textes_du_corpus):
        """L'ancre est ce qui distingue le BON passage de l'homonyme positionnel.

        Sans elle, un identifiant qui glisse reste valide : il existe, il est
        simplement devenu un autre produit.
        """
        echecs = []
        for q in references_citables(jeu):
            ancres = q.get("reference_ancres")
            if not ancres:
                continue
            texte = textes_du_corpus.get(str(q["reference_passage"]), "")
            for ancre in ancres:
                if ancre not in texte:
                    echecs.append(f"{q['id']} : {ancre!r} absent de "
                                  f"{q['reference_passage']}")
        assert not echecs, "\n".join(echecs)

    def test_toute_reference_citable_porte_des_ancres(self, jeu):
        """Une reference sans ancre peut glisser sans que rien ne le dise."""
        sans = [q["id"] for q in references_citables(jeu)
                if not q.get("reference_ancres")]
        assert not sans, (
            f"references sans ancre, donc non verifiables : {sans}. "
            "Ajouter reference_ancres : des bouts de texte propres a ce passage."
        )


class TestLaFormeDuJeu:
    def test_chaque_entree_attend_une_reponse_ou_un_comportement(self, jeu):
        """Une question sans l'un ni l'autre ne mesure rien."""
        vides = [
            q["id"] for q in jeu
            if "expected_behaviour" not in q
            and str(q.get("expected_answer", "TODO")) == "TODO"
            and not str(q.get("question", "")).count("[") # les modeles sont admis
        ]
        assert not vides, f"entrees qui ne mesurent rien : {vides}"

    def test_les_identifiants_sont_uniques(self, jeu):
        ids = [q["id"] for q in jeu]
        doubles = {i for i in ids if ids.count(i) > 1}
        assert not doubles, f"identifiants en double : {doubles}"
