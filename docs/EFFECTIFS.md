# Tableau des effectifs

Chaque nombre du projet, ce qu'il compte, et pourquoi il differe d'un
autre. Genere par `python scripts/tableau_effectifs.py` : aucun chiffre
n'est ecrit a la main.

## 1. Documents collectes

| Effectif | Ce qu'il compte | Commande |
|---|---|---|
| **192** | fichiers dans `data/raw/notices/` | `ls data/raw/notices` |
| 64 | dont `.json` | |
| 64 | dont `.pdf` | |
| 64 | dont `.txt` | |
| **64** | documents dans `documents_index.json` | |
| **66** | fichiers de sections extraites | |

**L'ecart 192 / 64 s'explique entierement** : chaque document est
stocke dans 3 formats (.json, .pdf, .txt), et
64 x 3 = 192.
Ce ne sont donc pas des documents differents, mais le meme document trois fois.

## 2. Du fichier d'entree au corpus unifie

| Fichier d'entree | Lignes | Identifiants distincts | Retenus dans le corpus |
|---|---|---|---|
| `passages.jsonl` | 9138 | 9138 | 8438 |
| `passages_bdm.jsonl` | 62174 | 58148 | 57311 |
| `corpus_40molecules.jsonl` | 3529 | 3529 | 3529 |
| **total** | 74841 | 70815 | **69278** |

`passages_all.jsonl` porte **69278** passages, et 69278 = 69278 :
la somme tombe juste. Deux reductions l'expliquent :

* les **doublons d'identifiant** a l'interieur d'un meme fichier d'entree
  (colonne 2 moins colonne 3) ;
* les passages **ecartes** a la construction : vides, trop courts, ou
  dupliques d'un fichier a l'autre (colonne 3 moins colonne 4).

## 3. Composition du corpus unifie

| Famille | Passages | Ce que c'est |
|---|---|---|
| `bdm` | 57311 | Base de donnees publique des medicaments (France) |
| `numerique` | 8438 | Notices et RCP collectes (identifiants numeriques) |
| `interaction` | 1510 | Interactions, une ligne de thesaurus par passage |
| `nom-retrait` | 1007 | Retraits, une ligne de nomenclature par passage |
| `nom-produit` | 863 | Produits du catalogue algerien |
| `nom-equiv` | 149 | Groupes d'equivalence |

## 4. Part des sources etrangeres

| Pays | Passages | Part |
|---|---|---|
| FR | 64912 | 93.7 % |
| DZ | 4366 | 6.3 % |

La part francaise est aujourd'hui de **93.7 %**, et non
de 83 % comme l'annoncait le rapport de la semaine 2 : la base francaise
manquait alors a l'index, et l'avoir reintegree a fait grandir le corpus.
C'est la raison pour laquelle la regle << Algerie d'abord >> compte autant ;
sa mesure est dans `eval/results/algerie_d_abord.md`.

## 5. Les nombres anciens, et ce qu'ils comptaient

| Nombre | D'ou il vient | Pourquoi il differe |
|---|---|---|
| 11 791 | index de la semaine 2 | la base francaise n'y etait pas ; le defaut est corrige, le nombre n'est plus reproductible |
| 12 491 | second index de la semaine 2 | meme index, apres un ajout partiel, avant la reconstruction complete |
| 69 102 | corpus unifie, avant le 04/12/2026 | corpus actuel : 69278, apres la correction des substances et l'ajout des retraits |
| 173 | fichiers annonces comme realises | compte des documents traites a une date anterieure ; le dossier en porte 192 aujourd'hui |

Un nombre ancien n'est pas efface ici : il est date et explique. Un rapport
qui reecrirait ses anciens chiffres ne serait plus verifiable.

## 6. Taille des passages

Le tableau des decoupages (300, 600, 1200 caracteres) est dans
`eval/results/tailles_passages.md`. Les effectifs y sont plus grands que
69278 parce qu'un decoupage plus fin produit plus de passages a partir
du MEME texte : ce sont des morceaux, pas des documents de plus.
