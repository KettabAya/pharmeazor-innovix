# Rapport individuel des travaux réalisés

## Projet INNOVIX -- Collecte, organisation et structuration des données pharmaceutiques

**Étudiante :** Alae Nour El Houda Adjimi\
**Dépôt GitHub :**
[pharmeazor-innovix](https://github.com/KettabAya/pharmeazor-innovix)\
**Branche :**
[alaa/fiche-b](https://github.com/KettabAya/pharmeazor-innovix/tree/alaa/fiche-b)\
**Commit :**
[8b425d5](https://github.com/KettabAya/pharmeazor-innovix/commit/8b425d5)

------------------------------------------------------------------------

## 1. Identification et vérification des sources pharmaceutiques

J'ai participé à l'identification et à la classification de **10 sources
pharmaceutiques** selon leur niveau d'autorité, leur fiabilité et leur
pays. J'ai notamment recherché et consulté les plateformes suivantes :

-   **PharmNet :** https://pharmnet-dz.com/
-   **Dzair Pharma :** https://www.dzair-pharma.net/
-   **ANPP :** https://anpp.dz/
-   **Ministère de l'Industrie Pharmaceutique :**
    https://www.miph.gov.dz/

Les travaux réalisés comprennent : - Le développement d'un script Python
de classification des sources pharmaceutiques. - Le développement d'un
script de vérification des fichiers `robots.txt` afin d'examiner les
conditions d'accès aux sources. - La réalisation d'un audit de **10
sources**, avec **8 URL de départ autorisées** et **2 résultats
indéterminés**. - Le développement d'un module de découverte des
sous-URL pertinentes pour identifier les pages et documents
pharmaceutiques utiles.

**Fichiers associés :** `source_authority.py`, `check_robots.py`,
`robots_audit.json` et `discover_suburls.py`.

## 2. Extraction automatisée des données pharmaceutiques

J'ai préparé une liste de **40 DCI** à partir du fichier Excel fourni
pour le projet. Le traitement prend en compte les médicaments contenant
plusieurs substances actives et supprime les doublons afin de préparer
les termes de recherche.

J'ai développé des scripts Python de **Web Scraping** pour automatiser
la recherche et l'extraction des informations pharmaceutiques depuis
**PharmNet** et **Dzair Pharma**.

Les opérations réalisées comprennent : - La recherche des médicaments à
partir des DCI préparées. - La récupération des caractéristiques
pharmaceutiques et des documents associés disponibles. - L'extraction et
l'organisation des résultats sous différents formats : **JSON, CSV,
images et PDF**. - Le développement d'un script complémentaire pour
télécharger automatiquement les **RCP au format PDF** à partir des liens
enregistrés dans les fichiers JSON. - La gestion des erreurs, des
documents indisponibles et l'organisation des résultats par médicament.

**Fichiers associés :** `PharmNet.py`, `Dzair_Farma.py`,
`download_rcp_from_json.py`, le fichier Excel initial et les dossiers de
données collectées.

### Fonctionnement de `download_rcp_from_json.py`

Ce script automatise le téléchargement des RCP PDF à partir des liens
déjà extraits et enregistrés dans les fichiers JSON. Il permet de :

1.  Parcourir les fichiers JSON présents dans `data/row_data/json`.
2.  Extraire les liens contenus dans le champ `RCP PDF`.
3.  Télécharger les documents accessibles à l'aide de la bibliothèque
    `requests`.
4.  Vérifier la validité des fichiers PDF téléchargés.
5.  Éviter l'écrasement des documents déjà enregistrés.
6.  Enregistrer les PDF dans `data/row_data/Pdf`.
7.  Produire un bilan des documents téléchargés, indisponibles et des
    erreurs rencontrées.

## 3. Organisation et transmission des données collectées

Après les opérations de collecte, j'ai participé à la centralisation, à
la vérification et à l'organisation des données récupérées depuis les
différentes sources.

Les travaux comprennent : - L'organisation des fichiers dans des
dossiers structurés afin de faciliter leur exploitation. - La
vérification des documents et des résultats collectés. - La transmission
des données aux autres membres de l'équipe pour les étapes de
prétraitement. - L'identification de difficultés de partage liées à
certains fichiers ignorés par Git en raison de leur présence dans
`.gitignore`.

**Éléments de preuve :** arborescence du projet, fichiers collectés et
historique des commits GitHub.

## 4. Préparation de la base de données vectorielle

J'ai travaillé sur la préparation du traitement des données structurées
afin de permettre leur exploitation par le futur système RAG.

Les travaux réalisés comprennent : - La préparation du traitement des
fichiers aux formats **CSV, JSON et JSONL**. - L'étude et la gestion des
métadonnées afin d'assurer la traçabilité des documents et des
données. - L'étude de la génération d'**embeddings multilingues**. - Le
développement d'un pipeline de vectorisation et de stockage des vecteurs
et des métadonnées dans **ChromaDB**. - La préparation d'un mécanisme de
recherche sémantique destiné au système RAG.

**Fichiers associés :** `src/pharmeazor/vectorize_data.py` et
`README.md`.

**Difficulté rencontrée :** la réception tardive et incomplète des
données prétraitées n'a pas permis de finaliser l'indexation de
l'ensemble du corpus. Le pipeline a été préparé, mais son exploitation
complète dépend de l'intégration des données prétraitées disponibles.

## 5. Construction du Knowledge Graph -- Fiche B (semaine 4)

À partir des données pharmaceutiques prétraitées et structurées, j'ai
réalisé la construction d'un **Knowledge Graph** à partir de quatre
fichiers CSV :

-   `drugs_40molecules.csv`
-   `enrichissement_dzair_40molecules.csv`
-   `equivalents_40molecules.csv`
-   `name_index_40molecules.csv`

J'ai utilisé **Python, Pandas et NetworkX** pour définir la structure du
graphe, construire les nœuds et générer les relations entre les entités
pharmaceutiques.

### 5.1. Définition du schéma et création du graphe

J'ai défini cinq types de nœuds : - `Medicament` - `Substance` -
`Laboratoire` - `ClasseATC` - `GroupeEquivalence`

J'ai créé automatiquement les nœuds et les quatre types de relations
suivants : - `CONTIENT` - `FABRIQUE_PAR` - `APPARTIENT_A` - `MEMBRE_DE`

L'utilisation de `MultiDiGraph` permet de représenter les relations
orientées ainsi que leurs propriétés.

Les traitements comprennent également : - La gestion des répétitions à
l'aide d'identifiants uniques pour chaque type de nœud. -
L'enrichissement des médicaments avec les informations complémentaires
disponibles. - La conservation des informations de source associées aux
données. - La création d'un index de recherche contenant **1 962
enregistrements d'alias**, permettant de retrouver les médicaments par
leur nom commercial, leur DCI ou leurs identifiants disponibles. - Le
développement des fonctions `compter(g)` et
`noeud_pour_alias(g, nom)`. - La sauvegarde et le rechargement du
Knowledge Graph au format JSON.

### 5.2. Difficultés rencontrées et solutions appliquées

-   **Répétition des entités :** utilisation d'identifiants uniques afin
    d'éviter la duplication des substances et des laboratoires.
-   **Numéro d'enregistrement non unique :** utilisation d'une jointure
    basée sur `registration_no` et `brand_name` afin de garantir une
    association correcte des données.
-   **Laboratoires associés à plusieurs pays :** conservation de
    l'ensemble des pays dans une liste afin d'éviter la perte
    d'informations.
-   **Alias ambigus :** récupération de tous les médicaments
    correspondant à un même nom plutôt que la sélection arbitraire d'un
    seul produit.
-   **Codes ATC manquants :** conservation des données disponibles sans
    création de relations non justifiées.

### 5.3. Tests et résultats obtenus

J'ai effectué des tests de validation afin de vérifier la cohérence du
graphe et sa conformité aux objectifs de la Fiche B.

**Répartition des nœuds :**

  Type de nœud               Nombre
  --------------------- -----------
  Medicament                    863
  Substance                     107
  Laboratoire                   120
  ClasseATC                      35
  GroupeEquivalence             149
  **Total des nœuds**     **1 274**

**Répartition des relations :**

  Type de relation               Nombre
  ------------------------- -----------
  `CONTIENT`                        863
  `FABRIQUE_PAR`                    863
  `APPARTIENT_A`                     99
  `MEMBRE_DE`                       764
  **Total des relations**     **2 589**

J'ai également vérifié : - La recherche de **DOLIPRANE**, qui retourne
sept produits associés à la DCI **PARACETAMOL**. - La répartition des
médicaments par pays. - La taille des groupes d'équivalence. - La
sauvegarde et le rechargement du graphe au format JSON.

Les tests de validation intégrés au script ont réussi.

### 5.4. Fichiers produits et partage sur GitHub

Le travail de la Fiche B a été publié dans une branche dédiée du dépôt
de l'équipe :
[alaa/fiche-b](https://github.com/KettabAya/pharmeazor-innovix/tree/alaa/fiche-b).

Le commit correspondant est [8b425d5 -- my part of work is
done](https://github.com/KettabAya/pharmeazor-innovix/commit/8b425d5).

Les principaux fichiers publiés sont : -
`scripts/INNOVIX-Graphes/build_graph.py` -
`scripts/INNOVIX-Graphes/compter.json` -
`scripts/INNOVIX-Graphes/data/drugs_40molecules.csv` -
`scripts/INNOVIX-Graphes/data/enrichissement_dzair_40molecules.csv` -
`scripts/INNOVIX-Graphes/data/equivalents_40molecules.csv` -
`scripts/INNOVIX-Graphes/data/name_index_40molecules.csv` -
`scripts/INNOVIX-Graphes/knowledge_graph.json`

La branche permet de consulter le code de construction du graphe, les
fichiers CSV utilisés, le Knowledge Graph généré et les résultats du
comptage.

## 6. Travail restant et prochaines étapes

La construction et la validation du Knowledge Graph correspondant à la
**Fiche B** sont terminées.

Les prochaines étapes concernent l'intégration de ce graphe avec les
autres composants du projet : - Intégrer le Knowledge Graph avec les
autres parties du système. - Finaliser les fonctions de **Graph
Retrieval**. - Exploiter les relations et les informations structurées
du graphe dans le système RAG. - Poursuivre les tests afin de vérifier
l'apport du graphe dans les réponses générées.

La finalisation de l'indexation vectorielle complète reste également
liée à la disponibilité et à l'intégration des données prétraitées.

## 7. Conclusion

Au cours de ma contribution au projet INNOVIX, j'ai travaillé sur
plusieurs étapes complémentaires : l'identification et la vérification
des sources pharmaceutiques, l'automatisation de la collecte des données
depuis PharmNet et Dzair Pharma, l'organisation des fichiers collectés,
ainsi que la préparation de leur exploitation dans une base vectorielle
avec ChromaDB.

Durant la semaine 4, j'ai également réalisé la **Fiche B**, consacrée à
la construction du Knowledge Graph à partir des données prétraitées.
Cette partie a abouti à un graphe contenant **1 274 nœuds et 2 589
relations**, accompagné d'un index de recherche de 1 962 alias, de
fichiers de résultats et de tests de validation.

Les scripts, les données utilisées et les résultats de cette
contribution sont disponibles dans le dépôt GitHub de l'équipe,
notamment dans la branche
[alaa/fiche-b](https://github.com/KettabAya/pharmeazor-innovix/tree/alaa/fiche-b).

