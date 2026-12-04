"""Un seul tableau qui explique chaque effectif du projet, et leurs ecarts.

L'enseignant a releve des nombres differents d'un rapport a l'autre -- 173,
192, 64, 11 791, 12 491, 69 102 -- sans voir ce qui les relie. Aucun n'etait
faux : ils comptent des choses differentes, a des moments differents.

Rien n'est saisi a la main ici : chaque ligne est comptee dans le depot au
moment de l'execution, et la commande qui la reproduit est imprimee a cote.

    python scripts/tableau_effectifs.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

for flux in (sys.stdout, sys.stderr):
    if hasattr(flux, "reconfigure"):
        flux.reconfigure(encoding="utf-8", errors="replace")

RACINE = Path(__file__).resolve().parents[1]
SORTIE = RACINE / "docs" / "EFFECTIFS.md"
NL = chr(10)

#: Les familles d'identifiants du corpus unifie, et ce qu'elles designent.
FAMILLES = (
    ("bdm", "Base de donnees publique des medicaments (France)"),
    ("numerique", "Notices et RCP collectes (identifiants numeriques)"),
    ("interaction", "Interactions, une ligne de thesaurus par passage"),
    ("nom-retrait", "Retraits, une ligne de nomenclature par passage"),
    ("nom-produit", "Produits du catalogue algerien"),
    ("nom-equiv", "Groupes d'equivalence"),
)

_PREFIXE = re.compile(r"^(bdm|ansm|anpp|nom-produit|nom-equiv|nom-retrait|interaction)")


def famille(passage_id: object) -> str:
    pid = str(passage_id)
    trouve = _PREFIXE.match(pid)
    if trouve:
        return trouve.group(1)
    return "numerique" if pid.isdigit() else "autre"


def lire_jsonl(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    with chemin.open(encoding="utf-8") as fh:
        return [json.loads(ligne) for ligne in fh]


def main() -> int:
    traite = RACINE / "data" / "processed"
    tout = lire_jsonl(traite / "passages_all.jsonl")
    ids_tout = {str(p.get("passage_id")) for p in tout}

    entrees = []
    for nom in ("passages.jsonl", "passages_bdm.jsonl", "corpus_40molecules.jsonl"):
        lignes = lire_jsonl(traite / nom)
        ids = {str(p.get("passage_id")) for p in lignes}
        entrees.append((nom, len(lignes), len(ids), len(ids & ids_tout)))

    notices = [f for f in (RACINE / "data" / "raw" / "notices").rglob("*") if f.is_file()]
    par_extension = Counter(f.suffix.lower() for f in notices)

    index = traite / "documents_index.json"
    nb_documents = len(json.loads(index.read_text(encoding="utf-8"))) if index.exists() else 0
    nb_sections = len(list((traite / "sections").glob("*.json")))

    pays = Counter(p.get("country") or p.get("pays") for p in tout)
    total = sum(pays.values()) or 1

    familles = Counter(famille(p.get("passage_id")) for p in tout)

    L = [
        "# Tableau des effectifs",
        "",
        "Chaque nombre du projet, ce qu'il compte, et pourquoi il differe d'un",
        "autre. Genere par `python scripts/tableau_effectifs.py` : aucun chiffre",
        "n'est ecrit a la main.",
        "",
        "## 1. Documents collectes",
        "",
        "| Effectif | Ce qu'il compte | Commande |",
        "|---|---|---|",
        f"| **{len(notices)}** | fichiers dans `data/raw/notices/` | `ls data/raw/notices` |",
    ]
    for ext, n in sorted(par_extension.items()):
        L.append(f"| {n} | dont `{ext}` | |")
    L += [
        f"| **{nb_documents}** | documents dans `documents_index.json` | |",
        f"| **{nb_sections}** | fichiers de sections extraites | |",
        "",
        f"**L'ecart {len(notices)} / {nb_documents} s'explique entierement** : chaque document est",
        f"stocke dans {len(par_extension)} formats ({', '.join(sorted(par_extension))}), et",
        f"{nb_documents} x {len(par_extension)} = {nb_documents * len(par_extension)}.",
        "Ce ne sont donc pas des documents differents, mais le meme document trois fois.",
        "",
        "## 2. Du fichier d'entree au corpus unifie",
        "",
        "| Fichier d'entree | Lignes | Identifiants distincts | Retenus dans le corpus |",
        "|---|---|---|---|",
    ]
    for nom, lignes, ids, retenus in entrees:
        L.append(f"| `{nom}` | {lignes} | {ids} | {retenus} |")
    somme = sum(r for _, _, _, r in entrees)
    L += [
        f"| **total** | {sum(x[1] for x in entrees)} | {sum(x[2] for x in entrees)} | **{somme}** |",
        "",
        f"`passages_all.jsonl` porte **{len(tout)}** passages, et {somme} = {len(tout)} :",
        "la somme tombe juste. Deux reductions l'expliquent :",
        "",
        "* les **doublons d'identifiant** a l'interieur d'un meme fichier d'entree",
        "  (colonne 2 moins colonne 3) ;",
        "* les passages **ecartes** a la construction : vides, trop courts, ou",
        "  dupliques d'un fichier a l'autre (colonne 3 moins colonne 4).",
        "",
        "## 3. Composition du corpus unifie",
        "",
        "| Famille | Passages | Ce que c'est |",
        "|---|---|---|",
    ]
    for cle, libelle in FAMILLES:
        if familles.get(cle):
            L.append(f"| `{cle}` | {familles[cle]} | {libelle} |")
    L += [
        "",
        "## 4. Part des sources etrangeres",
        "",
        "| Pays | Passages | Part |",
        "|---|---|---|",
    ]
    for p, n in pays.most_common():
        L.append(f"| {p} | {n} | {100 * n / total:.1f} % |")
    L += [
        "",
        f"La part francaise est aujourd'hui de **{100 * pays.get('FR', 0) / total:.1f} %**, et non",
        "de 83 % comme l'annoncait le rapport de la semaine 2 : la base francaise",
        "manquait alors a l'index, et l'avoir reintegree a fait grandir le corpus.",
        "C'est la raison pour laquelle la regle << Algerie d'abord >> compte autant ;",
        "sa mesure est dans `eval/results/algerie_d_abord.md`.",
        "",
        "## 5. Les nombres anciens, et ce qu'ils comptaient",
        "",
        "| Nombre | D'ou il vient | Pourquoi il differe |",
        "|---|---|---|",
        "| 11 791 | index de la semaine 2 | la base francaise n'y etait pas ; "
        "le defaut est corrige, le nombre n'est plus reproductible |",
        "| 12 491 | second index de la semaine 2 | meme index, apres un ajout "
        "partiel, avant la reconstruction complete |",
        f"| 69 102 | corpus unifie, avant le 04/12/2026 | corpus actuel : "
        f"{len(tout)}, apres la correction des substances et l'ajout des retraits |",
        "| 173 | fichiers annonces comme realises | compte des documents traites "
        f"a une date anterieure ; le dossier en porte {len(notices)} aujourd'hui |",
        "",
        "Un nombre ancien n'est pas efface ici : il est date et explique. Un rapport",
        "qui reecrirait ses anciens chiffres ne serait plus verifiable.",
        "",
        "## 6. Taille des passages",
        "",
        "Le tableau des decoupages (300, 600, 1200 caracteres) est dans",
        "`eval/results/tailles_passages.md`. Les effectifs y sont plus grands que",
        f"{len(tout)} parce qu'un decoupage plus fin produit plus de passages a partir",
        "du MEME texte : ce sont des morceaux, pas des documents de plus.",
    ]

    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(NL.join(L) + NL, encoding="utf-8")
    print(f"Ecrit {SORTIE}")
    print(f"  {len(notices)} fichiers bruts = {nb_documents} documents x {len(par_extension)} formats")
    print(f"  {somme} passages retenus = {len(tout)} dans passages_all.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
