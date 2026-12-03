"""Confirmer les codes ATC de la liste de l'enseignant auprès de la source officielle.

L'enseignant les a donnés « à titre indicatif » et demande de les confirmer.
La source officielle est l'index ATC/DDD du centre collaborateur de l'OMS,
`atcddd.fhi.no`, qui publie la classification et la met à jour chaque année.

Conformité, selon la règle du projet : le `robots.txt` du site n'interdit rien
et demande dix secondes entre deux requêtes. Une copie datée est gardée dans
`docs/conformite/`. Le script respecte ce délai, met chaque page en cache pour
ne jamais la redemander, et s'annonce sous le nom du projet.

    python scripts/verifier_codes_atc.py

écrit `docs/CODES-ATC.md`.
"""

from __future__ import annotations

import html
import re
import sys
import time
import unicodedata
from pathlib import Path

try:
    import httpx
    import openpyxl
except ImportError:
    print("pip install httpx openpyxl", file=sys.stderr)
    sys.exit(1)

RACINE = Path(__file__).resolve().parents[1]
LISTE = RACINE / "config" / "Projet2_Liste_40_medicaments.xlsx"
CACHE = RACINE / "data" / "interim" / "atc"
SORTIE = RACINE / "docs" / "CODES-ATC.md"

SOURCE = "https://atcddd.fhi.no/atc_ddd_index/"
#: Le `robots.txt` demande dix secondes. On n'en retire pas une.
DELAI_SECONDES = 10
AGENT = "MedicationResearchBot/1.0 (projet universitaire Pharmeazor)"


def sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in decompose if not unicodedata.combining(c)).lower().strip()


def lire_la_liste() -> list[tuple[str, str, str]]:
    """Les (numéro, substance, code ATC) de la liste remise par l'enseignant."""
    classeur = openpyxl.load_workbook(LISTE, read_only=True, data_only=True)
    lignes = list(classeur["Médicaments"].iter_rows(values_only=True))
    classeur.close()
    return [
        (str(r[0]), str(r[2]).strip(), str(r[3]).strip())
        for r in lignes[1:]
        if r and r[0] and r[2] and r[3]
    ]


def page_du_code(code: str, client: httpx.Client) -> str:
    """La page de l'index pour ce code, depuis le cache ou depuis le site."""
    CACHE.mkdir(parents=True, exist_ok=True)
    fichier = CACHE / f"{code}.html"
    if fichier.exists():
        return fichier.read_text(encoding="utf-8")

    time.sleep(DELAI_SECONDES)
    reponse = client.get(SOURCE, params={"code": code}, timeout=60)
    reponse.raise_for_status()
    fichier.write_text(reponse.text, encoding="utf-8")
    return reponse.text


def substance_officielle(page: str, code: str) -> str:
    """Le nom que l'index donne à ce code, ou "" s'il ne le connaît pas.

    La page liste la hiérarchie, puis un tableau dont la première cellule de
    chaque ligne porte le code et la deuxième son nom. Les cellules sont
    remplies d'entités `&nbsp;` qu'il faut rendre avant de comparer, sans quoi
    le code lu ne vaut jamais celui qu'on cherche.
    """
    for ligne in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cellules = [
            html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
            for c in re.findall(r"<td[^>]*>(.*?)</td>", ligne, re.S | re.I)
        ]
        if len(cellules) >= 2 and cellules[0].upper() == code.upper():
            return cellules[1]
    return ""


def meme_substance(attendue: str, officielle: str) -> bool:
    """Les deux noms désignent-ils la même substance ?

    L'index écrit en anglais et sans accent, la liste en français : « céfixime »
    et « cefixime », « acide acétylsalicylique » et « acetylsalicylic acid ».
    On compare donc sur une forme dépouillée, et l'un doit contenir l'autre.
    """
    a, o = sans_accents(attendue), sans_accents(officielle)
    if not o:
        return False
    return a == o or a in o or o in a


def main() -> int:
    molecules = lire_la_liste()
    if not molecules:
        print(f"Aucune molécule lue dans {LISTE}", file=sys.stderr)
        return 1

    print(f"  {len(molecules)} codes à confirmer, {DELAI_SECONDES} s entre deux requêtes.")
    print(f"  Les pages déjà en cache ({CACHE}) ne sont pas redemandées.\n")

    confirmes: list[tuple[str, str, str, str]] = []
    a_verifier: list[tuple[str, str, str, str]] = []

    with httpx.Client(headers={"User-Agent": AGENT}, follow_redirects=True) as client:
        for numero, substance, code in molecules:
            try:
                html = page_du_code(code, client)
            except httpx.HTTPError as erreur:
                a_verifier.append((numero, substance, code, f"inaccessible : {erreur}"))
                print(f"  {numero:>3}  {substance[:26]:<28} {code:<10} inaccessible")
                continue

            officielle = substance_officielle(html, code)
            if meme_substance(substance, officielle):
                confirmes.append((numero, substance, code, officielle))
                print(f"  {numero:>3}  {substance[:26]:<28} {code:<10} confirmé ({officielle})")
            else:
                motif = officielle or "code inconnu de l'index"
                a_verifier.append((numero, substance, code, motif))
                print(f"  {numero:>3}  {substance[:26]:<28} {code:<10} À VÉRIFIER — {motif}")

    lignes = [
        "# Codes ATC — confirmation auprès de la source officielle",
        "",
        "L'enseignant a remis les codes « à titre indicatif » et demande de les",
        "confirmer avant usage. La source est l'index ATC/DDD du centre",
        f"collaborateur de l'OMS, <{SOURCE}>.",
        "",
        "Son `robots.txt` n'interdit rien et demande dix secondes entre deux",
        "requêtes : le relevé daté est dans [`conformite/`](conformite/), et le",
        "script respecte ce délai. Chaque page est mise en cache, donc jamais",
        "redemandée.",
        "",
        f"**{len(confirmes)} confirmés, {len(a_verifier)} à vérifier.**",
        "",
        "| # | Substance | Code ATC | Nom à l'index |",
        "|---|---|---|---|",
    ]
    for numero, substance, code, officielle in confirmes:
        lignes.append(f"| {numero} | {substance} | `{code}` | {officielle} |")

    if a_verifier:
        lignes += [
            "",
            "## À vérifier",
            "",
            "| # | Substance | Code ATC | Ce que dit l'index |",
            "|---|---|---|---|",
        ]
        for numero, substance, code, motif in a_verifier:
            lignes.append(f"| {numero} | {substance} | `{code}` | {motif} |")

    lignes.append("")
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text("\n".join(lignes), encoding="utf-8")
    print(f"\n  {len(confirmes)} confirmés, {len(a_verifier)} à vérifier")
    print(f"  ecrit {SORTIE.relative_to(RACINE)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
