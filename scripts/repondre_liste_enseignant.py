"""Répondre à la liste des 40 médicaments remise par l'enseignant.

Le fichier `config/Projet2_Liste_40_medicaments.xlsx` demande, pour chaque
molécule : est-elle présente dans la nomenclature algérienne — oui, non ou à
vérifier — et ce qui est utile à noter. La réponse existe déjà dans nos
tables ; elle n'avait simplement jamais été reportée dans son fichier.

Ce script la reporte, en citant à chaque ligne de quoi la vérifier : le nombre
de produits enregistrés, un nom commercial rencontré, et la version de la
nomenclature consultée.

    python scripts/repondre_liste_enseignant.py

écrit `config/Projet2_Liste_40_medicaments_rempli.xlsx`, sans toucher à
l'original.
"""

from __future__ import annotations

import csv
import sys
import unicodedata
from collections import Counter
from pathlib import Path

try:
    import openpyxl
except ImportError:
    print("pip install openpyxl", file=sys.stderr)
    sys.exit(1)

RACINE = Path(__file__).resolve().parents[1]
LISTE = RACINE / "config" / "Projet2_Liste_40_medicaments.xlsx"
SORTIE = RACINE / "config" / "Projet2_Liste_40_medicaments_rempli.xlsx"
CATALOGUE = RACINE / "data" / "reference" / "drugs_40molecules.csv"
RETRAITS = RACINE / "data" / "reference" / "retraits_40molecules.csv"

COLONNE_PRESENT = 5  # « Présent dans la nomenclature algérienne ? »
COLONNE_REMARQUES = 6  # « Remarques »

#: Les molécules que l'enseignant écrit en association. La nomenclature les
#: enregistre sous le nom de leurs composants, alors on cherche ceux-ci.
COMPOSANTS: dict[str, tuple[str, ...]] = {
    "PARACETAMOL + CODEINE": ("PARACETAMOL", "CODEINE"),
    "AMOXICILLINE + ACIDE CLAVULANIQUE": ("AMOXICILLINE", "ACIDE CLAVULANIQUE"),
    "COTRIMOXAZOLE (SULFAMETHOXAZOLE + TRIMETHOPRIME)": (
        "SULFAMETHOXAZOLE",
        "TRIMETHOPRIME",
    ),
}


def sans_accents(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte or "")
    return "".join(c for c in decompose if not unicodedata.combining(c)).upper().strip()


def lire(chemin: Path) -> list[dict]:
    if not chemin.exists():
        print(f"Introuvable : {chemin}", file=sys.stderr)
        sys.exit(1)
    with chemin.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def cherchee(nom: str) -> tuple[str, ...]:
    """Les noms à chercher dans la nomenclature pour cette ligne de la liste."""
    propre = sans_accents(nom)
    return COMPOSANTS.get(propre, (propre,))


def lignes_du_catalogue(noms: tuple[str, ...], catalogue: list[dict]) -> list[dict]:
    return [
        ligne
        for ligne in catalogue
        if all(n in sans_accents(ligne.get("inn", "")) for n in noms)
    ]


def lignes_retirees(noms: tuple[str, ...], retraits: list[dict]) -> list[dict]:
    return [
        ligne
        for ligne in retraits
        if all(n in sans_accents(ligne.get("inn", "")) for n in noms)
    ]


def est_une_association(inn: str) -> bool:
    """Ce produit contient-il plusieurs substances ?

    La nomenclature les sépare par « / » ou « + ». Le test ne peut pas porter
    sur l'égalité avec le nom cherché : elle écrit la substance avec son sel —
    « AMOXICILLINE TRIHYDRATEE EXPRIME EN AMOXICILLINE » — et tout produit
    passerait alors pour une association.
    """
    texte = sans_accents(inn)
    return "/" in texte or "+" in texte


def toujours_en_association(noms: tuple[str, ...], produits: list[dict]) -> bool:
    """La molécule n'apparaît-elle QUE dans des associations ?

    Un diurétique comme l'hydrochlorothiazide ne se vend pratiquement jamais
    seul : le dire change la réponse, de « absent » à « présent, mais associé ».
    """
    if len(noms) > 1:
        return False
    return all(est_une_association(p.get("inn", "")) for p in produits)


def version_source(produits: list[dict]) -> str:
    versions = Counter(p.get("source_version", "") for p in produits if p.get("source_version"))
    return versions.most_common(1)[0][0] if versions else ""


def exemple_de_marque(produits: list[dict]) -> str:
    for p in produits:
        marque = (p.get("brand_name") or "").strip()
        if marque:
            dosage = (p.get("strength_raw") or "").strip()
            return f"{marque} {dosage}".strip()
    return ""


def repondre(nom: str, catalogue: list[dict], retraits: list[dict]) -> tuple[str, str]:
    """La réponse pour une molécule, et de quoi la vérifier."""
    noms = cherchee(nom)
    produits = lignes_du_catalogue(noms, catalogue)
    retires = lignes_retirees(noms, retraits)
    version = version_source(produits) or version_source(retires)
    source = f"nomenclature {version}" if version else "nomenclature nationale"

    if produits and toujours_en_association(noms, produits):
        notes = [
            f"{len(produits)} produits enregistrés, tous en association "
            f"(ex. {exemple_de_marque(produits) or produits[0].get('inn', '')})",
            "jamais rencontrée seule dans la nomenclature",
            source,
        ]
        return "à vérifier", " ; ".join(notes)

    if produits:
        notes = [f"{len(produits)} produits enregistrés"]
        marque = exemple_de_marque(produits)
        if marque:
            notes.append(f"ex. {marque}")
        formes = Counter(
            (p.get("form") or "").strip() for p in produits if (p.get("form") or "").strip()
        )
        if formes:
            notes.append("formes : " + ", ".join(f for f, _ in formes.most_common(3)))
        if retires:
            notes.append(f"{len(retires)} retirés par ailleurs")
        notes.append(source)
        return "oui", " ; ".join(notes)

    if retires:
        feuilles = Counter(
            (r.get("source_sheet") or "").strip() for r in retires if r.get("source_sheet")
        )
        detail = ", ".join(f"{n} en « {f} »" for f, n in feuilles.most_common())
        notes = [
            "absente de la nomenclature en vigueur",
            detail or f"{len(retires)} lignes de retrait",
            source,
        ]
        return "non", " ; ".join(notes)

    return "à vérifier", f"aucun produit trouvé dans nos relevés ; {source}"


def main() -> int:
    catalogue = lire(CATALOGUE)
    retraits = lire(RETRAITS)

    classeur = openpyxl.load_workbook(LISTE)
    feuille = classeur["Médicaments"]

    comptes: Counter = Counter()
    for ligne in range(2, feuille.max_row + 1):
        nom = feuille.cell(row=ligne, column=3).value
        if not nom:
            continue
        reponse, remarques = repondre(str(nom), catalogue, retraits)
        feuille.cell(row=ligne, column=COLONNE_PRESENT).value = reponse
        feuille.cell(row=ligne, column=COLONNE_REMARQUES).value = remarques
        comptes[reponse] += 1
        print(f"  {str(feuille.cell(row=ligne, column=1).value):>3}  {str(nom)[:34]:<36} {reponse:<12} {remarques[:52]}")

    classeur.save(SORTIE)
    print()
    for reponse, n in comptes.most_common():
        print(f"  {reponse:<14} {n}")
    print(f"\necrit {SORTIE.relative_to(RACINE)} (l'original n'est pas touche)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
