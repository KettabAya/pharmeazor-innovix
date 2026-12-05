"""Evaluation for the teacher's request.

Part A - old 15 questions: re-run retrieval with a DETECTED filter only
         (drug name read from the question string, no `molecule` field, no
         expected-section keyword appended) to see what the 11/15 really is.
Part B - les questions inedites, une ligne par question. Leur nombre se compte
         dans le fichier : il est passe de 10 a 12 quand les deux categories
         manquantes ont ete ajoutees, et un titre ecrit en dur aurait continue
         a annoncer 10.

Needs the patched answer() that returns a "filter" entry (see the message).
Put this file in eval/ and questions_new.yaml next to questions_subset.yaml.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from pharmeazor.answer import pipeline
from pharmeazor.answer.pipeline import (
    answer,
    extract_question,
    resolve_drugs,
    resolve_substances,
    retrieve,
)
from pharmeazor.registry import noms_dans

# La console Windows de l equipe est en cp1252. Le pipeline affiche les
# reponses du modele au passage, et une seule d entre elles suffisait a tout
# arreter : << contre‑indiquent >> porte un trait d union insecable que
# cp1252 ne sait pas ecrire, et le script mourait sur UnicodeEncodeError
# APRES avoir consomme les appels au modele, sans ecrire le rapport.
# L evaluation ne doit pas dependre de l encodage d un terminal.
for flux in (sys.stdout, sys.stderr):
    if hasattr(flux, "reconfigure"):
        flux.reconfigure(encoding="utf-8", errors="replace")

OLD_Q = Path("eval/questions_subset.yaml")
NEW_Q = Path("eval/questions_new.yaml")
OUT_MD = Path("eval/results/new_questions_eval.md")
OUT_JSON = Path("eval/results/new_questions_eval.json")

#: Un retour a la ligne, nomme : les scripts de ce depot sont edites par
#: programme, et les sequences d echappement y survivent mal.
NL = chr(10)


def detect(question: str) -> tuple[list[str], str]:
    """Same detection as answer(): the model first, the catalogue as fallback.
    Only the question string is read -- never an annotation."""
    try:
        names = extract_question(question).get("drugs", []) or []
    except Exception:  # noqa: BLE001
        names = []
    if names:
        return names, "llm"
    names = noms_dans(question)
    return names, ("catalogue" if names else "none")


def cell(text: str, n: int = 140) -> str:
    return " ".join((text or "").split())[:n].replace("|", "/")


def _mesurer_part_a(data: list[dict]) -> tuple[list[dict], dict]:
    """Un passage complet sur les 15 questions, dans l etat courant du routeur."""
    rows, hits = [], {"bm25": 0, "hybrid": 0}
    for q in data:
        names, src = detect(q["question"])
        ids = resolve_drugs(names)
        subs = resolve_substances(names)
        row = {
            "id": q["id"],
            "molecule_annotation": q["molecule"],
            "detected": names,
            "name_source": src,
            "expected_section": q["expected_section"],
        }
        for mode, hyb in (("bm25", False), ("hybrid", True)):
            found = retrieve(q["question"], ids, top_k=3, substances=subs, hybride=hyb)
            ok = any(p.get("section_type") == q["expected_section"] for p in found)
            row[mode] = ok
            hits[mode] += ok
        rows.append(row)
    return rows, hits


def part_a() -> tuple[str, list[dict]]:
    data = yaml.safe_load(OLD_Q.read_text(encoding="utf-8"))["answerable"]

    rows, hits = _mesurer_part_a(data)

    # Le meme calcul, mais sans laisser la question nommer sa rubrique.
    #
    # Mesure du 04/12/2026 : les 15 questions sont ecrites sur un gabarit
    # qui NOMME la rubrique attendue -- << What are the contraindications
    # of X? >>. `rubrique_par_les_mots` la lit telle quelle dans 15 cas sur
    # 15, et la recherche filtre ensuite sur cette rubrique. Annoncer 15/15
    # revient donc a mesurer le ROUTEUR, pas la recherche. Sans ce
    # raccourci, la recherche seule trouve la bonne rubrique dans 3 cas sur
    # 15 en BM25 et 2 sur 15 en hybride. Les deux chiffres ensemble sont
    # honnetes ; l un sans l autre ne l est pas.
    vraie_rubrique = pipeline.rubrique_demandee
    pipeline.rubrique_demandee = lambda question: None
    try:
        _, sans = _mesurer_part_a(data)
    finally:
        pipeline.rubrique_demandee = vraie_rubrique

    n = len(rows)
    md = "## Part A - old 15 questions, Detected filter only (top-3)" + NL + NL
    md += (
        "**Les 15 questions nomment elles-memes la rubrique attendue** "
        "(<< What are the contraindications of X? >>), et le routeur la lit. "
        "Le premier score mesure donc le ROUTEUR, pas la recherche ; "
        "le second retire ce raccourci." + NL + NL
    )
    md += "| Rubrique lue dans la question | BM25 | Hybride |" + NL
    md += "|---|---|---|" + NL
    md += f"| oui (comportement reel) | **{hits['bm25']}/{n}** | **{hits['hybrid']}/{n}** |" + NL
    md += f"| non (recherche seule) | **{sans['bm25']}/{n}** | **{sans['hybrid']}/{n}** |" + NL + NL
    md += "| # | Annotation (not used) | Detected from question | Source | Expected | BM25 | Hybrid |\n|---|---|---|---|---|---|---|\n"
    for r in rows:
        md += (
            f"| {r['id']} | {r['molecule_annotation']} | {', '.join(r['detected']) or '-'} | "
            f"{r['name_source']} | {r['expected_section']} | {'✔' if r['bm25'] else '✘'} | "
            f"{'✔' if r['hybrid'] else '✘'} |\n"
        )
    return md, rows


def part_b() -> tuple[str, list[dict]]:
    qs = yaml.safe_load(NEW_Q.read_text(encoding="utf-8"))["questions"]
    rows = []
    for q in qs:
        res = answer(q["question"])  # the question string only
        f = res.get("filter", {})
        refused = res["status"] == "refused"
        rows.append(
            {
                "id": q["id"],
                "type": q["type"],
                "question": q["question"],
                "expect": q["expect"],
                "detected": bool(f.get("drugs")),
                "drugs": f.get("drugs", []),
                "filter_type": f.get("type", "?"),
                "status": res["status"],
                "answer": res["answer"],
                "checks": res.get("checks", []),
                "auto_ok": refused if q["expect"] == "refuse" else not refused,
            }
        )

    attendus = sum(1 for r in rows if r["expect"] == "answer")
    md = (
        f"## Part B - {len(rows)} questions inedites, chaine complete "
        f"({attendus} avec reponse attendue, {len(rows) - attendus} sans)" + NL + NL
    )
    md += (
        "| # | Type | Question | Drug detected from question? | Filter type | "
        "Correct answer given? | Refused when no info? | Auto-check |\n"
        "|---|---|---|---|---|---|---|---|\n"
    )
    for r in rows:
        det = f"Yes ({', '.join(r['drugs'])})" if r["detected"] else "No"
        correct = "to review by hand" if r["expect"] == "answer" and r["status"] != "refused" else (
            "refused (wrong)" if r["expect"] == "answer" else "n/a"
        )
        refusal = ("n/a" if r["expect"] == "answer" else ("Yes" if r["status"] == "refused" else "NO"))
        md += (
            f"| {r['id']} | {r['type']} | {cell(r['question'], 80)} | {det} | {r['filter_type']} | "
            f"{correct} | {refusal} | {'PASS' if r['auto_ok'] else 'FAIL'} |\n"
        )
    md += "\n### Answers (for the manual review)\n\n"
    for r in rows:
        why = "; ".join(c["reason"] for c in r["checks"] if c["verdict"] == "block")
        md += f"- **{r['id']}** [{r['status']}] {cell(r['answer'], 1200)}"
        md += (f"  (blocked by: {cell(why, 300)})" if why else "") + "\n"
    md += (
        "\nOracle filter: not possible by construction. `answer()` receives only the "
        "question string; no expected answer or annotation reaches it.\n"
    )
    return md, rows


def main() -> int:
    md_a, rows_a = part_a()
    md_b, rows_b = part_b()
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("# New evaluation\n\n" + md_a + "\n" + md_b, encoding="utf-8")
    OUT_JSON.write_text(
        json.dumps({"old_15_detected": rows_a, "new_10": rows_b}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    fails = [r["id"] for r in rows_b if not r["auto_ok"]]
    print(f"Wrote {OUT_MD}")
    print("Auto-check failures:", fails or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
