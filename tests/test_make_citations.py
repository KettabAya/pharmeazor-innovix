"""Les citations que la chaine construit doivent etre de vraies citations.

Mesure du 03/12/2026. `answer()` tombait avant de rendre quoi que ce soit :

    Citation(passage=p, quote=p["text"])     # p est un dict
      -> self.quote not in self.passage.text
      -> AttributeError: 'dict' object has no attribute 'text'

`Citation` attend un `Passage`, pas un dictionnaire. Le repli ecrit a cote
n'y pouvait rien : il ne rattrape qu'un `TypeError`, et l'erreur est un
`AttributeError`. La chaine complete n'avait donc jamais abouti -- le cache
du modele n'en garde qu'un refus et une extraction, rien d'autre.

Deuxieme piege, a l'endroit meme de la reparation : `Provenance.country`
vaut << DZ >> par defaut. Construire la provenance sans lui passer le pays
ferait passer les 64 912 passages francais du corpus pour algeriens, et
`check_sources_algeriennes` -- le garde ecrit pour signaler une reponse qui
ne tient qu'a des sources etrangeres -- repondrait PASS a chaque fois.
"""

import datetime as _dt

from pharmeazor.answer.checks import Verdict, check_sources_algeriennes
from pharmeazor.answer.pipeline import _make_citations
from pharmeazor.schemas import Authority


def _passage(**extra):
    socle = {
        "passage_id": "p1",
        "doc_id": "doc-1",
        "text": "Contre-indique en cas d'hypersensibilite a l'amlodipine.",
        "source_id": "anpp_rcp",
        "country": "DZ",
        "authority": "4",
        "section_type": "contre_indications",
    }
    return {**socle, **extra}


class TestMakeCitations:
    def test_un_dictionnaire_de_passage_devient_une_citation(self):
        citations = _make_citations([_passage()])
        assert len(citations) == 1
        assert citations[0].passage.text == _passage()["text"]

    def test_la_citation_rend_le_texte_du_passage(self):
        # `Citation` refuse une citation qui n'est pas dans le passage : si
        # elle se construit, c'est que le texte est bien le sien.
        citations = _make_citations([_passage()])
        assert citations[0].quote in citations[0].passage.text

    def test_le_pays_du_passage_arrive_jusqu_a_la_provenance(self):
        citations = _make_citations([_passage(country="FR", source_id="ansm_bdpm")])
        assert citations[0].passage.provenance.country == "FR"

    def test_un_passage_francais_ne_devient_pas_algerien_par_defaut(self):
        # Le defaut de `Provenance` est DZ : il ne doit jamais s'appliquer a
        # un passage qui dit son pays.
        citations = _make_citations([_passage(country="FR")])
        assert citations[0].passage.provenance.country != "DZ"

    def test_le_rang_d_autorite_devient_un_rang_de_l_echelle(self):
        citations = _make_citations([_passage(authority="2")])
        assert citations[0].passage.provenance.authority == Authority.INSTITUTIONAL

    def test_un_rang_illisible_ne_fait_pas_tomber_la_chaine(self):
        citations = _make_citations([_passage(authority="n'importe quoi")])
        assert citations[0].passage.provenance.authority == Authority.DISCARDED

    def test_une_date_de_collecte_absente_ne_fait_pas_tomber_la_chaine(self):
        citations = _make_citations([_passage()])
        assert isinstance(citations[0].passage.provenance.collected_at, _dt.date)

    def test_la_date_de_collecte_est_lue_quand_elle_est_la(self):
        citations = _make_citations([_passage(collected_at="2026-11-25")])
        assert citations[0].passage.provenance.collected_at == _dt.date(2026, 11, 25)

    def test_les_substances_suivent_le_passage(self):
        citations = _make_citations([_passage(dci_bases=["AMLODIPINE"])])
        assert citations[0].passage.dci_bases == ("AMLODIPINE",)

    def test_un_passage_sans_texte_est_ecarte_plutot_que_fatal(self):
        # Mieux vaut une citation de moins qu'une reponse perdue.
        citations = _make_citations([_passage(), _passage(passage_id="p2", text="")])
        assert [c.passage.passage_id for c in citations] == ["p1"]


class TestGardeDesSourcesParLaVraieChaine:
    """Le garde des sources etrangeres, nourri par de vraies citations."""

    def test_des_sources_francaises_seules_sont_signalees(self):
        citations = _make_citations(
            [
                _passage(country="FR", source_id="ansm_bdpm"),
                _passage(passage_id="p2", country="FR", source_id="ansm_bdpm"),
            ]
        )
        assert check_sources_algeriennes(citations).verdict is Verdict.FLAG

    def test_une_source_algerienne_suffit_a_passer(self):
        citations = _make_citations(
            [
                _passage(country="FR", source_id="ansm_bdpm"),
                _passage(passage_id="p2", country="DZ", source_id="anpp_rcp"),
            ]
        )
        assert check_sources_algeriennes(citations).verdict is Verdict.PASS
