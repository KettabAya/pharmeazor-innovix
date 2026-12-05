"""Ce que fait le systeme quand le modele ne rend pas ce qu'on attend.

Mesure du 04/12/2026 : aucun test ne couvrait ce cas. `extract_question`
faisait `json.loads(ask_llm(...))` tout nu, et `ask_llm` ecrivait dans le cache
tout ce que le modele rendait -- la chaine vide comprise. Comme
`data/processed/cache.json` est suivi par git, un echec sur une seule machine
pouvait se propager a toute l'equipe, et pour de bon.

Les tests ci-dessous n'appellent JAMAIS l'API : le client est remplace.
"""

import json
from types import SimpleNamespace

import httpx
import pytest
from openai import RateLimitError

from pharmeazor.answer import llm_client, pipeline
from pharmeazor.answer.llm_client import QuotaEpuisee, ReponseTronquee


class TestLireLeJsonDuModele:
    def test_un_objet_propre(self):
        lu = pipeline._json_du_modele('{"drugs": ["DOLIPRANE"], "question_type": "dosage"}')
        assert lu == {"drugs": ["DOLIPRANE"], "question_type": "dosage"}

    def test_un_bloc_de_code_markdown(self):
        """Le modele encadre souvent son JSON ; ce n'est pas une faute de sa part."""
        texte = '```json\n{"drugs": ["BIOPAMOX"], "question_type": "equivalents"}\n```'
        assert pipeline._json_du_modele(texte) == {
            "drugs": ["BIOPAMOX"],
            "question_type": "equivalents",
        }

    def test_une_phrase_avant_l_accolade(self):
        texte = 'Voici le JSON demande :\n{"drugs": [], "question_type": "other"}'
        assert pipeline._json_du_modele(texte) == {"drugs": [], "question_type": "other"}

    @pytest.mark.parametrize("texte", ["", "   ", None, "je ne peux pas repondre",
                                       "{ceci n'est pas du json}", "[1, 2, 3]"])
    def test_ce_qui_n_est_pas_lisible_rend_none(self, texte):
        assert pipeline._json_du_modele(texte) is None


class TestExtractQuestion:
    def test_une_reponse_illisible_renvoie_au_catalogue(self, monkeypatch, capsys):
        """C'est tout l'interet : la chaine continue, sur une source sure.

        `answer()` voit `drugs: []` et lit alors les noms dans le catalogue --
        donc dans la nomenclature, pas dans une devinette du modele.
        """
        monkeypatch.setattr(pipeline, "ask_llm", lambda prompt: "")
        assert pipeline.extract_question("Dosage du DOLIPRANE ?") == pipeline.EXTRACTION_VIDE
        assert "catalogue" in capsys.readouterr().out

    def test_une_reponse_lisible_passe_telle_quelle(self, monkeypatch):
        monkeypatch.setattr(
            pipeline, "ask_llm", lambda prompt: '{"drugs": ["MIBRAL"], "question_type": "dosage"}'
        )
        assert pipeline.extract_question("Dosage du MIBRAL ?")["drugs"] == ["MIBRAL"]

    def test_le_repli_est_une_copie(self, monkeypatch):
        """Sinon un appelant qui ajoute un nom modifierait la constante."""
        monkeypatch.setattr(pipeline, "ask_llm", lambda prompt: "")
        premier = pipeline.extract_question("?")
        premier["drugs"].append("CONTAMINATION")
        assert pipeline.EXTRACTION_VIDE["drugs"] == []


def _client_qui_rend(contenu, finish_reason="stop"):
    """Un faux client OpenAI qui rend ce qu'on lui dit."""
    reponse = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=contenu),
                finish_reason=finish_reason,
            )
        ]
    )
    return SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **kwargs: reponse)
        )
    )


@pytest.fixture
def cache_isole(tmp_path, monkeypatch):
    """Un cache et un compteur jetables.

    data/processed/cache.json est suivi par git : un test qui ecrirait dedans
    salirait le depot de toute l'equipe.
    """
    cache = tmp_path / "cache.json"
    compteur = tmp_path / "call_counter.json"
    compteur.write_text(json.dumps({"count": 7}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CACHE_FILE", cache)
    monkeypatch.setattr(llm_client, "COUNTER_FILE", compteur)
    return cache, compteur


class TestLeCacheNeGardePasLesEchecs:
    def test_une_reponse_vide_leve_et_n_ecrit_rien(self, cache_isole, monkeypatch):
        cache, compteur = cache_isole
        monkeypatch.setattr(llm_client, "_get_client", lambda: _client_qui_rend(""))

        with pytest.raises(ReponseTronquee):
            llm_client.ask_llm("une question", use_cache=False)

        assert not cache.exists(), "la reponse vide ne doit pas entrer dans le cache"
        assert json.loads(compteur.read_text())["count"] == 7, "ce n'est pas un appel reussi"

    def test_une_generation_coupee_leve_aussi(self, cache_isole, monkeypatch):
        """finish_reason == 'length' : le modele a ete arrete par la limite."""
        cache, _ = cache_isole
        monkeypatch.setattr(
            llm_client,
            "_get_client",
            lambda: _client_qui_rend('{"drugs": ["DOLIP', finish_reason="length"),
        )
        with pytest.raises(ReponseTronquee) as erreur:
            llm_client.ask_llm("une question", use_cache=False)
        assert "length" in str(erreur.value)
        assert not cache.exists()

    def test_une_vraie_reponse_entre_dans_le_cache(self, cache_isole, monkeypatch):
        cache, compteur = cache_isole
        monkeypatch.setattr(llm_client, "_get_client", lambda: _client_qui_rend("PARACETAMOL"))

        assert llm_client.ask_llm("une question") == "PARACETAMOL"
        assert "PARACETAMOL" in cache.read_text(encoding="utf-8")
        assert json.loads(compteur.read_text())["count"] == 8

    def test_le_quota_est_nomme_pour_ce_qu_il_est(self, cache_isole, monkeypatch):
        """Un 429 n'est pas une panne du code : la cle redevient utilisable."""
        cache, _ = cache_isole

        def qui_refuse():
            def create(**kwargs):
                raise RateLimitError(
                    "Rate limit reached: tokens per day",
                    response=httpx.Response(
                        429, request=httpx.Request("POST", "https://api.groq.com/")
                    ),
                    body=None,
                )

            return SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=create))
            )

        monkeypatch.setattr(llm_client, "_get_client", qui_refuse)

        with pytest.raises(QuotaEpuisee) as erreur:
            llm_client.ask_llm("une question", use_cache=False)
        assert "quota" in str(erreur.value).lower()
        assert not cache.exists()


def _limite_de_debit(secondes=11.115, entete=None):
    """Le vrai message de Groq, celui du 04/12/2026, recopie tel quel."""
    message = (
        "Error code: 429 - Rate limit reached for model openai/gpt-oss-120b in "
        "organization org_01m73ppd7aeqs8fp09p1vv1g87 service tier on_demand on "
        f"tokens per minute (TPM): Limit 8000, Used 5207, Requested 4275. "
        f"Please try again in {secondes}s."
    )
    entetes = {"retry-after": str(entete)} if entete is not None else {}
    return RateLimitError(
        message,
        response=httpx.Response(
            429,
            headers=entetes,
            request=httpx.Request("POST", "https://api.groq.com/"),
        ),
        body=None,
    )


class TestLireLeDelai:
    def test_depuis_le_message_de_groq(self):
        assert llm_client.delai_a_attendre(_limite_de_debit(11.115)) == 11.115

    def test_l_entete_passe_devant_le_message(self):
        """``retry-after`` est la source officielle ; le message la double."""
        assert llm_client.delai_a_attendre(_limite_de_debit(11.115, entete=3)) == 3.0

    def test_sans_delai_annonce(self):
        assert llm_client.delai_a_attendre(Exception("panne reseau")) is None


class TestReessayerQuandLeDebitEstAtteint:
    """8 000 tokens par minute, et une question en coute ~4 220.

    Deux questions dans la meme minute depassent la limite. Ce n'est pas un
    quota epuise, c'est un debit : Groq dit lui-meme quand reessayer.
    """

    def test_le_deuxieme_essai_passe(self, cache_isole, monkeypatch):
        cache, compteur = cache_isole
        essais = []
        dormi = []

        def create(**kwargs):
            essais.append(1)
            if len(essais) == 1:
                raise _limite_de_debit(11.115)
            return _client_qui_rend("PARACETAMOL").chat.completions.create()

        monkeypatch.setattr(
            llm_client,
            "_get_client",
            lambda: SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=create))
            ),
        )
        monkeypatch.setattr(llm_client, "_dormir", dormi.append)

        assert llm_client.ask_llm("une question", use_cache=False) == "PARACETAMOL"
        assert len(essais) == 2
        assert dormi == [11.115 + llm_client.MARGE], "on attend le delai annonce, pas moins"
        assert json.loads(compteur.read_text())["count"] == 8

    def test_on_abandonne_apres_le_nombre_d_essais_prevu(self, cache_isole, monkeypatch):
        cache, compteur = cache_isole
        essais = []
        dormi = []

        def create(**kwargs):
            essais.append(1)
            raise _limite_de_debit(2.0)

        monkeypatch.setattr(
            llm_client,
            "_get_client",
            lambda: SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=create))
            ),
        )
        monkeypatch.setattr(llm_client, "_dormir", dormi.append)

        with pytest.raises(QuotaEpuisee) as erreur:
            llm_client.ask_llm("une question", use_cache=False)

        assert len(essais) == llm_client.MAX_REESSAIS
        assert len(dormi) == llm_client.MAX_REESSAIS - 1, "on ne dort pas apres le dernier essai"
        assert "8000" in str(erreur.value), "la reponse de Groq doit rester lisible"
        assert not cache.exists()
        assert json.loads(compteur.read_text())["count"] == 7

    def test_un_delai_trop_long_n_est_pas_un_debit(self, cache_isole, monkeypatch):
        """Une heure d'attente, c'est le quota du jour : on ne dort pas dessus."""
        dormi = []

        def create(**kwargs):
            raise _limite_de_debit(3600.0)

        monkeypatch.setattr(
            llm_client,
            "_get_client",
            lambda: SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=create))
            ),
        )
        monkeypatch.setattr(llm_client, "_dormir", dormi.append)

        with pytest.raises(QuotaEpuisee):
            llm_client.ask_llm("une question", use_cache=False)
        assert dormi == [], "aucune attente d'une heure"

    def test_une_panne_qui_n_est_pas_un_debit_ne_se_rejoue_pas(self, cache_isole, monkeypatch):
        essais = []

        def create(**kwargs):
            essais.append(1)
            raise ValueError("cable debranche")

        monkeypatch.setattr(
            llm_client,
            "_get_client",
            lambda: SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=create))
            ),
        )

        with pytest.raises(RuntimeError, match="LLM API call failed"):
            llm_client.ask_llm("une question", use_cache=False)
        assert len(essais) == 1, "rejouer une vraie panne ne ferait que perdre du temps"
