"""<< Algerie d'abord, les deux affiches >> : la preuve, question par question.

L'enseignant demande, pour chaque question d'evaluation, la source du passage
arrive EN PREMIER avant la regle, puis apres, et la comparaison des deux.

La regle ne supprime jamais une source etrangere : elle la fait passer
derriere. C'est le sens de << complement, jamais substitut >>. Le tableau
montre donc aussi ce qui reste affiche.

Dans ce script, le nom du medicament est lu dans la question SEULE, par le
catalogue (`noms_dans`), sans jamais toucher a l'annotation `molecule` du jeu
de test et sans appeler le modele : le filtre est donc Detected, jamais
Oracle, et la mesure ne consomme aucun appel.

    python scripts/algerie_d_abord.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from pharmeazor.answer import pipeline
from pharmeazor.answer.pipeline import (
    resolve_drugs,
    resolve_substances,
    retrieve,
    source_et_pays,
)
from pharmeazor.registry import noms_dans

for flux in (sys.stdout, sys.stderr):
    if hasattr(flux, "reconfigure"):
        flux.reconfigure(encoding="utf-8", errors="replace")

QUESTIONS = Path("eval/questions_subset.yaml")
SORTIE = Path("eval/results/algerie_d_abord.md")
NL = chr(10)


def premier_passage(question: str, hybride: bool) -> dict | None:
    noms = noms_dans(question)
    ids = resolve_drugs(noms)
    subs = resolve_substances(noms)
    trouves = retrieve(question, ids, top_k=5, substances=subs, hybride=hybride)
    return trouves[0] if trouves else None


def pays_du_premier(question: str, hybride: bool) -> tuple[str, str, int]:
    """La source, le pays et le nombre de passages algeriens dans le top-5."""
    noms = noms_dans(question)
    ids = resolve_drugs(noms)
    subs = resolve_substances(noms)
    trouves = retrieve(question, ids, top_k=5, substances=subs, hybride=hybride)
    if not trouves:
        return ("-", "-", 0)
    source, pays = source_et_pays(trouves[0])
    algeriens = sum(1 for p in trouves if source_et_pays(p)[1] == "DZ")
    return (source, pays, algeriens)


def main() -> int:
    data = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["answerable"]

    # AVANT : on neutralise les deux leviers de la regle.
    poids, places = pipeline.POIDS_AUTORITE, pipeline.PLACES_RESERVEES
    pipeline.POIDS_AUTORITE = 0.0
    pipeline.PLACES_RESERVEES = 0
    try:
        avant = [pays_du_premier(q["question"], hybride=True) for q in data]
    finally:
        pipeline.POIDS_AUTORITE, pipeline.PLACES_RESERVEES = poids, places

    apres = [pays_du_premier(q["question"], hybride=True) for q in data]

    dz_avant = sum(1 for _, pays, _ in avant if pays == "DZ")
    dz_apres = sum(1 for _, pays, _ in apres if pays == "DZ")
    etr_avant = sum(1 for _, _, n in avant if n < 5)
    etr_apres = sum(1 for _, _, n in apres if n < 5)

    lignes = [
        "# Algerie d'abord, les deux affiches",
        "",
        "Nom du medicament lu dans la question seule (catalogue), jamais dans",
        "l'annotation : filtre **Detected**, pas Oracle. Aucun appel au modele.",
        "",
        f"Passage de rang 1 algerien : **{dz_avant}/{len(data)} avant**, "
        f"**{dz_apres}/{len(data)} apres**.",
        "",
        "Les sources etrangeres ne sont pas supprimees : elles restent dans le",
        f"top-5 pour {etr_apres}/{len(data)} questions (contre {etr_avant}/{len(data)} avant).",
        "",
        "| # | Question | Rang 1 AVANT | Pays | Rang 1 APRES | Pays | DZ dans le top-5 |",
        "|---|---|---|---|---|---|---|",
    ]
    for q, (sa, pa, na), (sp, pp, np_) in zip(data, avant, apres, strict=True):
        texte = " ".join(str(q["question"]).split())[:52].replace("|", "/")
        lignes.append(
            f"| {q['id']} | {texte} | {sa[:30]} | {pa} | {sp[:30]} | {pp} | "
            f"{na} -> {np_} |"
        )

    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(NL.join(lignes) + NL, encoding="utf-8")
    print(f"Ecrit {SORTIE}")
    print(f"rang 1 algerien : {dz_avant}/{len(data)} avant -> {dz_apres}/{len(data)} apres")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
