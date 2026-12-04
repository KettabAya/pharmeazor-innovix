"""La fusion des deux voies de recherche : BM25 et les vecteurs.

Pourquoi ces tests existent
---------------------------
Mesure du 04/12/2026 : aucun test ne passait par `retrieve()` avec la voie
dense active. Or `HYBRIDE = True` dans le code, et l'environnement du projet
(`.venv`) n'a pas `sentence-transformers` : `load_emb_index()` rend alors None
et `retrieve()` retombe sur BM25 **sans rien dire**. Une mesure lancee dans un
environnement et relue dans l'autre comparait donc deux recherches
differentes, sans que rien ne le signale.

Ces tests n'ont besoin ni du modele ni des 69 278 passages : ils remplacent la
voie dense par une liste connue. C'est la fusion qu'ils verifient, pas
l'encodage -- et c'est la fusion qui a eu un defaut.
"""

import pytest

from pharmeazor.answer import pipeline


class FauxResultat:
    """Ce que rend `load_passages_index().search()` : un id et un score."""

    def __init__(self, passage_id: str, score: float):
        self.passage_id = passage_id
        self.score = score


class FauxIndex:
    def __init__(self, resultats: list[FauxResultat]):
        self._resultats = resultats
        self.questions_vues: list[str] = []

    def search(self, question: str, top_k: int = 5):
        self.questions_vues.append(question)
        return self._resultats[:top_k]


def passage(pid: str, texte: str, section: str = "contre_indications", **extra) -> dict:
    base = {
        "passage_id": pid,
        "text": texte,
        "section_type": section,
        "country": "FR",
        "authority": 4,
        "dci_bases": ["PARACETAMOL"],
    }
    base.update(extra)
    return base


@pytest.fixture
def deux_voies(monkeypatch):
    """Trois passages : un vu par BM25 seul, un par les vecteurs seuls, un par les deux."""
    passages = {
        "p-lex": passage("p-lex", "Contre-indications : hypersensibilite au paracetamol."),
        "p-dense": passage("p-dense", "Ne pas utiliser en cas d'atteinte hepatique grave."),
        "p-deux": passage("p-deux", "Contre-indique en cas d'insuffisance hepatique severe."),
    }

    index = FauxIndex([FauxResultat("p-lex", 9.0), FauxResultat("p-deux", 3.0)])

    monkeypatch.setattr(pipeline, "load_passages_index", lambda: index)
    monkeypatch.setattr(pipeline, "load_passages_by_id", lambda: passages)
    # Non-None : c'est ce que `retrieve` teste pour decider d'utiliser la voie dense.
    monkeypatch.setattr(pipeline, "load_emb_index", lambda: object())
    monkeypatch.setattr(
        pipeline,
        "recherche_dense",
        lambda question, drug_ids, substances, k: [("p-dense", 0.91), ("p-deux", 0.88)],
    )
    monkeypatch.setattr(pipeline, "rubrique_demandee", lambda question: None)
    return passages, index


class TestLesDeuxVoiesSeRejoignent:
    def test_la_voie_dense_apporte_ce_que_bm25_n_a_pas(self, deux_voies):
        """Tout l'interet de l'hybride : BM25 n'a jamais vu p-dense."""
        trouves = pipeline.retrieve("atteinte du foie", [], top_k=5, hybride=True)
        ids = {p["passage_id"] for p in trouves}
        assert "p-dense" in ids, "la voie dense n'a rien apporte"
        assert ids == {"p-lex", "p-dense", "p-deux"}

    def test_le_passage_trouve_par_les_deux_voies_passe_devant(self, deux_voies):
        """RRF additionne les deux rangs : etre trouve deux fois doit payer.

        p-deux est deuxieme des deux cotes -- 1/62 + 1/62 -- contre p-lex qui
        est premier d'un seul cote, 1/61. La somme l'emporte sur le meilleur
        rang unique, et c'est exactement ce que la fusion par rangs promet.
        """
        trouves = pipeline.retrieve("atteinte du foie", [], top_k=5, hybride=True)
        assert trouves[0]["passage_id"] == "p-deux"

    def test_chaque_passage_dit_de_quelle_voie_il_vient(self, deux_voies):
        """Sans ces deux champs, on ne peut pas savoir ce qui a trouve quoi."""
        par_id = {p["passage_id"]: p for p in pipeline.retrieve(
            "atteinte du foie", [], top_k=5, hybride=True
        )}
        assert par_id["p-lex"]["score_bm25"] == 9.0
        assert par_id["p-lex"]["score_dense"] is None
        assert par_id["p-dense"]["score_bm25"] is None
        assert par_id["p-dense"]["score_dense"] == 0.91
        assert par_id["p-deux"]["score_bm25"] == 3.0
        assert par_id["p-deux"]["score_dense"] == 0.88


class TestLeRepliSurBm25:
    def test_sans_index_dense_on_retombe_sur_bm25(self, deux_voies, monkeypatch):
        """C'est le repli silencieux : il doit au moins etre teste.

        `load_emb_index()` rend None quand `sentence-transformers` est absent
        ou quand `embeddings.npy` n'a pas ete construit. `retrieve` rend alors
        exactement ce que rend `retrieve_bm25`, sans la voie dense.
        """
        monkeypatch.setattr(pipeline, "load_emb_index", lambda: None)
        appels = []
        monkeypatch.setattr(
            pipeline,
            "recherche_dense",
            lambda *a, **k: appels.append(a) or [],
        )

        trouves = pipeline.retrieve("atteinte du foie", [], top_k=5, hybride=True)

        assert appels == [], "la voie dense a ete appelee sans index"
        assert "p-dense" not in {p["passage_id"] for p in trouves}

    def test_hybride_desactive_n_appelle_pas_la_voie_dense(self, deux_voies, monkeypatch):
        appels = []
        monkeypatch.setattr(
            pipeline,
            "recherche_dense",
            lambda *a, **k: appels.append(a) or [],
        )
        trouves = pipeline.retrieve("atteinte du foie", [], top_k=5, hybride=False)
        assert appels == []
        assert "p-dense" not in {p["passage_id"] for p in trouves}


class TestLeFiltreDuCatalogueCouvreLaVoieDense:
    """La regression du 04/12/2026, celle qui a vraiment eu lieu.

    Le filtre qui ecarte les lignes de catalogue d'une question clinique etait
    applique dans la seule boucle lexicale. Les lignes arrivees par les
    vecteurs passaient donc au travers : la question << indications
    therapeutiques du bisoprolol >> rendait trois lignes de nomenclature.
    """

    @pytest.fixture
    def catalogue_par_les_vecteurs(self, monkeypatch):
        passages = {
            "p-clinique": passage("p-clinique", "Contre-indique en cas d'allergie."),
            "p-catalogue": passage(
                "p-catalogue",
                "DOLIPRANE 500MG comprime, enregistre en Algerie.",
                section="produit",
                country="DZ",
                authority=3,
            ),
        }
        index = FauxIndex([FauxResultat("p-clinique", 5.0)])
        monkeypatch.setattr(pipeline, "load_passages_index", lambda: index)
        monkeypatch.setattr(pipeline, "load_passages_by_id", lambda: passages)
        monkeypatch.setattr(pipeline, "load_emb_index", lambda: object())
        # La ligne de catalogue n'arrive QUE par les vecteurs.
        monkeypatch.setattr(
            pipeline,
            "recherche_dense",
            lambda question, drug_ids, substances, k: [("p-catalogue", 0.95)],
        )
        return passages

    def test_une_ligne_de_catalogue_venue_des_vecteurs_est_ecartee(
        self, catalogue_par_les_vecteurs, monkeypatch
    ):
        monkeypatch.setattr(
            pipeline, "rubrique_demandee", lambda question: "contre_indications"
        )
        trouves = pipeline.retrieve(
            "contre-indications du doliprane", [], top_k=5, hybride=True
        )
        ids = {p["passage_id"] for p in trouves}
        assert "p-catalogue" not in ids, "la ligne de catalogue est passee par les vecteurs"
        assert "p-clinique" in ids

    def test_sans_rubrique_clinique_le_catalogue_a_le_droit_de_remonter(
        self, catalogue_par_les_vecteurs, monkeypatch
    ):
        """Le filtre ne doit pas devenir une interdiction generale.

        Une question sur les equivalents ou sur l'enregistrement d'un produit a
        besoin de ces lignes-la : ce sont les seules sources algeriennes.
        """
        monkeypatch.setattr(pipeline, "rubrique_demandee", lambda question: None)
        trouves = pipeline.retrieve("doliprane en algerie", [], top_k=5, hybride=True)
        assert "p-catalogue" in {p["passage_id"] for p in trouves}


class TestLesPassagesIllisibles:
    """Un OCR rate ne doit pas atteindre le modele.

    Mesure du 04/12/2026 : les cinq passages les plus bruites des 69 278
    viennent tous de `paracetamol_doliprane_2.4_notice`, l'OCR d'une photo de
    notice papier. Les deux pires sont une table de doses pediatriques par
    poids ou << ml >> est devenu << mt >> et les milligrammes sont illisibles.
    """

    TABLE_DETRUITE = (
        "60 mg de 5 - 6 kg paracetamol 2.5 ml de suspension ~!~a~'ad~ol 7 - 8 kg "
        "90 mg de paracetamol 3.75ml de suspension ~~~a~e'ad~ol 5 ml de 9 -10 kg "
        "~~~a~e'adri;ol suspension ~:~a~e'~~ol 1 -13 kg ~~~a~e':~ol 6.25 ml"
    )

    FREQUENCES_D_UN_RCP = (
        "Les frequences sont definies par : Tres frequent (>= 1/10) ; Frequent "
        "(>= 1/100, < 1/10) ; Peu frequent (>= 1/1 000, < 1/100) ; Rare "
        "(>= 1/10 000, < 1/1 000) ; Tres rare (< 1/10 000)."
    )

    def test_la_table_de_doses_detruite_est_illisible(self):
        assert pipeline._illisible({"text": self.TABLE_DETRUITE}) is True

    def test_les_frequences_d_un_rcp_restent_lisibles(self):
        """`<` et `>` sont du texte normal, pas du bruit.

        Si on les comptait comme bruit, cette phrase -- qui figure dans tous
        les RCP -- serait ecartee, et avec elle les effets indesirables.
        """
        assert pipeline._illisible({"text": self.FREQUENCES_D_UN_RCP}) is False

    def test_un_texte_court_n_est_jamais_juge(self):
        """Sur 20 caracteres, un seul tilde ferait 5 % : le ratio ne dit rien."""
        assert pipeline._illisible({"text": "Dose ~ 500 mg"}) is False

    def test_un_passage_illisible_venu_des_vecteurs_est_ecarte(self, monkeypatch):
        """Le meme piege que le catalogue : il doit etre filtre dans la fusion."""
        passages = {
            "p-bon": passage("p-bon", "Posologie : 15 mg par kilo toutes les 6 heures."),
            "p-ocr": passage("p-ocr", self.TABLE_DETRUITE, section="posologie"),
        }
        index = FauxIndex([FauxResultat("p-bon", 5.0)])
        monkeypatch.setattr(pipeline, "load_passages_index", lambda: index)
        monkeypatch.setattr(pipeline, "load_passages_by_id", lambda: passages)
        monkeypatch.setattr(pipeline, "load_emb_index", lambda: object())
        monkeypatch.setattr(pipeline, "rubrique_demandee", lambda question: None)
        monkeypatch.setattr(
            pipeline,
            "recherche_dense",
            lambda question, drug_ids, substances, k: [("p-ocr", 0.97)],
        )

        trouves = pipeline.retrieve("dose pour un enfant", [], top_k=5, hybride=True)
        ids = {p["passage_id"] for p in trouves}
        assert "p-ocr" not in ids, "une table de doses illisible a atteint le modele"
        assert "p-bon" in ids

    def test_un_passage_illisible_venu_de_bm25_est_ecarte(self, monkeypatch):
        passages = {"p-ocr": passage("p-ocr", self.TABLE_DETRUITE, section="posologie")}
        index = FauxIndex([FauxResultat("p-ocr", 9.0)])
        monkeypatch.setattr(pipeline, "load_passages_index", lambda: index)
        monkeypatch.setattr(pipeline, "load_passages_by_id", lambda: passages)
        monkeypatch.setattr(pipeline, "load_emb_index", lambda: None)
        monkeypatch.setattr(pipeline, "rubrique_demandee", lambda question: None)

        trouves = pipeline.retrieve("dose pour un enfant", [], top_k=5, hybride=True)
        assert trouves == []


class TestLesTableauxDisloques:
    """Un tableau de doses dont les colonnes ont glisse.

    Mesure du 04/12/2026 : interroge sur un enfant de 10 kg, le systeme a
    repondu << 96 mg, soit 5 ml >>. C'est ce que le document dit -- et c'est un
    cinquieme de moins que la dose, parce que la colonne des milligrammes a
    glisse d'une ligne a l'extraction. Le produit titre 24 mg/ml, donc 5 ml
    font 120 mg.
    """

    TABLEAU_DU_RCP = (
        ". quotidienne 3 - 6 mois 5 - 6 kg 72 mg de 3 ml de suspension 360 mg de "
        "paracetamol 6 - 12 mois 7 - 8 kg paracetamol 4 ml de suspension 420 mg de "
        "paracetamol 1 - 2 ans 9 - 10 kg 96 mg de 5 ml de suspension 540 mg"
    )

    POSOLOGIE_REDIGEE = (
        "PARACETAMOL ACCORD 500 mg, comprime secable - posologie. Chez l'enfant : "
        "De 6 a 9 ans (22-30kg) : La posologie est de 1 demi comprime par prise, "
        "renouvelable 4 a 6 fois sur 24h."
    )

    def test_le_tableau_decale_est_reconnu(self):
        assert pipeline._tableau_disloque({"text": self.TABLEAU_DU_RCP}) is True

    def test_une_posologie_redigee_avec_un_poids_reste_citable(self):
        """Le vrai risque du filtre : faire taire une posologie correcte.

        Ce passage porte lui aussi une tranche de poids et un dosage en mg, et
        il est juste. C'est pourquoi le filtre ne compte pas les tranches de
        poids mais cherche deux cellules collees -- << 96 mg de 5 ml >>.
        """
        assert pipeline._tableau_disloque({"text": self.POSOLOGIE_REDIGEE}) is False

    def test_une_phrase_de_posologie_ordinaire_passe(self):
        assert pipeline._tableau_disloque(
            {"text": "15 mg/kg toutes les 6 heures, soit 72 mg pour un enfant de 5 kg"}
        ) is False

    def test_le_tableau_decale_n_atteint_pas_le_modele(self, monkeypatch):
        passages = {
            "p-table": passage("p-table", self.TABLEAU_DU_RCP, section="posologie"),
            "p-redige": passage("p-redige", self.POSOLOGIE_REDIGEE, section="posologie"),
        }
        index = FauxIndex([FauxResultat("p-table", 9.0), FauxResultat("p-redige", 4.0)])
        monkeypatch.setattr(pipeline, "load_passages_index", lambda: index)
        monkeypatch.setattr(pipeline, "load_passages_by_id", lambda: passages)
        monkeypatch.setattr(pipeline, "load_emb_index", lambda: object())
        monkeypatch.setattr(pipeline, "rubrique_demandee", lambda question: None)
        monkeypatch.setattr(
            pipeline,
            "recherche_dense",
            lambda question, drug_ids, substances, k: [("p-table", 0.99)],
        )

        trouves = pipeline.retrieve("dose pour 10 kg", [], top_k=5, hybride=True)
        ids = {p["passage_id"] for p in trouves}
        assert "p-table" not in ids, "le tableau decale a atteint le modele"
        assert "p-redige" in ids, "la posologie correcte a ete emportee avec lui"


class TestLeGrapheDuPipeline:
    """Le graphe que le pipeline donne aux regles doit etre le graphe COMPLET.

    Mesure du 04/12/2026 : `peupler_retraits` n'etait appelee que par les
    tests. R2 -- << avertir si le medicament est retire >> -- ne pouvait donc
    jamais se declencher dans le pipeline, quelles que soient les donnees,
    puisque aucun noeud ne portait `source_retrait`. Une regle ecrite et jamais
    branchee ne se voit pas : elle rend 0, exactement comme une regle branchee
    que les donnees ne declenchent pas.
    """

    def test_les_trois_peuplements_sont_appeles(self, monkeypatch):
        # `_charger_graphe_connaissances` porte @lru_cache(maxsize=1) : sans ce
        # vidage, le test depend de ce qui a tourne avant lui -- si un autre
        # test a deja construit le graphe, la fonction rend le cache sans rien
        # appeler, et la liste reste vide pour une raison qui n'a rien a voir
        # avec le branchement qu'on verifie.
        pipeline._charger_graphe_connaissances.cache_clear()
        appeles = []

        import pharmeazor.graphe.documents as documents
        import pharmeazor.graphe.interactions as interactions
        import pharmeazor.graphe.noeuds as noeuds

        monkeypatch.setattr(noeuds, "peupler", lambda *a, **k: appeles.append("noeuds"))
        monkeypatch.setattr(
            interactions, "peupler_interactions",
            lambda *a, **k: appeles.append("interactions"),
        )
        monkeypatch.setattr(
            interactions, "peupler_retraits",
            lambda *a, **k: appeles.append("retraits"),
        )
        monkeypatch.setattr(
            documents, "peupler_documents",
            lambda *a, **k: appeles.append("documents"),
        )

        pipeline._charger_graphe_connaissances()
        # Le cache garde le graphe bidon de ce test ; on le vide pour les suivants.
        pipeline._charger_graphe_connaissances.cache_clear()

        assert "retraits" in appeles, "R2 ne peut pas se declencher sans peupler_retraits"
        assert appeles == ["noeuds", "interactions", "retraits", "documents"]
