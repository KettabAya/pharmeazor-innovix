"""L'identifiant d'un produit doit survivre à un changement de nomenclature.

Il était tiré du rang de la ligne dans le classeur du ministère. Mesuré entre
les versions de juin et d'août : 661 produits sur 860 changeaient de rang, donc
d'identifiant. Les 8 895 passages qui les citent auraient alors parlé d'un autre
médicament, sans que rien ne le signale.
"""

import csv
import importlib.util
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]


def _module():
    chemin = RACINE / "scripts" / "build_week1.py"
    spec = importlib.util.spec_from_file_location("bw", chemin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Ligne:
    """Le minimum qu'`identifiant_de` lit d'une ligne de nomenclature."""

    def __init__(self, registration_no, brand_name):
        self.registration_no = registration_no
        self.brand_name = brand_name


class TestLaCleDuProduit:
    def test_la_casse_et_les_espaces_ne_comptent_pas(self):
        m = _module()
        assert m.cle_du_produit(" 003/03 a 001/97/20 ", "acepral") == m.cle_du_produit(
            "003/03 A 001/97/20", "ACEPRAL"
        )

    def test_la_marque_separe_deux_presentations_d_un_meme_enregistrement(self):
        # CLAMOXYPEN ENFANTS et NOURISSONS partagent 003/13 G 181/13/24 :
        # le seul numéro partagé du catalogue.
        m = _module()
        numero = "003/13 G 181/13/24"
        assert m.cle_du_produit(numero, "CLAMOXYPEN ENFANTS") != m.cle_du_produit(
            numero, "CLAMOXYPEN NOURISSONS"
        )


class TestIdentifiantDe:
    def test_un_produit_connu_garde_son_identifiant(self):
        m = _module()
        attribues = {m.cle_du_produit("003/03 A 001/97/20", "ACEPRAL"): "DZ-0001"}
        ligne = Ligne("003/03 A 001/97/20", "ACEPRAL")
        assert m.identifiant_de(ligne, attribues, []) == "DZ-0001"

    def test_le_rang_dans_le_fichier_n_entre_pas_en_compte(self):
        # Le même produit, lu en première ou en dernière position, garde le
        # même numéro : c'est tout l'objet du registre.
        m = _module()
        attribues = {m.cle_du_produit("X/1", "ALPHA"): "DZ-0042"}
        for _ in range(5):
            assert m.identifiant_de(Ligne("X/1", "ALPHA"), attribues, []) == "DZ-0042"

    def test_un_produit_inconnu_prend_le_premier_numero_libre(self):
        m = _module()
        attribues = {m.cle_du_produit("X/1", "ALPHA"): "DZ-0007"}
        nouveaux = []
        assert m.identifiant_de(Ligne("Y/2", "BETA"), attribues, nouveaux) == "DZ-0008"
        assert len(nouveaux) == 1

    def test_un_numero_libere_n_est_jamais_repris(self):
        # Reprendre le numéro d'un produit retiré ferait désigner deux
        # médicaments selon la date, et les passages déjà indexés parleraient
        # du mauvais.
        m = _module()
        attribues = {
            m.cle_du_produit("X/1", "ALPHA"): "DZ-0001",
            m.cle_du_produit("Z/3", "GAMMA"): "DZ-0009",
        }
        assert m.identifiant_de(Ligne("Y/2", "BETA"), attribues, []) == "DZ-0010"


class TestLeRegistreSurLeDisque:
    def test_il_couvre_tout_le_catalogue(self):
        catalogue = list(
            csv.DictReader(
                (RACINE / "data" / "reference" / "drugs_40molecules.csv").open(
                    encoding="utf-8", newline=""
                )
            )
        )
        registre = _module().charger_identifiants()
        assert len(registre) >= len(catalogue)

    def test_chaque_produit_du_catalogue_y_retrouve_son_identifiant(self):
        m = _module()
        registre = m.charger_identifiants()
        catalogue = list(
            csv.DictReader(
                (RACINE / "data" / "reference" / "drugs_40molecules.csv").open(
                    encoding="utf-8", newline=""
                )
            )
        )
        for produit in catalogue:
            cle = m.cle_du_produit(produit["registration_no"], produit["brand_name"])
            assert registre.get(cle) == produit["drug_id"]

    def test_aucun_identifiant_n_est_attribue_deux_fois(self):
        registre = _module().charger_identifiants()
        assert len(set(registre.values())) == len(registre)


@pytest.mark.parametrize("version", ["2026-04", "2026-06", "2026-08"])
def test_les_identifiants_survivent_a_chaque_version_de_nomenclature(version):
    """Aucun produit déjà connu ne doit recevoir un nouveau numéro."""
    m = _module()
    classeur = RACINE / "data" / "raw" / "nomenclature" / f"nomenclature_{version}.xlsx"
    if not classeur.exists():
        pytest.skip(f"{classeur.name} absent de cette machine")
    from pharmeazor.config import MOLECULES_PROJET as cibles

    registre = m.charger_identifiants()
    inconnus = [
        row.brand_name
        for row in m.read_workbook(classeur, sheets={"nomenclature"})
        if m.targeted(row.inn, cibles)
        and m.entierement_au_perimetre(row.inn, cibles)
        and m.cle_du_produit(row.registration_no, row.brand_name) not in registre
    ]
    assert inconnus == []
