from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from openai import OpenAI, RateLimitError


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


def ask_llm(prompt: str, use_cache: bool = True, temperature: float = 0.0) -> str:
    key = hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    cache = _load_json(CACHE_FILE, {})
    if use_cache and key in cache:
        print("[llm_client] CACHE HIT")
        return cache[key]

    print("[llm_client] API CALL")
    try:
        response = _get_client().chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
        )
    except RateLimitError as exc:
        raise QuotaEpuisee(
            "Le quota gratuit de la cle Groq est epuise (tokens par jour ou "
            "par minute). La cle n'est pas cassee : elle redevient utilisable "
            "d'elle-meme. Reponse de Groq : "
            f"{exc}"
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"LLM API call failed: {exc}") from exc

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
