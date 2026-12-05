# Rapport complet des travaux réalisés --- Dounia Beddiaf

**Projet :** INNOVIX / Pharmeazor\
**Périmètre :** collecte et préparation des données pharmaceutiques,
automatisation des téléchargements, organisation documentaire,
préparation à la recherche sémantique et Graph Reasoning.

------------------------------------------------------------------------

## 1. Présentation générale

Dans le cadre du projet Pharmeazor, j'ai contribué à plusieurs étapes de
la chaîne de traitement des données pharmaceutiques. Mon travail a
commencé par l'identification et la vérification des sources
documentaires, puis s'est poursuivi par la collecte manuelle et
automatisée des documents, leur organisation, la recherche des documents
manquants et, enfin, le développement et l'intégration du raisonnement
sur graphe.

Ce document regroupe les travaux décrits dans mes comptes rendus et les
éléments techniques vérifiés au cours du projet. Il distingue les
fonctionnalités effectivement développées, les étapes d'étude et les
vérifications réalisées.

## 2. Identification, classification et vérification des sources

### 2.1. Identification des sources pharmaceutiques

J'ai participé à l'identification et à la classification des sources
pharmaceutiques utilisées dans le projet. Les informations préparées
pour chaque source comprennent notamment :

-   l'URL principale ;
-   les sous-URLs utiles ;
-   le niveau d'autorité ;
-   le type de source ;
-   le pays d'origine.

Une configuration a notamment été préparée pour la **BDPM --- Base de
données publique des médicaments** :

-   URL : <https://base-donnees-publique.medicaments.gouv.fr/>
-   Niveau d'autorité : 3 ;
-   Type : `National_Regulatory_Authority` ;
-   Pays : France.

Le rapport de travail initial mentionne l'étude de dix sources
pharmaceutiques.

### 2.2. Vérification des règles d'accès automatisé

J'ai développé un script Python permettant de consulter les fichiers
`robots.txt` des sources afin d'examiner les conditions d'accès
automatisé.

Le script produit :

-   un rapport au format JSON ;
-   des fichiers logs qui conservent les résultats de la vérification.

L'audit documenté a porté sur dix sources : huit URL de départ étaient
autorisées et deux résultats étaient indéterminés.

### 2.3. Découverte des pages et des liens utiles

J'ai également travaillé sur un module de découverte des liens
pertinents afin de faciliter l'identification des pages et des documents
pharmaceutiques à collecter.

## 3. Collecte manuelle des documents depuis l'ANSM

J'ai effectué une collecte manuelle à partir du site officiel de l'ANSM
: <https://ansm.sante.fr/>.

Cette étape comprenait :

1.  la consultation du site et la recherche d'informations
    pharmaceutiques pertinentes ;
2.  la sélection des documents disponibles ;
3.  la récupération manuelle des documents ;
4.  la vérification des informations et des fichiers récupérés ;
5.  l'enregistrement et l'organisation des PDF dans un dossier dédié
    nommé `ansm`.

Cette collecte a constitué une première partie du corpus documentaire à
partir d'une source institutionnelle.

## 4. Extraction automatisée des données depuis la BDPM

Après avoir exploré la structure et le fonctionnement du site BDPM, j'ai
développé un processus Python pour automatiser la recherche des
médicaments et la récupération de leurs documents associés.

### 4.1. Préparation de la liste des médicaments

Le traitement s'appuie sur le fichier Excel :

`Projet2_Liste_40_medicaments.xlsx`

Ce fichier contient une liste de 40 médicaments identifiés par leur DCI.

J'ai développé la préparation automatique de cette liste afin de :

-   lire les médicaments depuis le fichier Excel ;
-   prendre en compte les médicaments contenant plusieurs substances
    actives ;
-   intégrer les différentes composantes dans les termes de recherche ;
-   supprimer les doublons dans la liste finale des termes à rechercher.

### 4.2. Recherche automatisée des médicaments

J'ai développé la fonction `search_medication()` pour automatiser :

-   l'accès au site BDPM ;
-   la saisie du nom du médicament dans le champ de recherche ;
-   l'attente et la vérification du chargement des résultats.

### 4.3. Extraction des liens des fiches

J'ai développé la fonction `extract_medication_links()` pour :

-   récupérer les liens des fiches de médicaments ;
-   parcourir les différentes pages de résultats ;
-   éviter les liens en double ;
-   vérifier les changements de page afin de récupérer les résultats
    disponibles sans répéter les mêmes pages.

### 4.4. Téléchargement et génération des documents PDF

J'ai développé la fonction `telecharger_documents()` en utilisant
Playwright pour accéder aux fiches des médicaments et récupérer les
documents disponibles.

Le processus concerne quatre catégories documentaires :

-   **Fiche info** : fiche d'information du médicament ;
-   **RCP** : résumé des caractéristiques du produit ;
-   **Notice** : document destiné au patient ;
-   **Bon usage** : document relatif au bon usage du médicament.

La fonction permet de :

1.  accéder à la fiche du médicament ;
2.  vérifier la disponibilité des onglets documentaires ;
3.  sélectionner les documents disponibles ;
4.  générer un PDF pour chacun des documents récupérables ;
5.  vérifier le contenu et la validité du PDF avant son enregistrement.

Les documents indisponibles ou vides sont ignorés afin que le traitement
puisse continuer pour les autres documents.

### 4.5. Automatisation et organisation des résultats

J'ai automatisé l'enchaînement des étapes à partir de la liste Excel :
recherche des médicaments, récupération des liens et téléchargement des
documents.

Les fichiers sont organisés dans des dossiers séparés par médicament.
Les noms des fichiers indiquent le type de document et l'identifiant du
médicament.

Le script affiche dans la console les résultats du traitement, notamment
:

-   le nombre de liens récupérés ;
-   le nombre de PDF générés.

Une gestion des erreurs et des délais d'attente a également été ajoutée
pour assurer la continuité de l'exécution.

## 5. Organisation et transmission des données collectées

Après la collecte, j'ai organisé les documents afin de faciliter leur
utilisation par les autres étapes du projet.

Les documents récupérés depuis l'ANSM ont été regroupés dans le dossier
`ansm`.

Les documents téléchargés depuis la BDPM ont été organisés dans le
répertoire :

`data/row-data/pdf/bdm_pdf`

J'ai ensuite procédé à la centralisation et à la vérification des
fichiers collectés depuis les différentes sources, puis à leur
transmission aux autres membres de l'équipe pour le prétraitement.

## 6. Étude du chunking et préparation de la vectorisation

J'ai étudié les étapes nécessaires à la transformation des documents
pharmaceutiques en données exploitables par un système de recherche
sémantique.

Le travail préparatoire portait sur les éléments suivants :

### 6.1. Chunking

Le chunking consiste à découper les documents en unités de texte
adaptées à la recherche sémantique.

Les points étudiés comprenaient :

-   le découpage des documents en passages ;
-   la conservation du contexte et de la cohérence des informations
    pendant le découpage ;
-   l'association des métadonnées aux documents et aux différents chunks
    ;
-   la traçabilité des passages jusqu'à leurs documents sources.

### 6.2. Embeddings et stockage vectoriel

J'ai étudié la génération des embeddings à l'aide d'un modèle
multilingue et la préparation du stockage des documents, des vecteurs et
des métadonnées dans **ChromaDB**.

**Précision sur l'état du travail :** cette partie est décrite comme une
étude et une préparation des traitements nécessaires à la vectorisation.
Elle ne doit pas être présentée comme une fonctionnalité entièrement
développée si aucune implémentation complète n'est disponible pour la
démontrer.

## 7. Recherche et téléchargement des documents manquants

Dans une étape ultérieure, j'ai développé un script Python
complémentaire pour rechercher et récupérer les documents
pharmaceutiques manquants depuis la BDPM.

### 7.1. Médicaments ciblés

Le traitement ciblait neuf médicaments :

1.  Cotrimoxazole ;
2.  Valsartan ;
3.  Bisoprolol ;
4.  Aténolol ;
5.  Nébivolol ;
6.  Hydrochlorothiazide ;
7.  Indapamide ;
8.  Spironolactone ;
9.  Méthyldopa.

### 7.2. Limitation du nombre de références

Le script prévoit un maximum de cinq références par médicament, soit
jusqu'à 45 références.

Pour chaque référence, la recherche porte sur deux types de documents :

-   le RCP ;
-   la Notice.

Le nombre maximal théorique est donc de 90 documents, selon leur
disponibilité sur le site. Il s'agit d'un maximum théorique et non d'une
quantité garantie de fichiers téléchargés.

### 7.3. Technologies et déroulement

L'automatisation utilise :

-   **Selenium** pour la recherche et la navigation dans les résultats ;
-   **Playwright** pour ouvrir les fiches et générer les PDF.

Le script vérifie la disponibilité des onglets et leur contenu avant
l'enregistrement.

Les fichiers sont organisés dans :

`data/row-data/pdf/missing`

avec un dossier par médicament.

## 8. Développement du Graph Reasoning

J'ai développé les cinq règles de raisonnement R1 à R5 dans le fichier :

`src/pharmeazor/graphe/raisonnement.py`

Ces règles exploitent les relations et les informations présentes dans
le graphe de connaissances.

### 8.1. R1 --- Détection des contre-indications

R1 recherche les informations relatives aux contre-indications d'un
médicament.

La règle s'appuie sur les éléments disponibles dans le graphe et sur les
preuves associées. Les tests existants vérifient notamment qu'une
contre-indication peut être retournée lorsqu'une preuve est disponible
et que la règle ne produit pas d'affirmation lorsqu'aucune citation
n'est disponible.

### 8.2. R2 --- Détection des médicaments retirés

R2 traite les informations relatives au retrait d'un médicament.

La règle vérifie la présence d'une provenance de retrait, notamment la
source et le pays, et peut retourner les informations disponibles sur la
date et la raison du retrait.

Les tests existants vérifient notamment :

-   le retour d'un avertissement lorsque la provenance du retrait est
    disponible ;
-   l'absence de résultat lorsque la provenance nécessaire manque ;
-   le fait de ne pas déduire un retrait à partir du seul code de
    statut.

Une distinction doit être conservée entre le comportement de la règle
sur un graphe de test et la disponibilité effective de données de
retrait reliées aux médicaments dans le corpus réel.

### 8.3. R3 --- Recherche de médicaments équivalents

R3 recherche des médicaments équivalents à partir des informations
présentes dans le graphe.

Le code vérifie notamment :

-   l'existence du médicament dans le graphe ;
-   la présence d'informations de DCI ;
-   la compatibilité du dosage ;
-   la compatibilité de la forme pharmaceutique ;
-   l'appartenance à un groupe d'équivalence via une relation
    `MEMBRE_DE` ;
-   la présence d'informations de provenance, notamment la source,
    l'autorité et le pays ;
-   le pays de fabrication du médicament candidat.

Le code vérifie que le pays de fabrication indiqué est l'Algérie.

La provenance du groupe d'équivalence est contrôlée à partir des
relations `MEMBRE_DE`. Cette approche a été utilisée pour éviter de
dépendre exclusivement des citations de la rubrique `equivalents`, qui
ne sont pas nécessairement présentes dans les relations documentaires
cliniques.

**Point technique à connaître :** dans le code examiné, la comparaison
de DCI utilise l'intersection des ensembles
(`dci.intersection(dci_autre)`). La règle exige donc au moins une DCI
commune, ainsi qu'un dosage et une forme identiques. Elle ne vérifie pas
nécessairement l'égalité complète des ensembles de DCI. Ce comportement
doit être comparé à la définition fonctionnelle attendue des
équivalents.

Le code indique également que l'activité du produit n'est pas renseignée
par la nomenclature utilisée et évite donc de déduire arbitrairement
qu'un produit est actif ou retiré.

### 8.4. R4 --- Exploitation des documents décrivant les interactions

R4 récupère les preuves documentaires associées à la rubrique
`interactions`.

La règle s'appuie sur les relations documentaires de type `DECRIT_PAR`
et retourne notamment :

-   la règle concernée ;
-   l'identifiant du médicament ;
-   la source ;
-   l'autorité ;
-   le pays ;
-   les identifiants des passages utilisés comme preuves.

Les résultats sont triés en donnant la priorité aux sources algériennes,
puis au niveau d'autorité.

### 8.5. R5 --- Récupération des interactions, notamment celles héritées des classes ATC

R5 récupère les interactions associées au médicament, notamment celles
qui peuvent être héritées de sa classe ATC.

Le résultat est accompagné des preuves documentaires disponibles.

### 8.6. Fonction `chemin()` --- Raisonnement multi-étapes

J'ai également développé la fonction `chemin()` avec **NetworkX**.

Elle permet de rechercher des chemins entre les médicaments, les
substances actives et les classes ATC, puis de retourner les étapes et
les relations du parcours.

Cette fonction permet de représenter un raisonnement composé de
plusieurs relations successives dans le graphe.

## 9. Intégration du Graph Reasoning dans le pipeline

J'ai intégré le module Graph Reasoning dans :

`src/pharmeazor/answer/pipeline.py`

L'intégration permet de charger le graphe de connaissances et d'exécuter
les règles de raisonnement avant l'étape de récupération des passages
documentaires.

Le code examiné contient notamment une fonction de chargement du graphe
mise en cache avec `lru_cache(maxsize=1)`, ainsi qu'une fonction qui
appelle les règles R1 à R5 et ajoute des chemins de raisonnement pour
certaines relations `CONTIENT`.

Une gestion de repli est prévue afin que le pipeline puisse continuer
avec un contexte de graphe vide lorsque certaines erreurs de chargement
ou de traitement couvertes par le code surviennent.

## 10. Préparation et évaluation des questions multi-step

J'ai ajouté cinq questions multi-step dans :

`eval/questions_subset.yaml`

Ces questions comprennent leurs réponses et les traces attendues. Elles
servent à évaluer la capacité du système à enchaîner plusieurs étapes de
raisonnement à partir des relations présentes dans le graphe.

Le rapport de travail indique que les cinq traces attendues ont été
vérifiées et validées :

**5/5 traces validées.**

## 11. Vérifications techniques et résultats documentés

### 11.1. Résultats du graphe

Les résultats documentés dans le rapport initial sont :

  Élément                        Résultat
  ---------------------------- ----------
  Nœuds                             1 563
  Arêtes                            4 412
  Interactions                      1 510
  Traces multi-step validées          5/5

### 11.2. Vérifications réalisées et mentionnées dans le rapport initial

Le rapport initial mentionne :

-   18 tests de raisonnement et d'interactions réussis ;
-   5 traces multi-step validées sur 5 ;
-   compilation Python réussie ;
-   vérification Ruff : `All checks passed` ;
-   validation du fichier YAML réussie ;
-   chargement du graphe réussi.

Ces résultats correspondent aux vérifications consignées dans le rapport
de travail initial. Ils ne constituent pas automatiquement le résultat
d'une nouvelle exécution complète sur toute version ultérieure de la
branche.

### 11.3. Vérification de la suite de tests sur la branche `aya/pipeline-review`

Lors d'une vérification ultérieure de la branche `aya/pipeline-review`,
la suite pytest a annoncé :

-   **666 éléments collectés** ;
-   **1 test ignoré (`skipped`)**.

Une exécution a été interrompue avant la fin parce qu'elle prenait
beaucoup de temps. Une autre exécution avec `-vv -x` a affiché les tests
individuellement : les tests visibles dans la sortie, jusqu'à environ 19
%, étaient marqués `PASSED`.

**État à ne pas confondre :** la sortie disponible ne contient pas le
résumé final de pytest. Il n'est donc pas possible d'affirmer que les
666 tests ont tous réussi. Le résultat global reste à confirmer par une
exécution qui arrive jusqu'à son résumé final.

### 11.4. Tests directs des règles Graph Reasoning dans les fichiers examinés

Dans le fichier `tests/test_raisonnement.py` examiné, huit fonctions de
test étaient présentes :

1.  détection d'une contre-indication avec preuve (R1) ;
2.  refus d'une affirmation sans preuve (R1) ;
3.  héritage d'une interaction de classe ATC (R5) ;
4.  retour des étapes d'un chemin ;
5.  absence de chemin lorsqu'aucun chemin n'existe ;
6.  avertissement lorsqu'un médicament est retiré (R2) ;
7.  absence de résultat sans provenance du retrait (R2) ;
8.  absence de déduction du retrait à partir du seul code de statut
    (R2).

La recherche effectuée dans les fichiers de tests Python n'a pas
identifié de tests directs nommés pour `regle_r3` ou `regle_r4`. Cela
n'exclut pas l'existence de contrôles indirects ou d'autres tests non
inclus dans cette recherche ; il reste néanmoins pertinent d'ajouter des
tests ciblés pour ces deux règles.

## 12. Retour et points techniques issus de la revue du projet

Les éléments suivants ont été discutés pendant la revue de la branche et
doivent être présentés avec précision.

### 12.1. Équivalents --- R3

Un retour de revue a mentionné un résultat de **640 équivalents sur 863
produits (74,2 %)**, avec **3 664 résultats récupérés**.

La difficulté identifiée concernait la disponibilité des preuves dans la
rubrique `equivalents`. Le contrôle de la provenance via les relations
`MEMBRE_DE` a été utilisé pour traiter cette limite.

Le résultat de 640/863 est un résultat rapporté pendant la revue ; il ne
doit pas être présenté comme une garantie que tous les équivalents sont
cliniquement interchangeables. Le code précise notamment que l'activité
du produit n'est pas vérifiable à partir de la nomenclature considérée.

### 12.2. Retraits --- R2

Lors de l'analyse des données réelles, la recherche de médicaments
retirés a retourné **0 résultat sur 863 produits** en raison de
l'absence d'identifiants d'enregistrement communs entre deux fichiers
sources.

La décision rapportée était de ne pas faire de rapprochement sur le seul
nom commercial, afin d'éviter les faux positifs. R2 a été testée sur un
produit synthétique retiré, mais la présence de données de retrait
réelles reliées aux produits reste une limite à signaler.

### 12.3. Interactions --- R4 et données Pharm'Net

Une vérification antérieure a identifié **1 510 interactions** issues de
données ANSM via `dzair-pharma`, et aucune interaction attribuée à
Pharm'Net dans ce contrôle.

Il est donc important de ne pas attribuer ces 1 510 interactions à
Pharm'Net.

### 12.4. Évaluation de la recherche documentaire

Un retour d'évaluation a également souligné qu'un score de 15/15 ne
mesure pas à lui seul la qualité de la recherche si les questions
indiquent explicitement leur rubrique. Pour évaluer réellement la
recherche, il faut distinguer la détection de la rubrique dans la
question de la capacité à retrouver les passages pertinents.

## 13. Fichiers, scripts et répertoires liés aux travaux

  -----------------------------------------------------------------------------
  Fichier ou répertoire                     Rôle
  ----------------------------------------- -----------------------------------
  `Projet2_Liste_40_medicaments.xlsx`       Liste initiale des 40 médicaments

  `search_medication()`                     Recherche automatisée d'un
                                            médicament sur la BDPM

  `extract_medication_links()`              Extraction et déduplication des
                                            liens des fiches

  `telecharger_documents()`                 Récupération et génération des
                                            documents PDF

  `ansm`                                    Documents collectés manuellement
                                            depuis l'ANSM

  `data/row-data/pdf/bdm_pdf`               Documents téléchargés depuis la
                                            BDPM pour la première collecte

  `data/row-data/pdf/missing`               Documents manquants recherchés dans
                                            l'étape ultérieure

  `src/pharmeazor/graphe/raisonnement.py`   Règles R1 à R5 et fonction
                                            `chemin()`

  `src/pharmeazor/answer/pipeline.py`       Intégration du Graph Reasoning dans
                                            le pipeline

  `eval/questions_subset.yaml`              Questions multi-step, réponses et
                                            traces attendues

  `tests/test_raisonnement.py`              Tests des règles et du raisonnement
                                            sur graphe
  -----------------------------------------------------------------------------

## 14. Technologies et outils utilisés

-   **Python** : développement des scripts et traitement des données ;
-   **Playwright** : automatisation du navigateur et génération des PDF
    ;
-   **Selenium** : recherche et navigation pour la récupération des
    documents manquants ;
-   **NetworkX** : représentation et parcours du graphe ;
-   **Ruff** : vérification de la qualité du code ;
-   **YAML** : configuration des questions d'évaluation ;
-   **ChromaDB** : technologie étudiée pour le stockage vectoriel des
    embeddings.

## 15. Synthèse générale du travail personnel

Mon travail sur Pharmeazor a couvert plusieurs étapes complémentaires :

1.  l'identification, la classification et la vérification des sources
    pharmaceutiques ;
2.  la collecte manuelle des documents depuis l'ANSM ;
3.  le développement d'une chaîne automatisée de recherche et de
    téléchargement depuis la BDPM ;
4.  l'organisation, la vérification et la transmission des documents
    collectés ;
5.  l'étude du chunking, des embeddings et de la préparation au stockage
    vectoriel ;
6.  le développement d'un script complémentaire pour rechercher les
    documents manquants de neuf médicaments, avec une limite de cinq
    références par médicament ;
7.  l'implémentation des règles de raisonnement R1 à R5 et de la
    fonction `chemin()` avec NetworkX ;
8.  l'intégration du Graph Reasoning dans le pipeline ;
9.  la préparation de cinq questions multi-step et la vérification des
    traces de raisonnement ;
10. la participation à la vérification technique et à l'analyse des
    limites des données.

## 16. Conclusion

Le travail réalisé couvre à la fois la préparation des données
pharmaceutiques et leur exploitation dans un système de raisonnement.

La première partie a porté sur les sources, la collecte documentaire,
l'automatisation des téléchargements, l'organisation des PDF et la
préparation des données pour les étapes de recherche sémantique.

La seconde partie a porté sur le Graph Reasoning : développement des
règles R1 à R5, recherche de chemins avec NetworkX, intégration dans le
pipeline et préparation de scénarios multi-step.

Les résultats documentés comprennent notamment un graphe de 1 563 nœuds
et 4 412 arêtes, 1 510 interactions et cinq traces multi-step validées.
Les vérifications plus récentes de la branche doivent toutefois être
distinguées des résultats du rapport initial : la suite complète de 666
tests n'avait pas encore fourni de résumé final dans la sortie
disponible.

Ce rapport présente ainsi les travaux décrits, les éléments techniques
examinés et les limites qui doivent rester explicites lors de leur
présentation.
