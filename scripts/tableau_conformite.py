"""Écrire le tableau de conformité demandé : une ligne par source.

L'enseignant demande, pour chaque source : le cas (1, 2 ou 3), la copie datée du
robots.txt et des conditions, la méthode de collecte et le nombre de documents.
Tout cela existe déjà, éparpillé — le registre des sources, les relevés de
``docs/conformite/``, les dossiers de ``data/raw/``. Un tableau écrit à la main
vieillirait dès la prochaine collecte ; celui-ci se régénère.

    python scripts/tableau_conformite.py

écrit ``docs/CONFORMITE.md``.
"""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("pip install pyyaml", file=sys.stderr)
    sys.exit(1)

RACINE = Path(__file__).resolve().parents[1]
REGISTRE = RACINE / "data" / "reference" / "source_registry.yaml"
RELEVES = RACINE / "docs" / "conformite"
SORTIE = RACINE / "docs" / "CONFORMITE.md"

# Les trois cas, tels que l'enseignant les a poses le 21/11 :
#
#   1. Rien ne l'interdit        -> automatisation limitee et respectueuse
#                                   (cache, delais, pas de collecte massive)
#   2. Conditions floues         -> collecte manuelle
#   3. Le site l'interdit        -> manuelle obligatoire, ou source ecartee
#
# Le cas ne se deduit pas d'un seul champ : il tient au robots.txt ET aux
# conditions d'utilisation. Il est donc pose ici, source par source, avec sa
# raison — un jugement se relit, il ne se calcule pas.
CAS: dict[str, tuple[int, str]] = {
    "anpp_rcp": (3, "Collecte manuelle obligatoire, demandée par l'enseignant."),
    "nomenclature": (1, "robots.txt n'interdit rien ; téléchargement manuel des fichiers publiés."),
    "ansm_thesaurus": (1, "robots.txt n'interdit rien ; thésaurus consulté, non aspiré."),
    "ansm_bdpm": (1, "robots.txt autorise les chemins publics ; réutilisation sous attribution."),
    "dzair_pharma": (3, "robots.txt interdit /api/, /admin et /diff. Recoupement manuel seulement."),
    "pharmnet": (2, "Aucune CGU identifiée au 13/11/2026 : conditions floues."),
    "ema": (2, "Conditions de réutilisation non confirmées pour un usage dérivé."),
    "dailymed": (2, "Droits de réutilisation des labels non confirmés."),
    "vidal": (3, "Les CGU interdisent toute reproduction sans consentement."),
    "medalgerie": (3, "robots.txt non vérifiable (certificat TLS invalide au 15/11/2026)."),
    "forums": (3, "Écartés du corpus par la règle du projet."),
}

# Ce que chaque source a effectivement fourni, et ou cela se trouve.
DOCUMENTS: dict[str, tuple[str, str]] = {
    "anpp_rcp": ("data/raw/notices", "*_rcp.pdf"),
    "nomenclature": ("data/raw/nomenclature", "*.xlsx"),
    "ansm_bdpm": ("data/raw/bdm", "**/*.pdf"),
    "dzair_pharma": ("data/raw/dzair", "*.json"),
    "pharmnet": ("data/raw/fiches_dzair/fiches", "*.json"),
}


def compter(source_id: str) -> str:
    """Combien de documents cette source a fournis, tels qu'ils sont au dépôt."""
    entree = DOCUMENTS.get(source_id)
    if not entree:
        return "—"
    dossier, motif = entree
    chemin = RACINE / dossier
    if not chemin.exists():
        return "0 *(non présent sur cette machine)*"
    return str(len(list(chemin.glob(motif))))


def releve(source: dict) -> str:
    """Le lien vers la copie datée du robots.txt, si elle a été prise."""
    base = (source.get("base_url") or "").removeprefix("https://").removeprefix("http://")
    hote = base.rstrip("/").split("/")[0]
    if not hote:
        return "—"
    for fichier in sorted(RELEVES.glob(f"robots-{hote}-*.txt")):
        # Le nom se termine par la date : robots-<hote>-AAAA-MM-JJ.txt
        date = fichier.stem[-10:]
        return f"[{date}](conformite/{fichier.name})"
    return "*non relevé*"


def methode(source: dict, cas: int) -> str:
    acces = source.get("access", "")
    if acces == "forbidden":
        return "écartée"
    if cas == 1:
        return "automatisée (cache, délais)"
    return "manuelle"


def main() -> int:
    sources = yaml.safe_load(REGISTRE.read_text(encoding="utf-8"))["sources"]

    lignes = [
        "# Tableau de conformité par source",
        "",
        "Régénéré par `python scripts/tableau_conformite.py`.",
        "",
        "Les trois cas, tels que posés le 21/11/2026 :",
        "",
        "1. **Rien ne l'interdit** — automatisation limitée et respectueuse",
        "   (cache, délais, pas de collecte massive).",
        "2. **Conditions floues** — collecte manuelle.",
        "3. **Le site l'interdit** — collecte manuelle obligatoire, ou source écartée.",
        "",
        "| Source | Pays | Rang | Cas | robots.txt daté | Méthode | Documents |",
        "|---|---|---|---|---|---|---|",
    ]

    raisons: list[str] = []
    for s in sources:
        sid = s.get("source_id", "?")
        cas, raison = CAS.get(sid, (2, "Cas non statué."))
        lignes.append(
            f"| `{sid}` | {s.get('country', '—')} | {s.get('authority', '—')} | {cas} | "
            f"{releve(s)} | {methode(s, cas)} | {compter(sid)} |"
        )
        raisons.append(f"- **`{sid}`** — cas {cas}. {raison}")

    lignes += ["", "## Pourquoi ce cas, source par source", ""]
    lignes += raisons
    lignes += [
        "",
        "## Ce qui n'est pas utilisé",
        "",
        "**Les données de démonstration d'interactions de Pharm'Net ne sont pas",
        "utilisées.** Les 1 510 interactions de `data/reference/interactions_40molecules.csv`",
        "portent toutes `source_origine = ANSM` et `source_relais = dzair_pharma` ;",
        "le fichier ne contient aucune occurrence de Pharm'Net. Ce qui vient de",
        "Pharm'Net, ce sont 853 fiches produit et 270 photographies, sans interaction.",
        "",
        "Sont également écartés : les prix, les stocks, les forums, les blogs et les",
        "réseaux sociaux.",
        "",
        "**Cinq passages d'une notice sont écartés à la recherche.** Le document",
        "`paracetamol_doliprane_2.4_notice` est l'OCR d'une photographie de notice",
        "papier, et son JSON source ne contient aucun texte de notice. Mesure du",
        "04/12/2026 : les cinq passages les plus abîmés des 69 278 du corpus en",
        "viennent tous, et les deux pires sont une table de doses pédiatriques par",
        "poids où « ml » est devenu « mt » et les milligrammes sont illisibles",
        "(« 4RO ma de lSml de suspension »). Un modèle qui citerait cela donnerait",
        "une dose fausse à un enfant, et aucune vérification ne pourrait le",
        "rattraper, puisque la dose juste n'est dans aucune de nos sources.",
        "",
        "Le filtre est `_illisible` dans `answer/pipeline.py`, appliqué sur les deux",
        "voies de recherche : au-delà de 0,5 % de signes de bruit, un passage n'est",
        "pas montré au modèle. Le passage suivant du corpus est à 0,35 %, et aucun",
        "autre document n'atteint le seuil. Les passages restent dans",
        "`passages_all.jsonl` : les retirer changerait la liste des identifiants et",
        "invaliderait le cache des embeddings pour toute l'équipe.",
        "",
        "Cette notice est à reprendre : il faut la ressaisir depuis le document",
        "d'origine, ou la retirer du corpus et déclarer la posologie pédiatrique de",
        "ce produit comme non couverte.",
        "",
        "**La posologie pédiatrique par poids du Doliprane 2,4 % n'est pas",
        "couverte.** Le tableau de doses du RCP a perdu l'alignement de ses",
        "colonnes à l'extraction. Le produit titre 2,4 %, soit 24 mg/ml, ce qui",
        "permet de vérifier chaque ligne par le calcul :",
        "",
        "| poids | volume | mg écrits | volume × 24 | |",
        "|---|---|---|---|---|",
        "| 5–6 kg | 3 ml | 72 mg | 72 | juste |",
        "| 7–8 kg | 4 ml | *absent* | 96 | |",
        "| 9–10 kg | 5 ml | 96 mg | 120 | **faux** |",
        "| 14–16 kg | 8 ml | 120 mg | 192 | **faux** |",
        "",
        "La colonne des milligrammes a glissé d'une ligne. Interrogé sur un enfant",
        "de 10 kg, le système répondait « 96 mg, soit 5 ml » — exactement ce que le",
        "document dit, et un cinquième de moins que la dose. Le contrôle des",
        "chiffres validait 3/3 : chaque nombre figure bien dans le passage, mais",
        "rien ne peut vérifier qu'un nombre appartient à la bonne ligne.",
        "",
        "Ces passages ne portent aucun signe de bruit : `_illisible` ne les voyait",
        "pas. Le filtre est `_tableau_disloque`, qui cherche deux cellules mises",
        "bout à bout — « 96 mg de 5 ml » là où un texte rédigé écrirait « 96 mg,",
        "soit 5 ml ». Trois passages des 69 278 portent cette signature, tous de ce",
        "produit ; une posologie rédigée qui mentionne un poids (`bdm-67770378`,",
        "« De 6 à 9 ans (22-30kg) : 1 demi comprimé par prise ») ne la porte pas et",
        "continue de répondre.",
        "",
        "La dose juste n'est dans aucune de nos sources. La déduire du titrage",
        "serait un calcul de notre part et non une citation : le système se taira",
        "donc sur ce point jusqu'à ce que le tableau soit ressaisi à la main.",
        "",
        "## Les copies datées",
        "",
        "Les relevés intégraux sont dans [`conformite/`](conformite/), à la date où",
        "ils ont été pris. Le relevé détaillé de dzair-pharma, demandé en semaine 1,",
        "est dans [`conformite/dzair-pharma-2026-11-15.md`](conformite/dzair-pharma-2026-11-15.md).",
        "",
    ]

    SORTIE.write_text("\n".join(lignes), encoding="utf-8")
    print(f"ecrit {SORTIE.relative_to(RACINE)} — {len(sources)} sources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
