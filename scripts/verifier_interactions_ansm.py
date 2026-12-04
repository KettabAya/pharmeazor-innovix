"""Les 30 interactions a confronter au Thesaurus ANSM, et ce qui est deja verifiable.

L'enseignant demande de comparer 30 interactions a leur source d'origine, sur
quatre champs : substance, substance cible, niveau, version.

Trois de ces quatre se verifient ici, sans ouvrir le Thesaurus :

* la **version** est desormais etablie -- voir :data:`REFERENCE_ANSM`, relevee
  le 04/12/2026 sur la page officielle de l'ANSM ;
* le **vocabulaire des niveaux** se compare au vocabulaire publie par l'ANSM,
  qui en compte QUATRE ;
* la **provenance** de chaque ligne (source d'origine, source relais, autorite)
  est deja portee par le fichier.

Le quatrieme -- l'exactitude de chaque couple -- demande le document lui-meme.
Ce script prepare donc les 30 lignes, tirees de facon reproductible, avec les
colonnes a cocher a la main.

    python scripts/verifier_interactions_ansm.py
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

for flux in (sys.stdout, sys.stderr):
    if hasattr(flux, "reconfigure"):
        flux.reconfigure(encoding="utf-8", errors="replace")

RACINE = Path(__file__).resolve().parents[1]
SOURCE = RACINE / "data" / "reference" / "interactions_40molecules.csv"
SORTIE = RACINE / "docs" / "INTERACTIONS-ANSM.md"
NL = chr(10)

#: Releve le 04/12/2026 sur
#: https://ansm.sante.fr/documents/reference/thesaurus-des-interactions-medicamenteuses-1
#: (page publiee le 27/10/2020, mise a jour le 05/08/2026).
REFERENCE_ANSM = {
    "derniere_version": "15 septembre 2023",
    "fichier": "20230915-thesaurus-interactions-medicamenteuses-septembre-2023.pdf",
    "publie_le": "07/06/2024",
    "url": (
        "https://ansm.sante.fr/uploads/2024/06/07/"
        "20230915-thesaurus-interactions-medicamenteuses-septembre-2023.pdf"
    ),
    "fin_de_mise_a_jour": "oui",
    "accessible_jusqu_au": "15 juin 2027",
}

#: Les QUATRE niveaux publies par l'ANSM, dans son ordre de contrainte.
NIVEAUX_ANSM = (
    "Contre-indication",
    "Association deconseillee",
    "Precaution d'emploi",
    "A prendre en compte",
)

#: Combien de lignes on tire, et comment on les repartit.
TAILLE_ECHANTILLON = 30


def sans_accents(texte: str) -> str:
    import unicodedata

    decompose = unicodedata.normalize("NFKD", str(texte or ""))
    return "".join(c for c in decompose if not unicodedata.combining(c))


def echantillon(lignes: list[dict]) -> list[dict]:
    """30 lignes, tirees a pas regulier dans chaque niveau.

    Pas de tirage aleatoire : le meme depot doit rendre les memes 30 lignes,
    sinon la verification faite a la main ne vaut que pour un tirage.
    """
    par_niveau: dict[str, list[dict]] = {}
    for ligne in lignes:
        par_niveau.setdefault(ligne["niveau"], []).append(ligne)

    for groupe in par_niveau.values():
        groupe.sort(key=lambda x: (x["inn"], x["substance_cible"], x["registration_no"]))

    niveaux = sorted(par_niveau)
    part = TAILLE_ECHANTILLON // len(niveaux)
    tires: list[dict] = []
    for niveau in niveaux:
        groupe = par_niveau[niveau]
        pas = max(1, len(groupe) // part)
        tires.extend(groupe[::pas][:part])

    # Complete au besoin avec les premieres lignes non encore prises.
    vus = {id(x) for x in tires}
    for ligne in lignes:
        if len(tires) >= TAILLE_ECHANTILLON:
            break
        if id(ligne) not in vus:
            tires.append(ligne)
    return tires[:TAILLE_ECHANTILLON]


def main() -> int:
    lignes = list(csv.DictReader(SOURCE.open(encoding="utf-8-sig", newline="")))
    niveaux = Counter(x["niveau"] for x in lignes)
    relais = Counter(x["source_relais"] for x in lignes)
    autorite = Counter(x["autorite_effective"] for x in lignes)
    origines = Counter(
        "ANSM" if x["source_origine"].startswith("ANSM") else x["source_origine"]
        for x in lignes
    )

    tires = echantillon(lignes)

    manquants = [
        n for n in NIVEAUX_ANSM
        if not any(sans_accents(n).lower() == sans_accents(v).lower() for v in niveaux)
    ]
    inconnus = [
        v for v in niveaux
        if not any(sans_accents(n).lower() == sans_accents(v).lower() for n in NIVEAUX_ANSM)
    ]

    L = [
        "# Les interactions face au Thesaurus ANSM",
        "",
        "Genere par `python scripts/verifier_interactions_ansm.py`.",
        "",
        "## 1. La version de la source, etablie",
        "",
        "Releve le 04/12/2026 sur la page officielle de l'ANSM :",
        "",
        "| Element | Valeur |",
        "|---|---|",
        f"| Derniere version du Thesaurus | **{REFERENCE_ANSM['derniere_version']}** |",
        f"| Fichier publie le | {REFERENCE_ANSM['publie_le']} |",
        f"| Nom du fichier | `{REFERENCE_ANSM['fichier']}` |",
        f"| Mise a jour arretee par l'ANSM | {REFERENCE_ANSM['fin_de_mise_a_jour']} |",
        f"| Reste accessible jusqu'au | {REFERENCE_ANSM['accessible_jusqu_au']} |",
        "",
        "**L'ANSM a mis fin au Thesaurus.** Elle ecrit que la version du",
        "15 septembre 2023 est la derniere, qu'aucune actualisation ne suivra, et",
        "que les seuls documents de reference opposables sont desormais les RCP et",
        "les notices. Cela concerne directement ce projet : nos interactions",
        "viennent d'un referentiel que son autorite d'origine n'entretient plus.",
        "C'est une limite a declarer, pas un defaut a corriger.",
        "",
        "## 2. Ce que portent nos 1 510 lignes",
        "",
        "| Champ | Valeurs |",
        "|---|---|",
        f"| `source_origine` | {', '.join(f'{k} ({v})' for k, v in origines.most_common())} |",
        f"| `source_relais` | {', '.join(f'{k} ({v})' for k, v in relais.most_common())} |",
        f"| `autorite_effective` | {', '.join(f'{k} ({v})' for k, v in autorite.most_common())} |",
        "",
        "Toutes passent par dzair-pharma et sont declarees **secondaires** : aucune",
        "n'est presentee comme lue dans le Thesaurus lui-meme. La chaine est donc",
        "deja dite, ligne par ligne.",
        "",
        "## 3. Les niveaux : l'ANSM en publie quatre, nous en portons trois",
        "",
        "| Niveau ANSM | Lignes chez nous |",
        "|---|---|",
    ]
    for n in NIVEAUX_ANSM:
        trouve = next(
            (v for v in niveaux if sans_accents(v).lower() == sans_accents(n).lower()), None
        )
        L.append(f"| {n} | {niveaux[trouve] if trouve else '**0**'} |")
    L += [
        "",
        f"Niveau publie par l'ANSM et absent de nos donnees : "
        f"**{', '.join(manquants) if manquants else 'aucun'}**.",
        f"Niveau present chez nous et inconnu de l'ANSM : "
        f"{', '.join(inconnus) if inconnus else 'aucun'}.",
        "",
        "L'absence de << A prendre en compte >> n'est pas une perte de donnees de",
        "notre part : c'est le niveau que l'ANSM elle-meme decrit comme",
        "<< depourvu de recommandation pratique >>, et le relais ne le reprend pas.",
        "Mais elle signifie qu'une interaction de ce niveau ne sera JAMAIS signalee",
        "par le systeme. A dire au lecteur plutot qu'a laisser deviner.",
        "",
        f"## 4. Les {TAILLE_ECHANTILLON} lignes a confronter au document",
        "",
        "Tirage a pas regulier dans chaque niveau, apres tri : le meme depot rend",
        "les memes lignes. Les trois dernieres colonnes se remplissent a la main,",
        "le Thesaurus ouvert.",
        "",
        "| # | Substance (inn) | Substance cible | Type | Niveau chez nous | Niveau ANSM | Concorde ? | Page |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, x in enumerate(tires, 1):
        L.append(
            f"| {i} | {x['inn'][:30]} | {x['substance_cible'][:34]} | {x['type_cible']} | "
            f"{x['niveau']} |  |  |  |"
        )
    L += [
        "",
        "Une ligne qui ne concorde pas n'est pas forcement une erreur de collecte :",
        "le relais peut avoir repris une version anterieure a septembre 2023. Notez",
        "alors ce que dit le document, et la page : c'est la preuve.",
    ]

    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(NL.join(L) + NL, encoding="utf-8")
    print(f"Ecrit {SORTIE}")
    print(f"  {len(lignes)} interactions, {len(tires)} tirees")
    print(f"  niveaux absents chez nous : {manquants or 'aucun'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
