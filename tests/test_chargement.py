"""Le corpus est lu une fois, pas une fois par question.

Mesure du 03/12/2026 sur les 69 035 passages de `passages_all.jsonl` (168 Mo) :

    construction de l'index BM25 : 20,3 s
    lecture des passages par id  :  3,8 s
    --> par question             : 24,1 s

`retrieve()` appelait les deux a chaque question. Un pharmacien -- ou un
enseignant devant une demonstration -- attendait donc vingt-quatre secondes
par question, dont pas une seule n'etait de la recherche : c'etait le meme
fichier relu et le meme index reconstruit a l'identique.

Les deux lectures sont desormais retenues. Le corpus est un fichier produit
par la chaine de construction, pas une donnee qui bouge pendant qu'on
repond ; le relire a chaque question ne corrigeait rien.
"""

import json

from pharmeazor.answer.pipeline import load_passages_by_id
from pharmeazor.retrieve.bm25 import load_passages_index


def _ecrire(chemin, passages):
    chemin.write_text(
        "\n".join(json.dumps(p, ensure_ascii=False) for p in passages),
        encoding="utf-8",
    )
    return chemin


class TestIndexRetenu:
    def test_le_meme_index_est_rendu_deux_fois(self, tmp_path):
        fichier = _ecrire(
            tmp_path / "p.jsonl", [{"passage_id": "a", "text": "paracetamol 500 mg"}]
        )
        assert load_passages_index(fichier) is load_passages_index(fichier)

    def test_deux_corpus_differents_ont_chacun_le_leur(self, tmp_path):
        un = _ecrire(tmp_path / "un.jsonl", [{"passage_id": "a", "text": "amoxicilline"}])
        deux = _ecrire(tmp_path / "deux.jsonl", [{"passage_id": "b", "text": "ramipril"}])
        assert load_passages_index(un) is not load_passages_index(deux)

    def test_l_index_retenu_cherche_toujours(self, tmp_path):
        """Retenir l'index ne doit pas retenir un index vide ou a moitie bati.

        Le corpus de ce test compte cinq passages, et non deux : BM25 pondere
        un terme par sa rarete, et sur deux documents ou le terme figure une
        fois, log((2-1+0,5)/(1+0,5)) = log(1) = 0. Tous les scores valent
        alors zero, `search` les ecarte, et le test echouerait sans que rien
        ne soit casse.
        """
        fichier = _ecrire(
            tmp_path / "p.jsonl",
            [
                {"passage_id": "a", "text": "Contre-indique chez l'insuffisant renal."},
                {"passage_id": "b", "text": "Posologie : un comprime par jour."},
                {"passage_id": "c", "text": "Effets indesirables : nausees, vertiges."},
                {"passage_id": "d", "text": "Interactions avec les anticoagulants."},
                {"passage_id": "e", "text": "Indique dans la douleur legere."},
            ],
        )
        load_passages_index(fichier)
        trouves = load_passages_index(fichier).search("posologie", top_k=1)
        assert trouves and trouves[0].passage_id == "b"


class TestPassagesRetenus:
    def test_la_meme_table_est_rendue_deux_fois(self, tmp_path):
        fichier = _ecrire(
            tmp_path / "p.jsonl", [{"passage_id": "a", "text": "paracetamol"}]
        )
        assert load_passages_by_id(fichier) is load_passages_by_id(fichier)

    def test_la_table_retenue_dit_la_verite(self, tmp_path):
        fichier = _ecrire(
            tmp_path / "p.jsonl",
            [{"passage_id": "a", "text": "x", "section_type": "posologie"}],
        )
        table = load_passages_by_id(fichier)
        assert table["a"]["section_type"] == "posologie"
