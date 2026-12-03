"""Ce qu'on tend au modele, et ce qu'on fait de sa reponse.

Premier vrai appel au modele, 03/12/2026, sur << Quelles sont les
contre-indications du MIBRAL ? >>. La recherche avait fait son travail : le
passage [1] etait le RCP officiel algerien et disait, mot pour mot,

    L'amlodipine est contre-indiquee chez les patients presentant :
     . Une hypersensibilite aux derives de la dihydropyridine [...]

Le modele a pourtant repondu << Information non trouvee dans les sources
consultees. >>.

Trois defauts, tous visibles dans ce seul echange.

1. Rien ne disait au modele que MIBRAL est de l'amlodipine. La question
   nomme la marque, les documents nomment la substance, et la consigne est
   stricte : << Answer ONLY from the passages below >>. Le modele a donc eu
   raison de refuser -- aucun passage ne dit << MIBRAL est
   contre-indique >>. Le pipeline, lui, CONNAIT le lien : il venait de
   resoudre `['AMLODIPINE']` pour filtrer la recherche. Il ne le disait pas.

   Ce n'est pas un indice sur la reponse : c'est un fait du catalogue
   algerien, le meme qui a servi a trouver les passages.

2. Les passages etaient coupes a 400 caracteres. Mesure sur le corpus :
   mediane 1 277, 90 % au-dessus de 400, 48 millions de caracteres jetes en
   tout -- le modele ne voyait qu'environ un tiers de chaque passage. Le
   garde des chiffres, lui, verifie contre le texte ENTIER : il etait donc
   plus permissif que ce que le modele avait sous les yeux.

3. Le refus etait annonce comme une reponse. `answer()` passait toujours
   `est_un_refus=False`, et l'etat affiche etait << REPONDU >> avec cinq
   citations sous un texte qui dit n'avoir rien trouve.
"""

from pharmeazor.answer.pipeline import (
    LONGUEUR_PASSAGE_AU_MODELE,
    REFUSAL,
    est_un_refus,
    generate_answer,
)


class TestPromptDuModele:
    @staticmethod
    def _capter(monkeypatch):
        """Retenir le prompt sans appeler le modele."""
        capte = {}
        import pharmeazor.answer.pipeline as pl

        monkeypatch.setattr(pl, "ask_llm", lambda p, **k: capte.setdefault("p", p) or "")
        return capte

    def test_le_prompt_dit_de_quelle_substance_est_la_marque(self, monkeypatch):
        capte = self._capter(monkeypatch)
        generate_answer(
            "Contre-indications du MIBRAL ?",
            [{"text": "L'amlodipine est contre-indiquee en cas de choc."}],
            [],
            substances=["AMLODIPINE"],
            marques=["MIBRAL"],
        )
        assert "MIBRAL" in capte["p"] and "AMLODIPINE" in capte["p"]
        # Les deux doivent etre relies, pas seulement presents chacun de son cote.
        lignes = capte["p"].splitlines()
        assert any("AMLODIPINE" in ligne and "MIBRAL" in ligne for ligne in lignes)

    def test_sans_substance_connue_rien_n_est_affirme(self, monkeypatch):
        capte = self._capter(monkeypatch)
        generate_answer("Une question", [{"text": "Un passage."}], [], substances=[], marques=[])
        assert "contient" not in capte["p"].lower()

    def test_le_passage_arrive_entier(self, monkeypatch):
        capte = self._capter(monkeypatch)
        texte = "A" * 1200 + "LA_FIN_DU_PASSAGE"
        generate_answer("Une question", [{"text": texte}], [])
        assert "LA_FIN_DU_PASSAGE" in capte["p"]

    def test_un_passage_demesure_reste_borne(self, monkeypatch):
        capte = self._capter(monkeypatch)
        generate_answer("Une question", [{"text": "B" * 9000}], [])
        assert capte["p"].count("B") <= LONGUEUR_PASSAGE_AU_MODELE

    def test_la_borne_couvre_le_plus_long_passage_du_corpus(self):
        # Mesure du 03/12/2026 : le plus long passage fait 1 659 caracteres.
        assert LONGUEUR_PASSAGE_AU_MODELE >= 1659


class TestRefusReconnu:
    def test_la_phrase_de_refus_est_reconnue(self):
        assert est_un_refus(REFUSAL)

    def test_un_refus_suivi_de_citations_reste_un_refus(self):
        # Ce que le modele a reellement rendu le 03/12/2026.
        assert est_un_refus(f"{REFUSAL} [4][5]")

    def test_une_vraie_reponse_n_est_pas_un_refus(self):
        assert not est_un_refus("Le MIBRAL est contre-indique en cas de choc [1].")

    def test_une_reponse_vide_est_un_refus(self):
        assert est_un_refus("")
        assert est_un_refus(None)

    def test_le_refus_ne_depend_pas_des_accents_ni_de_la_casse(self):
        assert est_un_refus("INFORMATION NON TROUVEE DANS LES SOURCES CONSULTEES.")

    def test_une_formule_devant_le_refus_reste_un_refus(self):
        assert est_un_refus(f"Desole. {REFUSAL}")

    def test_une_vraie_reponse_suivie_du_refus_reste_une_reponse(self):
        """Le cas reel du 03/12/2026, sur les effets du DOLIPRANE.

        Le modele a rendu un tableau complet de neuf lignes d'effets
        indesirables, chacune citee et classee par appareil -- puis a colle la
        phrase de refus a la fin, en italique. Cherchee seule, la phrase
        faisait jeter tout le tableau.

        Mesure sur les 19 questions : les huit refus francs ne laissent rien a
        cote de la phrase, zero caractere, tous les huit. Ce tableau-la en
        laissait 1 150.
        """
        texte = (
            "Les effets indesirables signales pour le Doliprane sont : "
            "agranulocytose, leucopenie, neutropenie, pancytopenie et "
            "thrombopenie (tres rare) [1] ; ictere et hepatite cytolytique "
            "[2] ; bronchospasme [2][3] ; choc anaphylactique et "
            "angio-oedeme [3] ; dermite allergique, rash et urticaire [3].\n\n"
            f"*{REFUSAL}*"
        )
        assert not est_un_refus(texte)
