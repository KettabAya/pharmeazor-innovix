"""Lire les substances dans l'intitule d'un document, et non dans son dossier.

Mesure du 04/12/2026 : ``scripts/build_index.py`` ecrivait ``molecule`` depuis le
NOM DU DOSSIER de collecte, pas depuis le document. Un RCP de DOLIRHUMEPRO
(PARACETAMOL + PSEUDOEPHEDRINE + DOXYLAMINE) ramasse dans le dossier
``paracetamol/`` portait donc ``dci_bases = ['PARACETAMOL']``, et une question
sur les contre-indications du DOLIPRANE recevait quatre passages sur cinq venant
de ce produit-la. Le modele lisait des contre-indications de pseudoephedrine et
les attribuait au paracetamol.

L'intitule, lui, dit la verite : il est la premiere ligne de chaque passage.

Sur les 974 intitules distincts du corpus francais, mesure du 04/12/2026 :

    657 ne portent qu'UNE substance
    121 sont des associations entierement nommees
    196 annoncent une association sans la nommer entierement

Ces 196 la l'annoncent soit par un dosage compose (<< 75 mg/75 mg >>), soit par
un separateur entre deux noms en capitales, alors que le vocabulaire du projet
ne connait pas toutes leurs substances -- il ne couvre que les 40 molecules de
l'etude. Pour celles-la, on ajoute :data:`SENTINELLE_NON_NOMMEE` aux substances
connues : le filtre de
``pipeline._concerne`` exige que TOUTES les substances d'un passage soient
demandees, donc la sentinelle suffit a ecarter le passage d'une question qui ne
porte que sur une substance -- sans qu'il faille un champ ni un code en plus.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

__all__ = [
    "SENTINELLE_NON_NOMMEE",
    "est_une_association",
    "sans_accents",
    "substances_de_l_intitule",
    "vocabulaire_des_substances",
]

#: Marque un passage dont l'intitule annonce une association sans la nommer
#: entierement. Entre parentheses et avec une espace : aucune DCI ne s'ecrit
#: ainsi, donc aucune question ne peut la demander par hasard.
SENTINELLE_NON_NOMMEE = "(SUBSTANCE NON NOMMEE)"

#: Un dosage compose : << 75 mg/75 mg >>, << 500 mg/62,5 mg >>, << 1 g/125 mg >>.
_DOSAGE_COMPOSE = re.compile(
    r"\d\s*(?:mg|g|ml|mcg|µg|ui|%)?\s*/\s*\d",
    re.IGNORECASE,
)

#: Les separateurs qu'un intitule francais met entre deux substances.
_SEPARATEURS = re.compile(r"[/+]| ET ")

#: Les fichiers de reference qui nomment des substances, et leurs colonnes.
_SOURCES_DU_VOCABULAIRE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("drugs_40molecules.csv", ("inn",)),
    ("equivalents_40molecules.csv", ("inn", "inn_produit")),
    ("interactions_40molecules.csv", ("inn", "substance_cible")),
)

#: Sous cette longueur, un nom de substance se retrouve par hasard dans un mot.
_LONGUEUR_MINIMALE = 4


def sans_accents(texte: object) -> str:
    """Majuscules, sans accents : la forme sous laquelle on compare."""
    decompose = unicodedata.normalize("NFKD", str(texte or ""))
    return "".join(c for c in decompose if not unicodedata.combining(c)).upper()


def _lire(chemin: Path) -> list[dict[str, str]]:
    with chemin.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


@lru_cache(maxsize=4)
def vocabulaire_des_substances(dossier_reference: Path | None = None) -> frozenset[str]:
    """Les noms de substances que le projet connait, sans accents, en majuscules.

    Trois fichiers, parce qu'aucun ne suffit : la nomenclature donne les DCI des
    produits algeriens, le fichier des equivalents donne les sels tels que les
    produits les ecrivent, et le thesaurus ANSM donne les partenaires
    d'association qui ne sont pas eux-memes au catalogue (HYDROCHLOROTHIAZIDE,
    ACIDE CLAVULANIQUE, PSEUDOEPHEDRINE...).
    """
    if dossier_reference is None:
        from pharmeazor.config import settings

        dossier_reference = settings.reference_dir

    noms: set[str] = set()
    for fichier, colonnes in _SOURCES_DU_VOCABULAIRE:
        chemin = Path(dossier_reference) / fichier
        if not chemin.exists():
            continue
        for ligne in _lire(chemin):
            for colonne in colonnes:
                for morceau in _SEPARATEURS.split(sans_accents(ligne.get(colonne))):
                    morceau = morceau.strip()
                    if len(morceau) >= _LONGUEUR_MINIMALE:
                        noms.add(morceau)
    return frozenset(noms)


@lru_cache(maxsize=4)
def _motifs(vocabulaire: frozenset[str]) -> tuple[tuple[str, re.Pattern], ...]:
    """Les noms du vocabulaire, du plus long au plus court.

    Du plus long d'abord : sinon << ACIDE ACETYLSALICYLIQUE >> serait reconnu
    comme << ACIDE >>, et le reste du nom resterait a chercher.
    """
    return tuple(
        (nom, re.compile(r"(?<![A-Z])" + re.escape(nom) + r"(?![A-Z])"))
        for nom in sorted(vocabulaire, key=len, reverse=True)
    )


#: Ce qui precede la premiere minuscule : dans un intitule de la base francaise,
#: le produit et ses substances sont en capitales, la forme galenique ne l'est
#: pas. << DOLIRHUMEPRO PARACETAMOL, PSEUDOEPHEDRINE ET DOXYLAMINE, comprime >>
#: se coupe donc juste avant << comprime >>.
_PARTIE_EN_CAPITALES = re.compile(r"^[^a-z]+")

#: Un separateur de substances, entre deux noms en capitales.
_ENTRE_SUBSTANCES = re.compile(r"[A-Z]{3}\s*[,/+]\s*[A-Z]{3}|[A-Z]{3}\s+ET\s+[A-Z]{3}")


def est_une_association(intitule: str) -> bool:
    """L'intitule annonce-t-il plusieurs substances ?

    Deux signes, et l'un suffit : un dosage compose, ou un separateur entre deux
    noms en capitales.

    Le decoupage se fait sur la CASSE, pas sur la ponctuation. Mesure du
    04/12/2026 : s'arreter a la premiere virgule -- pour eviter de lire le
    << et >> de << poudre et solvant pour solution >> -- coupait aussi
    << DOLIRHUMEPRO PARACETAMOL, PSEUDOEPHEDRINE ET DOXYLAMINE >> apres
    PARACETAMOL, ou la virgule separe justement deux substances. Or la forme
    galenique s'ecrit en minuscules et les substances en capitales : la casse
    separe les deux sans se tromper.
    """
    texte = sans_accents(intitule)
    if _DOSAGE_COMPOSE.search(texte):
        return True

    capitales = _PARTIE_EN_CAPITALES.match(intitule)
    if not capitales:
        return False

    return bool(_ENTRE_SUBSTANCES.search(sans_accents(capitales.group())))


def substances_de_l_intitule(
    intitule: str,
    vocabulaire: frozenset[str] | None = None,
) -> tuple[str, ...]:
    """Les substances que cet intitule nomme, dans l'ordre alphabetique.

    Rend un tuple vide quand l'intitule ne nomme que la marque : c'est a
    l'appelant de decider du repli, puisque lui seul sait ce que le dossier de
    collecte annoncait.
    """
    if vocabulaire is None:
        vocabulaire = vocabulaire_des_substances()

    texte = sans_accents(intitule)
    trouves: list[str] = []

    for nom, motif in _motifs(vocabulaire):
        if motif.search(texte):
            trouves.append(nom)
            # Efface le nom trouve pour qu'un nom plus court inclus dedans ne
            # soit pas compte une seconde fois.
            texte = motif.sub(" " * len(nom), texte)

    return tuple(sorted(trouves))


def _une_marque_precede_la_substance(intitule: str, nommees: list[str]) -> bool:
    """La substance nommee est-elle precedee d'autre chose que son propre nom ?

    << DAFALGAN CODEINE >> ne porte ni separateur ni dosage compose, et pourtant
    c'est une association : DAFALGAN est une marque, et cette marque porte du
    paracetamol que l'intitule ne nomme pas. Quand une seule substance est
    nommee et qu'elle n'ouvre pas l'intitule, ce qui la precede est donc une
    marque -- et une marque qui tient a nommer UNE substance en nomme rarement
    la seule qu'elle contient.

    Mesure du 04/12/2026 : six intitules du corpus sont dans ce cas, soit 272
    passages, et les six sont bien des associations -- COQUELUSEDAL PARACETAMOL
    (paracetamol + extraits vegetaux), DAFALGAN CODEINE (paracetamol + codeine)
    et SPIRAMYCINE METRONIDAZOLE (dont la spiramycine n'est pas au vocabulaire
    des 40 molecules de l'etude). Aucun faux positif sur les 974 intitules.
    """
    if len(nommees) != 1:
        return False
    return not sans_accents(intitule).startswith(nommees[0])


def bases_du_passage(
    intitule: str,
    repli: object = None,
    vocabulaire: frozenset[str] | None = None,
) -> list[str]:
    """Les ``dci_bases`` a inscrire sur un passage de ce document.

    Trois cas, mesures sur le corpus :

    * l'intitule nomme les substances -> on les prend, elles viennent du
      document lui-meme ;
    * il ne nomme que la marque et n'annonce pas d'association -> on retombe sur
      ce que le dossier de collecte disait ;
    * il annonce une association sans la nommer entierement -> on ajoute
      :data:`SENTINELLE_NON_NOMMEE`, pour qu'une question portant sur une seule
      substance ne puisse pas recuperer ce passage.
    """
    nommees = list(substances_de_l_intitule(intitule, vocabulaire))
    association = est_une_association(intitule) or _une_marque_precede_la_substance(
        intitule, nommees
    )

    if not nommees and repli:
        for morceau in _SEPARATEURS.split(sans_accents(repli)):
            morceau = morceau.strip()
            if len(morceau) >= _LONGUEUR_MINIMALE and morceau not in nommees:
                nommees.append(morceau)

    if association and len(nommees) < 2:
        nommees.append(SENTINELLE_NON_NOMMEE)

    return nommees
