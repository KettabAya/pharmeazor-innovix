"""Encoder le corpus en vecteurs, par tranches, et pouvoir reprendre.

Pourquoi ce script existe
-------------------------
``EmbIndex()`` encode les 69 278 passages en un seul appel a ``model.encode``
et n'ecrit sur le disque qu'a la toute fin. Mesure du 03/12/2026 sur un
i7-1270P, 12 coeurs : 13,5 secondes par lot de 32 passages, soit **huit
heures**. Un Ctrl-C, une mise en veille ou une coupure a la septieme heure ne
laissait rien du tout.

Ce script fait exactement le meme calcul -- meme modele, meme prefixe
``passage: ``, memes vecteurs normalises -- mais il ecrit une tranche a la
fois. Relance, il repart de la ou il s'est arrete.

Il evite aussi une concurrence inutile. ``scripts/run_retrieval_eval.py``
construit les deux index : les 69 278 listes de mots que garde ``rank_bm25``
occupent la memoire pendant que le modele travaille, et sur une machine de
15 Go la pagination ralentit le calcul. Ici, le modele est seul.

Une fois le fichier ecrit, ``run_retrieval_eval.py`` le relit en quelques
secondes au lieu de recalculer : c'est le meme cache, aux memes noms, verifie
par les memes identifiants.

Usage
-----
    python scripts/construire_embeddings.py
    python scripts/construire_embeddings.py --tranche 1024
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

# Les constantes viennent du module, jamais recopiees : si le modele ou un
# nom de fichier change la-bas, ce script suit au lieu de produire un cache
# que ``_cache_utilisable`` refusera.
from pharmeazor.retrieve.search_emb import (
    EMB_FILE,
    IDS_FILE,
    MODEL_NAME,
    PASSAGES_FILE,
)

RACINE = Path(__file__).resolve().parents[1]


def _absolu(chemin: Path) -> Path:
    """Les chemins du module sont relatifs : on les ancre a la racine du depot.

    Sinon le script ne marcherait que lance depuis la racine, et ecrirait
    ailleurs sans le dire.
    """
    return chemin if chemin.is_absolute() else RACINE / chemin


PASSAGES = _absolu(PASSAGES_FILE)
EMB = _absolu(EMB_FILE)
IDS = _absolu(IDS_FILE)
EMB_PARTIEL = EMB.with_suffix(".partiel.npy")
IDS_PARTIEL = EMB.with_suffix(".partiel.json")


def _reprendre(ids_attendus: list[str]) -> tuple[np.ndarray | None, int]:
    """Ce qui a deja ete calcule, s'il correspond bien a ce corpus-ci.

    La verification est la meme que celle de ``EmbIndex`` : les identifiants
    deja faits doivent etre le debut exact de ceux qu'on attend. Un corpus
    reconstruit entre deux lancements change cet ordre, et des vecteurs
    rattaches aux mauvais passages ne se verraient nulle part.
    """
    if not (EMB_PARTIEL.exists() and IDS_PARTIEL.exists()):
        return None, 0
    try:
        faits = json.loads(IDS_PARTIEL.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, 0
    if ids_attendus[: len(faits)] != faits:
        print("La tranche deja calculee ne correspond pas a ce corpus. On repart de zero.")
        return None, 0
    vecteurs = np.load(EMB_PARTIEL)
    if len(vecteurs) != len(faits):
        print("La tranche deja calculee est incomplete. On repart de zero.")
        return None, 0
    print(f"Reprise : {len(faits)} passages deja encodes.")
    return vecteurs, len(faits)


def main() -> int:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument(
        "--tranche",
        type=int,
        default=2048,
        help="passages ecrits sur le disque d'un coup (defaut 2048, ~15 min)",
    )
    analyseur.add_argument("--lot", type=int, default=32, help="batch_size du modele")
    arguments = analyseur.parse_args()

    if not PASSAGES.exists():
        print(f"{PASSAGES} est absent.", file=sys.stderr)
        print("Lancez d'abord : python scripts/build_unified_index.py", file=sys.stderr)
        return 1

    passages = [json.loads(ligne) for ligne in PASSAGES.open(encoding="utf-8")]
    ids_attendus = [p["passage_id"] for p in passages]
    textes = [f"passage: {p['text']}" for p in passages]
    print(f"{len(textes)} passages a encoder.")

    modele = SentenceTransformer(MODEL_NAME)
    # La dimension est mesuree, pas demandee : selon la version de
    # sentence-transformers la methode s'appelle get_sentence_embedding_dimension
    # ou get_embedding_dimension, et l'equipe n'a pas tous la meme version.
    dimension = len(modele.encode(["passage: mesure"], normalize_embeddings=True)[0])

    vecteurs = np.zeros((len(textes), dimension), dtype=np.float32)
    deja, depart = _reprendre(ids_attendus)
    if deja is not None:
        vecteurs[:depart] = deja
    faits = depart

    debut = time.monotonic()
    while faits < len(textes):
        fin = min(faits + arguments.tranche, len(textes))
        vecteurs[faits:fin] = modele.encode(
            textes[faits:fin],
            batch_size=arguments.lot,
            normalize_embeddings=True,
            show_progress_bar=True,
        )
        faits = fin

        np.save(EMB_PARTIEL, vecteurs[:faits])
        IDS_PARTIEL.write_text(json.dumps(ids_attendus[:faits]), encoding="utf-8")

        ecoule = time.monotonic() - debut
        vitesse = (faits - depart) / ecoule if ecoule else 0
        reste = (len(textes) - faits) / vitesse / 60 if vitesse else 0
        print(
            f"  {faits}/{len(textes)} passages ecrits "
            f"| {vitesse:.1f} passages/s | reste environ {reste:.0f} min",
            flush=True,
        )

    np.save(EMB, vecteurs)
    IDS.write_text(json.dumps(ids_attendus), encoding="utf-8")
    EMB_PARTIEL.unlink(missing_ok=True)
    IDS_PARTIEL.unlink(missing_ok=True)
    print(f"Ecrit {EMB} {vecteurs.shape} et {IDS}.")
    print("run_retrieval_eval.py relira ce cache au lieu de recalculer.")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        # La console Windows est en cp1252 : une fleche dans une barre de
        # progression suffirait a tuer le script avant le premier calcul.
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
