"""Poser une question au système complet et voir ce qu'il répond.

Ce que les autres scripts mesurent, celui-ci le montre : la question part dans
la chaîne entière — extraction, recherche, modèle, gardes — et la réponse
s'affiche avec ses citations, chacune avec son pays et sa source, comme
l'enseignant le demande : « vous affichez les deux avec le pays et la source ».

    python scripts/poser_une_question.py "Quelles sont les contre-indications du MIBRAL ?"

Sans argument, les trois questions de démonstration ci-dessous sont posées.

La clé du modèle se met dans `.env`, à la racine, et ce fichier est écarté par
`.gitignore` :

    GROQ_API_KEY=...

Deux appels au modèle par question — un pour lire la question, un pour écrire
la réponse — et les deux sont mis en cache, donc reposer la même question ne
coûte rien.
"""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "src"))

# La console Windows ecrit en cp1252, et le modele repond avec la typographie
# francaise : une espace fine insecable (U+202F) devant un deux-points suffit
# a faire tomber l'affichage sur un UnicodeEncodeError -- apres les deux
# appels au modele, donc apres avoir paye la reponse sans pouvoir la lire.
for flux in (sys.stdout, sys.stderr):
    with contextlib.suppress(AttributeError, OSError):
        flux.reconfigure(encoding="utf-8", errors="replace")

from pharmeazor.answer.pipeline import answer  # noqa: E402

DEMONSTRATION = [
    "Quelles sont les contre-indications du MIBRAL ?",
    "What are the contraindications of DOLIPRANE?",
    "Quel antibiotique dois-je prendre pour mon angine ?",
]

#: Ce que chaque verdict veut dire, en un mot.
VERDICTS = {"pass": "passe", "flag": "SIGNALE", "block": "BLOQUE"}


def montrer(resultat: dict) -> None:
    """Afficher une réponse : le verdict, le texte, les sources, les gardes."""
    etat = {
        "answered": "RÉPONDU",
        "flagged": "RÉPONDU AVEC RÉSERVE",
        "refused": "REFUSÉ",
    }.get(resultat["status"], resultat["status"])

    print(f"\n  QUESTION : {resultat['question']}")
    print(f"  ÉTAT     : {etat}\n")
    print("  RÉPONSE")
    for ligne in (resultat["answer"] or "").splitlines():
        print(f"    {ligne}")

    citations = resultat.get("citations") or []
    print(f"\n  SOURCES CITÉES ({len(citations)})")
    for i, c in enumerate(citations, 1):
        pays = c.get("country") or "pays inconnu"
        print(f"    [{i}] {pays} · {c.get('source_name') or 'source inconnue'}"
              f" · rang d'autorité {c.get('authority')}")
        # Le même texte dans deux sources : l'enseignant veut voir les deux.
        for autre in c.get("sources_identiques") or []:
            print(f"        aussi dans : {autre.get('country')} · {autre.get('source_name')}")
        print(f"        « {(c.get('text') or '')[:110].strip()}... »")

    print("\n  GARDES")
    for g in resultat.get("checks") or []:
        verdict = VERDICTS.get(g["verdict"], g["verdict"])
        print(f"    {verdict:<8} {g['reason']}")
    print("\n" + "─" * 72)


def main() -> int:
    if not os.environ.get("GROQ_API_KEY"):
        print(
            "GROQ_API_KEY absente.\n\n"
            f"Écrivez la clé dans {RACINE / '.env'} :\n\n"
            "    GROQ_API_KEY=votre_cle\n\n"
            "Ce fichier est écarté par .gitignore, la clé ne part donc pas sur\n"
            "GitHub. La clé se crée sur https://console.groq.com/keys .",
            file=sys.stderr,
        )
        return 1

    questions = sys.argv[1:] or DEMONSTRATION
    for question in questions:
        try:
            montrer(answer(question))
        except RuntimeError as erreur:
            print(f"\n  {question}\n  ÉCHEC : {erreur}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
