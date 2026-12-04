from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

from openai import OpenAI, RateLimitError

#: Combien de fois on represente le meme appel avant d'abandonner.
#:
#: Mesure du 04/12/2026, sur la cle de l'equipe : Groq limite le palier gratuit
#: a 8 000 TOKENS PAR MINUTE (TPM) pour `openai/gpt-oss-120b`. Or une seule
#: question sur les contre-indications du DOLIPRANE envoie ~4 220 tokens -- le
#: contexte du graphe pese a lui seul 12 000 caracteres sur les 16 657 du
#: prompt. DEUX questions dans la meme minute depassent donc la limite, et
#: Groq rend un 429 en disant lui-meme quand reessayer :
#:
#:     Rate limit reached ... on tokens per minute (TPM):
#:     Limit 8000, Used 5207, Requested 4275. Please try again in 11.115s.
#:
#: Ce n'est pas un quota epuise : c'est un debit. Attendre les onze secondes
#: suffit. Le code, lui, abandonnait aussitot.
MAX_REESSAIS = 5

#: Plafond d'attente par reessai. Au-dela, ce n'est plus un debit a lisser.
ATTENTE_MAXIMALE = 70.0

#: Marge ajoutee au delai annonce : l'horloge de Groq n'est pas la notre.
MARGE = 1.0

#: Le delai que Groq annonce dans son message, en secondes.
_DELAI_ANNONCE = re.compile(r"try again in ([\d.]+)\s*s", re.IGNORECASE)

#: Indirection pour les tests : aucun test ne doit dormir pour de vrai.
_dormir = time.sleep


class QuotaEpuisee(RuntimeError):
    """Groq a refuse l'appel : quota de tokens atteint, pas une panne du code."""


class ReponseTronquee(RuntimeError):
    """Le modele a rendu une reponse vide ou coupee. On ne la met pas en cache."""

REPO_ROOT = Path(__file__).resolve().parents[3]
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = PROCESSED_DIR / "cache.json"
COUNTER_FILE = PROCESSED_DIR / "call_counter.json"
MODEL_NAME = os.getenv("PHARMEAZOR_MODEL", "openai/gpt-oss-120b")
BASE_URL = "https://api.groq.com/openai/v1"


def _load_api_key() -> str:
    try:
        from google.colab import userdata

        key = userdata.get("GROQ_API_KEY")
        if key:
            print(f"[llm_client] key loaded (ends ...{key[-4:]})")
            return key
    except Exception:
        pass

    try:
        from kaggle_secrets import UserSecretsClient

        key = UserSecretsClient().get_secret("GROQ_API_KEY")
        if key:
            print(f"[llm_client] key loaded from Kaggle (ends ...{key[-4:]})")
            return key
    except (ImportError, Exception):
        pass

    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY not found.")
    print(f"[llm_client] key loaded from env (ends ...{key[-4:]})")
    return key


def _load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open() as f:
        return json.load(f)


def _save_json(path: Path, data) -> None:
    with path.open("w") as f:
        json.dump(data, f, indent=2)


_client: OpenAI | None = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=_load_api_key(), base_url=BASE_URL)
    return _client


def delai_a_attendre(exc: Exception) -> float | None:
    """Les secondes que Groq demande d'attendre, ou None s'il n'en dit rien.

    Deux endroits le portent, et on lit les deux : l'en-tete ``retry-after`` et
    la phrase du message. Groq renseigne la seconde meme quand la premiere
    manque.
    """
    entetes = getattr(getattr(exc, "response", None), "headers", None)
    if entetes:
        brut = entetes.get("retry-after") or entetes.get("Retry-After")
        try:
            if brut is not None:
                return float(brut)
        except (TypeError, ValueError):
            pass

    trouve = _DELAI_ANNONCE.search(str(exc))
    return float(trouve.group(1)) if trouve else None


def _appeler_en_reessayant(prompt: str, temperature: float):
    """Appeler le modele, en attendant le temps que Groq demande.

    Un 429 sur le DEBIT n'est pas une erreur a remonter : c'est une consigne
    d'attente. On la suit, jusqu'a :data:`MAX_REESSAIS` fois.
    """
    derniere: Exception | None = None

    for essai in range(1, MAX_REESSAIS + 1):
        try:
            return _get_client().chat.completions.create(
                model=MODEL_NAME,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
            )
        except RateLimitError as exc:
            derniere = exc
            delai = delai_a_attendre(exc)

            if delai is None or delai > ATTENTE_MAXIMALE:
                # Pas un debit a lisser : un vrai plafond (tokens par jour).
                break

            if essai == MAX_REESSAIS:
                break

            attente = delai + MARGE
            print(
                f"[llm_client] debit atteint, attente de {attente:.1f}s "
                f"(essai {essai}/{MAX_REESSAIS})"
            )
            _dormir(attente)
        except Exception as exc:
            raise RuntimeError(f"LLM API call failed: {exc}") from exc

    raise QuotaEpuisee(
        f"Groq refuse encore apres {MAX_REESSAIS} essais. Ce n'est pas une "
        "panne du code et la cle n'est pas cassee : soit le debit reste "
        "sature, soit le quota du jour est atteint. Reponse de Groq : "
        f"{derniere}"
    ) from derniere


def ask_llm(prompt: str, use_cache: bool = True, temperature: float = 0.0) -> str:
    key = hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    cache = _load_json(CACHE_FILE, {})
    if use_cache and key in cache:
        print("[llm_client] CACHE HIT")
        return cache[key]

    print("[llm_client] API CALL")
    response = _appeler_en_reessayant(prompt, temperature)

    choix = response.choices[0]
    answer = choix.message.content or ""
    raison = getattr(choix, "finish_reason", None)

    # Mesure du 04/12/2026 : rien ne verifiait cette reponse. Avec un modele de
    # raisonnement comme gpt-oss-120b, une generation coupee rend un `content`
    # VIDE -- les tokens sont partis dans le raisonnement, pas dans la reponse.
    # `extract_question` faisait alors `json.loads("")` et la chaine mourait sur
    # `JSONDecodeError: Expecting value: line 1 column 1 (char 0)`, au premier
    # pas, sans dire pourquoi. Pire : la reponse vide etait ECRITE DANS LE CACHE,
    # et `data/processed/cache.json` est suivi par git -- un echec d'une seule
    # machine se propageait a toute l'equipe, definitivement.
    if raison == "length" or not answer.strip():
        raise ReponseTronquee(
            "Le modele n'a rien rendu d'exploitable "
            f"(finish_reason={raison!r}, {len(answer)} caracteres). "
            "La generation a probablement ete coupee par la limite de tokens. "
            "Rien n'a ete ecrit dans le cache."
        )

    cache[key] = answer
    _save_json(CACHE_FILE, cache)

    counter = _load_json(COUNTER_FILE, {"count": 0})
    counter["count"] += 1
    _save_json(COUNTER_FILE, counter)

    return answer


def get_call_count() -> int:
    return _load_json(COUNTER_FILE, {"count": 0})["count"]


if __name__ == "__main__":
    print(ask_llm("What is the capital of Algeria?"))
    print(ask_llm("What is the capital of Algeria?"))
    print(f"Total API calls: {get_call_count()}")
