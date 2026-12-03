"""Quand la question nomme une rubrique, cette rubrique est representee.

Mesure du 03/12/2026, sur la question brute et sans rien injecter :

    contre_indications : 0/3
    effets_indesirables: 1/3
    indications        : 3/3
    posologie          : 3/3
    interactions       : 3/3

Diagnostic de l'echec, sur « What are the contraindications of DOLIPRANE
2.4%? » :

    rubrique lue dans la question                 : contre_indications  (ok)
    passages contre_indications de DOLIPRANE      : 598
    les memes dans le BM25 top-200                : 0
    les memes dans le BM25 top-2000               : 0
    passages du corpus portant « contre-indication »  : 339
    passages du corpus portant « contraindication »   : 0

Les questions sont en anglais, le corpus en francais. BM25 compare des mots :
« contraindications » et « contre-indications » n'en partagent aucun, les
598 passages notent zero, et `search` ecarte tout score nul. `POIDS_RUBRIQUE`
ne pouvait rien y faire -- un poids ne remonte que ce qui est deja candidat.

La question, elle, est structuree : un produit et une rubrique. Le corpus
l'est aussi -- chaque passage porte son `section_type`. On y repond donc par
la structure et non par les mots : les passages du produit qui appartiennent
a la rubrique demandee deviennent candidats, classes par rang d'autorite,
l'officiel algerien d'abord.

Ce n'est pas l'adaptateur de mots-cles que l'enseignant demande de ne pas
ajuster sur le jeu de test : aucune requete n'est reecrite, aucun mot n'est
ajoute. `RUBRIQUES` existait deja et vient de la structure du RCP, les memes
cinq rubriques dans tous les documents.

Le complement est prudent : il ne retire jamais un passage de la rubrique
demandee, et n'intervient pas quand la recherche en a deja trouve assez.
"""

import pytest

from pharmeazor.answer.pipeline import (
    PLACES_RESERVEES,
    completer_la_rubrique,
    passages_de_la_rubrique,
)


def _p(pid, section, autorite=3, drug="DZ-0001"):
    return {
        "passage_id": pid,
        "section_type": section,
        "authority": str(autorite),
        "drug_id": drug,
        "text": f"{section} {pid}",
    }


class TestPassagesDeLaRubrique:
    @staticmethod
    def _corpus():
        return {
            "a": _p("a", "contre_indications", autorite=2),
            "b": _p("b", "contre_indications", autorite=5),
            "c": _p("c", "contre_indications", autorite=3),
            "d": _p("d", "posologie", autorite=5),
            "e": _p("e", "contre_indications", autorite=5, drug="DZ-9999"),
        }

    def test_l_autorite_la_plus_haute_vient_en_tete(self):
        # La regle du projet : l'officiel algerien d'abord, l'etranger ensuite.
        trouves = passages_de_la_rubrique(
            self._corpus(), "contre_indications", ["DZ-0001"], []
        )
        assert [p["passage_id"] for p in trouves] == ["b", "c", "a"]

    def test_une_autre_rubrique_n_est_jamais_prise(self):
        trouves = passages_de_la_rubrique(
            self._corpus(), "contre_indications", ["DZ-0001"], []
        )
        assert all(p["section_type"] == "contre_indications" for p in trouves)

    def test_un_autre_produit_n_est_jamais_pris(self):
        trouves = passages_de_la_rubrique(
            self._corpus(), "contre_indications", ["DZ-0001"], []
        )
        assert "e" not in [p["passage_id"] for p in trouves]

    def test_un_passage_sans_identifiant_passe_par_sa_substance(self):
        corpus = {
            "x": {
                "passage_id": "x",
                "section_type": "contre_indications",
                "dci_bases": ["PARACETAMOL"],
                "authority": "2",
                "text": "x",
            }
        }
        trouves = passages_de_la_rubrique(
            corpus, "contre_indications", ["DZ-0001"], ["PARACETAMOL"]
        )
        assert [p["passage_id"] for p in trouves] == ["x"]


class TestCompleterLaRubrique:
    def test_la_recherche_qui_a_deja_trouve_n_est_pas_touchee(self):
        """Rien de mieux a proposer : le classement de la recherche tient.

        Ce test demandait au depart qu'une rubrique pleine ne soit JAMAIS
        touchee, le candidat fut-il mieux classe. C'etait trop : mesure du
        03/12/2026, cinq passages francais de rang 2 evincaient ainsi
        l'unique passage d'indications du RCP officiel algerien, de rang 4.
        Ce que la recherche a trouve tient donc tant qu'aucun candidat ne la
        surclasse -- et c'est ce que ce test verifie maintenant.
        """
        retenus = [_p(str(i), "contre_indications", autorite=3) for i in range(5)]
        candidats = [_p("neuf", "contre_indications", autorite=3)]
        assert (
            completer_la_rubrique(retenus, candidats, "contre_indications", 5) is retenus
        )

    def test_une_rubrique_absente_est_completee(self):
        retenus = [_p(str(i), "posologie") for i in range(5)]
        candidats = [_p(f"ci{i}", "contre_indications", autorite=5) for i in range(4)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        ajoutes = [p for p in sortie if p["section_type"] == "contre_indications"]
        assert len(ajoutes) == PLACES_RESERVEES

    def test_la_rubrique_demandee_vient_en_tete(self):
        retenus = [_p(str(i), "posologie") for i in range(5)]
        candidats = [_p("ci", "contre_indications", autorite=5)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        assert sortie[0]["passage_id"] == "ci"

    def test_l_algerien_officiel_passe_devant_le_francais(self):
        """Deux classements qu'on ne peut pas comparer : l'autorite tranche.

        Les passages trouves par la recherche portent un score BM25 ; ceux
        ajoutes par la structure n'en ont aucun. Mettre simplement les
        premiers devant affichait, sur << contre-indications du MIBRAL >>,
        deux notices francaises de rang 2 en [1] et [2] et le RCP officiel
        algerien de rang 4 en [3] -- l'inverse de << le rang superieur
        l'emporte >>.

        Dans le groupe de la rubrique demandee, c'est donc l'autorite qui
        ordonne, puisque aucun score n'y est comparable.
        """
        retenus = [_p("fr1", "contre_indications", autorite=2)] + [
            _p(str(i), "posologie") for i in range(4)
        ]
        candidats = [_p("dz", "contre_indications", autorite=4)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        assert [p["passage_id"] for p in sortie[:2]] == ["dz", "fr1"]

    def test_une_autre_rubrique_reste_apres_celle_demandee(self):
        retenus = [_p("po", "posologie", autorite=4)]
        candidats = [_p("ci", "contre_indications", autorite=2)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        assert [p["passage_id"] for p in sortie] == ["ci", "po"]

    def test_une_rubrique_pleine_mais_moins_autorisee_est_quand_meme_completee(self):
        """Le cas mesure le 03/12/2026 sur << indications du MIBRAL >>.

        La recherche rendait cinq passages d'indications, tous francais de
        rang 2. Le compte de la rubrique etait donc plein, le complement ne se
        declenchait pas -- et l'unique passage d'indications du RCP officiel
        algerien, de rang 4, restait dehors. Le modele a repondu qu'il n'avait
        rien trouve, devant cinq notices parlant d'autres marques.

        Le corpus explique le decor : le RCP officiel algerien ne compte que
        trois documents et 282 passages, dont UN SEUL d'indications pour le
        MIBRAL. Raison de plus pour qu'il ne soit pas evince.

        Une rubrique pleine ne suffit donc pas : elle doit etre pleine de
        passages au moins aussi autorises que le meilleur disponible.
        """
        retenus = [_p(f"fr{i}", "contre_indications", autorite=2) for i in range(5)]
        candidats = [_p("dz", "contre_indications", autorite=4)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        assert sortie[0]["passage_id"] == "dz"

    def test_une_rubrique_pleine_et_bien_classee_n_est_pas_touchee(self):
        # Rien de mieux a proposer : on ne defait pas le classement.
        retenus = [_p(f"dz{i}", "contre_indications", autorite=4) for i in range(5)]
        candidats = [_p("autre", "contre_indications", autorite=4)]
        assert (
            completer_la_rubrique(retenus, candidats, "contre_indications", 5) is retenus
        )

    def test_le_document_du_produit_demande_passe_devant_un_rang_superieur(self):
        """Le cas mesure le 03/12/2026 sur << indications du BIOPAMOX >>.

        Le corpus porte 36 passages d'indications du BIOPAMOX, algeriens, de
        la source pharmnet, de rang 1. La recherche rendait des notices
        francaises de rang 2 -- sur d'AUTRES marques d'amoxicilline. Classer
        par le rang seul gardait les notices etrangeres et laissait dehors le
        document algerien du produit demande : le systeme refusait de repondre
        a une question a laquelle le corpus repond.

        << etrangeres : complement, jamais substitut >>.
        """
        retenus = [_p(f"fr{i}", "indications", autorite=2, drug="") for i in range(5)]
        candidats = [_p("dz", "indications", autorite=1, drug="DZ-0752")]
        sortie = completer_la_rubrique(
            retenus, candidats, "indications", 5, ["DZ-0752"]
        )
        assert sortie[0]["passage_id"] == "dz"

    def test_les_passages_etrangers_restent_derriere(self):
        # Complement, pas substitut : rien n'est retire de la rubrique.
        retenus = [_p(f"fr{i}", "indications", autorite=2, drug="") for i in range(4)]
        candidats = [_p("dz", "indications", autorite=1, drug="DZ-0752")]
        sortie = completer_la_rubrique(
            retenus, candidats, "indications", 5, ["DZ-0752"]
        )
        assert [p["passage_id"] for p in sortie] == ["dz", "fr0", "fr1", "fr2", "fr3"]

    def test_entre_documents_du_meme_produit_le_rang_tranche(self):
        retenus = [_p("bas", "indications", autorite=1, drug="DZ-0752")]
        candidats = [_p("haut", "indications", autorite=4, drug="DZ-0752")]
        sortie = completer_la_rubrique(
            retenus, candidats, "indications", 5, ["DZ-0752"]
        )
        assert [p["passage_id"] for p in sortie[:2]] == ["haut", "bas"]

    def test_sans_identifiant_demande_le_rang_tranche_comme_avant(self):
        retenus = [_p("fr", "indications", autorite=2, drug="")]
        candidats = [_p("dz", "indications", autorite=4, drug="DZ-0752")]
        sortie = completer_la_rubrique(retenus, candidats, "indications", 5)
        assert sortie[0]["passage_id"] == "dz"

    def test_la_reponse_ne_depasse_jamais_le_nombre_demande(self):
        retenus = [_p(str(i), "posologie") for i in range(5)]
        candidats = [_p(f"ci{i}", "contre_indications") for i in range(4)]
        assert len(completer_la_rubrique(retenus, candidats, "contre_indications", 5)) == 5

    def test_la_rubrique_pleine_ne_fait_pas_deborder_la_reponse(self):
        """Mesure du 03/12/2026 : six questions du jeu depassaient top_k.

        La rubrique retenue etait pleine, le complement ajoutait par-dessus,
        et rien ne coupait. Sur << posologie du BIOPAMOX >>, trois passages
        algeriens du produit etaient ajoutes devant cinq notices francaises
        deja retenues : huit citations affichees pour top_k=5.

        `top_k` est une borne, pas un souhait.
        """
        retenus = [_p(f"fr{i}", "posologie", autorite=2, drug="") for i in range(5)]
        candidats = [_p(f"dz{i}", "posologie", autorite=1, drug="DZ-0752") for i in range(3)]
        sortie = completer_la_rubrique(retenus, candidats, "posologie", 5, ["DZ-0752"])
        assert len(sortie) == 5

    def test_ce_qui_est_coupe_est_l_etranger_le_moins_autorise(self):
        # Complement : l'etranger occupe les places qui restent, pas l'inverse.
        retenus = [_p(f"fr{i}", "posologie", autorite=2, drug="") for i in range(5)]
        candidats = [_p(f"dz{i}", "posologie", autorite=1, drug="DZ-0752") for i in range(3)]
        sortie = completer_la_rubrique(retenus, candidats, "posologie", 5, ["DZ-0752"])
        ids = [p["passage_id"] for p in sortie]
        assert ids[:3] == ["dz0", "dz1", "dz2"]
        assert ids[3:] == ["fr0", "fr1"]

    def test_aucun_passage_n_apparait_deux_fois(self):
        deja = _p("meme", "contre_indications")
        retenus = [deja] + [_p(str(i), "posologie") for i in range(4)]
        candidats = [deja, _p("autre", "contre_indications")]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        ids = [p["passage_id"] for p in sortie]
        assert len(ids) == len(set(ids))

    def test_un_passage_de_la_rubrique_n_est_jamais_retire(self):
        garde = _p("garde", "contre_indications")
        retenus = [_p(str(i), "posologie") for i in range(4)] + [garde]
        candidats = [_p(f"ci{i}", "contre_indications") for i in range(3)]
        sortie = completer_la_rubrique(retenus, candidats, "contre_indications", 5)
        assert "garde" in [p["passage_id"] for p in sortie]

    @pytest.mark.parametrize("rubrique", [None, ""])
    def test_sans_rubrique_lue_rien_ne_change(self, rubrique):
        retenus = [_p("a", "posologie")]
        assert completer_la_rubrique(retenus, [], rubrique, 5) is retenus

    def test_sans_candidat_rien_ne_change(self):
        retenus = [_p("a", "posologie")]
        assert completer_la_rubrique(retenus, [], "contre_indications", 5) is retenus
