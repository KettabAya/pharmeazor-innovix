"""La chaine doit pouvoir s'afficher sur la machine ou elle se rejoue.

Mesure du 03/12/2026, console Windows en cp1252 :

    python scripts/rejouer_tout.py --lister
    UnicodeEncodeError: 'charmap' codec can't encode character '\\u2190'
        in position 48

La fleche de la deuxieme etape -- << il manque data/raw/bdm >> -- suffisait a
tout arreter. Le script tombait avant d'avoir dit une seule chose utile, et
les dix etapes de la chaine restaient illisibles sur la machine meme ou on
reconstruit le corpus.

Le defaut n'est pas dans le texte affiche : il est dans le flux de sortie,
laisse a l'encodage de la console. `scripts/poser_une_question.py` portait
deja la meme correction, apres avoir perdu deux appels payes au modele de la
meme facon.

Ce test lance vraiment le script, dans un sous-processus, avec un
environnement qui n'annonce aucun encodage -- comme une console Windows.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
SCRIPT = RACINE / "scripts" / "rejouer_tout.py"


@pytest.fixture
def environnement_sans_encodage():
    """Un environnement qui ne force pas l'UTF-8, comme une console Windows."""
    env = dict(os.environ)
    for variable in ("PYTHONIOENCODING", "PYTHONUTF8"):
        env.pop(variable, None)
    return env


class TestListerLesEtapes:
    def test_lister_ne_tombe_pas(self, environnement_sans_encodage):
        resultat = subprocess.run(
            [sys.executable, str(SCRIPT), "--lister"],
            capture_output=True,
            cwd=RACINE,
            env=environnement_sans_encodage,
            check=False,
        )
        erreurs = resultat.stderr.decode("utf-8", "replace")
        assert "UnicodeEncodeError" not in erreurs, erreurs[-400:]
        assert resultat.returncode == 0, erreurs[-400:]

    def test_lister_affiche_toutes_les_etapes(self, environnement_sans_encodage):
        resultat = subprocess.run(
            [sys.executable, str(SCRIPT), "--lister"],
            capture_output=True,
            cwd=RACINE,
            env=environnement_sans_encodage,
            check=False,
        )
        sortie = resultat.stdout.decode("utf-8", "replace")
        # Les etapes sont numerotees ; la chaine en compte dix.
        numerotees = [
            ligne for ligne in sortie.splitlines() if ligne.strip()[:2].rstrip(".").isdigit()
        ]
        assert len(numerotees) == 10, sortie[:600]
