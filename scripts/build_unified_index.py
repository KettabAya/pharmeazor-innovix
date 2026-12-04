"""Réunir en un seul index les passages des RCP, de la base française et du registre.

Trois fichiers entrent, un seul sort. Chacun nomme ses champs à sa façon — « section »
ici, « section_type » là ; « source_id » ici, « source_name » là — alors chaque passage
est ramené à un vocabulaire commun avant d'être écrit, faute de quoi la moitié du corpus
paraît sans provenance.

Sont écartés :
  - les textes rigoureusement identiques, d'où qu'ils viennent
  - les formules de pied de page (pharmacovigilance, en-têtes de RCP)
  - les interactions répétées à l'identique d'une marque à l'autre

Entrée :
  data/processed/passages.jsonl              RCP et notices
  data/processed/passages_bdm.jsonl          base de données publique française
  data/processed/corpus_40molecules.jsonl    registre et nomenclature

Sortie :
  data/processed/passages_all.jsonl
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

import yaml

from pharmeazor.collect.registry import SOURCES_EQUIVALENTES
from pharmeazor.normalize.substance import parse_inn, substances_de

RACINE = Path(__file__).resolve().parents[1]
PROCESSED = Path("data/processed")
OUT_FILE = PROCESSED / "passages_all.jsonl"

INPUT_FILES = [
    PROCESSED / "passages.jsonl",
    PROCESSED / "passages_bdm.jsonl",
    PROCESSED / "corpus_40molecules.jsonl",
]

# Un champ, plusieurs noms selon le fichier d'origine. Le premier trouvé l'emporte.
from pharmeazor.normalize.intitule import bases_du_passage  # noqa: E402

ALIASES = {
    "section": ("section", "section_type"),
    "source_id": ("source_id", "source_name"),
    "authority": ("authority", "autorite"),
    "doc_id": ("doc_id", "document"),
    "dci": ("dci", "molecule"),
    "country": ("country", "pays"),
}

# Un passage qui commence par l'une de ces phrases n'apprend rien : il est écarté.
BOILERPLATE_PREFIXES = (
    "Comme tous les médicaments",
    "ment est importante",
    "Déclaration des effets secondaires",
    "Déclaration des effets indésirables",
    "Que contient cette notice",
    "Informations destinées aux professionnels",
    "ANNEXE I",
    "RESUME DES CARACTERISTIQUES",
)


def _bases(*noms: str | None) -> tuple[str, ...]:
    """Les substances citees, debarrassees de leurs sels, sans doublon."""
    vues: list[str] = []
    for nom in noms:
        for partie in substances_de(nom):
            base = (parse_inn(partie).base or partie).strip().upper()
            if base and base not in vues:
                vues.append(base)
    return tuple(vues)


@lru_cache(maxsize=1)
def _pays_par_source() -> dict[str, str]:
    """Le pays de chaque source, lu une fois au registre.

    Les passages des RCP ne le portent pas : il vit au registre des sources, et
    sans lui on ne peut pas faire remonter l'algerien avant le francais.
    """
    chemin = RACINE / "data" / "reference" / "source_registry.yaml"
    try:
        sources = yaml.safe_load(chemin.read_text(encoding="utf-8"))["sources"]
    except (OSError, KeyError, yaml.YAMLError):
        return {}
    return {s["source_id"]: s["country"] for s in sources
            if s.get("source_id") and s.get("country")}


def _autorite(p: dict) -> int:
    try:
        return int(p.get("authority") or p.get("autorite") or 0)
    except (TypeError, ValueError):
        return 0


def _remplacer(retenu: dict, venu: dict) -> bool:
    """Deux sources portent le même texte : garder la mieux classée, nommer l'autre.

    Le même paragraphe figure souvent dans le RCP et dans la notice d'un même
    produit. En gardant simplement le premier lu, l'index retenait 131 fois la
    notice française (rang 3) et jetait le RCP algérien officiel (rang 5) --
    l'inverse de la règle du projet, et par le seul effet de l'ordre de lecture.

    Le passage retenu est remplacé sur place, pour que l'ordre du fichier ne
    change pas, et les deux sources sont consignées dans ``sources_identiques``
    afin qu'aucune provenance ne disparaisse.

    Rend True si le passage retenu a cédé sa place.
    """
    sources = retenu.setdefault(
        "sources_identiques", [retenu.get("source_id")] if retenu.get("source_id") else []
    )
    if venu.get("source_id") and venu["source_id"] not in sources:
        sources.append(venu["source_id"])

    if _autorite(venu) <= _autorite(retenu):
        return False

    # La source mieux classée prend la place, et hérite de la liste des sources.
    retenu.clear()
    retenu.update(venu)
    retenu["sources_identiques"] = sources
    return True


#: Les sources dont le passage commence par l'intitule du document. Les autres
#: (nomenclature, equivalents, thesaurus) portent deja leurs substances.
_SOURCES_A_INTITULE = ("bdm-", "ansm-", "anpp-")


def _intitule_du_passage(p: dict) -> str:
    """L'intitule du document, quand le passage commence par lui.

    ``build_index.py`` prefixe chaque passage de
    ``<intitule> — <rubrique>. <contenu>``. On ne lit donc que ce qui precede le
    tiret cadratin, et seulement pour les sources qui ecrivent cet en-tete.
    """
    doc = str(p.get("doc_id") or p.get("document") or "")
    if not doc.startswith(_SOURCES_A_INTITULE):
        return ""

    tete = (p.get("text") or "").split("—", 1)
    return tete[0].strip() if len(tete) > 1 else ""


def normaliser(p: dict) -> dict:
    """Donner au passage le vocabulaire commun, sans rien perdre de l'ancien.

    Les anciens noms sont conservés à côté des nouveaux : du code écrit avant cette
    unification continue de lire ce qu'il lisait.
    """
    sortie = dict(p)
    for canonique, noms in ALIASES.items():
        for nom in noms:
            valeur = p.get(nom)
            if valeur not in (None, ""):
                sortie[canonique] = valeur
                break
    # « section_type » reste lisible pour le code qui le cherche encore.
    if "section" in sortie:
        sortie.setdefault("section_type", sortie["section"])

    # Les substances, pour que la recherche retrouve un passage sans
    # identifiant de produit.
    #
    # Pour les RCP et notices francais, elles sont lues dans l'INTITULE du
    # document -- la premiere ligne du passage -- et non dans << dci >>, qui
    # vient du nom du dossier de collecte. Mesure du 04/12/2026 : 317 des 974
    # intitules du corpus francais annoncent une association, et tous portaient
    # une seule substance ; un passage de DOLIRHUMEPRO (paracetamol +
    # pseudoephedrine + doxylamine) etait donc rendu a une question sur le
    # paracetamol seul. Voir pharmeazor.normalize.intitule.
    #
    # On ne retranche jamais : si l'intitule n'apprend rien, l'ancienne valeur
    # reste.
    intitule = _intitule_du_passage(sortie)
    if intitule:
        lues = bases_du_passage(intitule, sortie.get("dci"))
        if lues:
            sortie["dci_bases"] = lues

    if not sortie.get("dci_bases") and sortie.get("dci"):
        sortie["dci_bases"] = list(_bases(sortie["dci"]))

    # Le pays, que seul le registre des sources connait pour les RCP.
    if not sortie.get("country"):
        source = sortie.get("source_id", "")
        pays = _pays_par_source().get(SOURCES_EQUIVALENTES.get(source, source))
        if pays:
            sortie["country"] = pays

    return sortie


def interaction_key(p: dict) -> tuple | None:
    """Deux marques, une même interaction : la reconnaître pour ne la garder qu'une fois."""
    if p.get("section") != "interactions":
        return None
    text = p.get("text", "")
    if " entre " not in text or " et " not in text:
        return None
    niveau = ""
    if "Niveau de l'interaction : " in text:
        niveau = text.split("Niveau de l'interaction : ", 1)[1].split(".", 1)[0].strip()
    return (
        text.split(" entre ", 1)[1].split(" et ", 1)[0].strip(),
        text.split(" et ", 1)[1].split(".", 1)[0].strip(),
        niveau,
    )


def main() -> int:
    manquants = [f for f in INPUT_FILES if not f.exists()]
    if manquants:
        print("Fichiers d'entrée introuvables :", file=sys.stderr)
        for f in manquants:
            print(f"  {f}", file=sys.stderr)
        print(
            "\nL'index serait construit sans eux, et les sections qu'ils seuls "
            "apportent seraient absentes sans que rien ne le signale.",
            file=sys.stderr,
        )
        return 1

    #: Où se trouve, dans ``merged``, le passage déjà retenu pour ce texte.
    position_du_texte: dict[str, int] = {}
    seen_interactions: set[tuple] = set()
    merged: list[dict] = []
    remplaces = 0

    for input_file in INPUT_FILES:
        added = skipped_dup = skipped_boiler = skipped_inter = 0
        with input_file.open(encoding="utf-8") as fh:
            for line in fh:
                p = normaliser(json.loads(line))
                text = p.get("text", "")

                if text in position_du_texte:
                    skipped_dup += 1
                    # Le même texte figure dans deux sources : celle qui reste
                    # doit être la mieux classée, et l'autre être nommée.
                    if _remplacer(merged[position_du_texte[text]], p):
                        remplaces += 1
                    continue
                if any(text.startswith(prefix) for prefix in BOILERPLATE_PREFIXES):
                    skipped_boiler += 1
                    continue

                ikey = interaction_key(p)
                if ikey and ikey in seen_interactions:
                    skipped_inter += 1
                    continue
                if ikey:
                    seen_interactions.add(ikey)

                position_du_texte[text] = len(merged)
                merged.append(p)
                added += 1

        print(
            f"  {input_file.name}: +{added}, -{skipped_dup} identiques, "
            f"-{skipped_boiler} pieds de page, -{skipped_inter} interactions répétées"
        )

    if remplaces:
        print(f"  {remplaces} passage(s) cédés à une source mieux classée")

    with OUT_FILE.open("w", encoding="utf-8") as fh:
        for p in merged:
            fh.write(json.dumps(p, ensure_ascii=False) + "\n")

    sans_source = sum(1 for p in merged if not p.get("source_id"))
    print(f"\nRéunis : {len(merged)} passages -> {OUT_FILE}")
    if sans_source:
        print(f"Attention : {sans_source} passages sans source_id.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
