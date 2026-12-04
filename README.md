<div align="center">

<img src="docs/assets/banner.webp" alt="Pharmeazor" width="820">

**Base de connaissances médicamenteuse et assistant à preuves pour le pharmacien d'officine.**

[![CI](https://github.com/KettabAya/pharmeazor-innovix/actions/workflows/ci.yml/badge.svg)](https://github.com/KettabAya/pharmeazor-innovix/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-2DE2F0)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-209%20passing-34D399)](tests/)
[![License](https://img.shields.io/badge/license-MIT-8B7BF7)](LICENSE)

**Groupe INNOVIX**

*Projet 2 — Module RCR, M1 IA · Université Constantine 2 Abdelhamid Mehri · Faculté NTIC · Département IFA*

</div>

---

## Le problème

En pharmacie, la bonne information existe presque toujours — mais elle est dispersée. La nomenclature officielle ne contient ni posologie ni indications. Les notices sont des PDF de formats variés, parfois scannés. Les interactions sont publiées à l'étranger. Un pharmacien pressé par un client ouvre cinq onglets pour répondre à une seule question.

Les assistants d'IA génériques n'aident pas : ils répondent avec assurance, mais peuvent inventer une dose, oublier une interaction grave ou confondre deux médicaments aux noms proches. En santé, une réponse sans source, ou avec un chiffre inventé, a des conséquences réelles.

## La règle d'or

> **Une information médicale n'a de valeur que si elle cite sa source, et tout chiffre affiché doit se retrouver tel quel dans cette source.**

Trois conséquences, appliquées partout dans le code :

| Règle | Où elle est appliquée |
|---|---|
| Rien n'est affiché sans source | [`schemas.py`](src/pharmeazor/schemas.py) — `Provenance` est un champ obligatoire, et `Citation` refuse à la construction toute citation dont le texte n'apparaît pas dans le passage |
| Tout chiffre est vérifié mot pour mot | [`number_guard.py`](src/pharmeazor/answer/number_guard.py) — contrôle déterministe, aucun appel modèle |
| L'ambiguïté est signalée, jamais tranchée | [`names.py`](src/pharmeazor/normalize/names.py) — deux candidats trop proches renvoient une `Ambiguity` |

---

## La chaîne

```mermaid
flowchart LR
    A["1 · Collecte<br/><small>≥ 3 sources / médicament<br/>provenance conservée</small>"]
    B["2 · Extraction<br/><small>indications, CI,<br/>posologie, interactions</small>"]
    C["3 · Normalisation<br/><small>nom commercial, DCI,<br/>ATC, fautes de frappe</small>"]
    D["4 · Recherche<br/><small>BM25 vs vecteurs,<br/>comparés chiffres à l'appui</small>"]
    E["5 · Réponse citée<br/><small>format imposé,<br/>passage exact</small>"]
    F["6 · Vérification<br/><small>chaque nombre<br/>retrouvé ou bloqué</small>"]
    G["Réconciliation<br/><small>désaccord détecté,<br/>rang supérieur retenu</small>"]

    A --> B --> C --> D --> E --> F
    B --> G --> E

    style F fill:#0A1530,stroke:#34D399,color:#EAF4FF
    style G fill:#0A1530,stroke:#FF8A3D,color:#EAF4FF
```

Le chatbot n'est que la dernière brique. L'essentiel du travail est **en amont** (collecter, extraire, normaliser) et **en aval** (vérifier, mesurer).

---

## Démarrage

```bash
git clone https://github.com/KettabAya/pharmeazor-innovix.git
cd pharmeazor
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.lock.txt
pip install -e . --no-deps
```



> **Toute l'équipe installe depuis `requirements.lock.txt`**, qui fige les
> versions exactes. `requirements.txt` dit *quelles* bibliothèques ; le fichier
> `.lock` dit *quelle version*. Sans lui, deux personnes qui installent à une
> semaine d'intervalle n'exécutent pas le même code, et un bug chez l'un
> n'existe pas chez l'autre. Après tout ajout de dépendance, régénérez-le et
> commitez-le.

Configurer sa clé — **chaque membre crée la sienne**, gratuitement, sur
[console.groq.com/keys](https://console.groq.com/keys) :

```bash
cp .env.example .env    # puis remplir GROQ_API_KEY
```

`.env` est ignoré par git. Une clé ne part **jamais** dans le dépôt ni dans le rapport.

> **Le palier gratuit limite le DÉBIT, pas seulement le total.** Mesure du
> 04/12/2026 : Groq plafonne `openai/gpt-oss-120b` à **8 000 tokens par
> minute**, et une question sur les contre-indications du DOLIPRANE en envoie
> **~4 220** (dont ~3 000 pour le contexte du graphe). **Deux questions dans la
> même minute dépassent donc la limite**, et Groq répond `429 ... Please try
> again in 11.115s`. Ce n'est pas une panne : `ask_llm` attend maintenant le
> délai annoncé et réessaie, jusqu'à 5 fois. Une boucle d'évaluation reste
> lente — comptez environ une question par minute — mais elle ne s'arrête
> plus.

Lancer les tests, puis l'interface :

```bash
pytest
```

> **Les 690 tests passent avec ou sans `sentence-transformers`**, et c'est
> volontaire. Mesure du 04/12/2026 : un test du classement affirmait qu'une
> question sans mot-clé ne désignait aucune rubrique. Il passait sur une machine
> sans `sentence-transformers` -- où la voie sémantique se replie en silence --
> et échouait sur une machine équipée, où elle répond `produit`. Le même dépôt
> rendait donc deux résultats selon la machine. Les tests qui touchent la voie
> sémantique fournissent désormais leurs vecteurs eux-mêmes
> (`tests/test_classement.py`). Si vous ajoutez un test qui appelle
> `rubrique_demandee`, faites de même, ou votre test ne mesurera que votre
> machine.

```bash
uvicorn pharmeazor.api.main:app --reload --port 8000
```

L'interface est servie sur <http://localhost:8000>. `make help` liste toutes les commandes.

---

## Tout rejouer, en une commande

```bash
python scripts/rejouer_tout.py
```

Les étapes s'enchaînent dans l'ordre où elles se nourrissent — tables, passages,
index, mesures — et **la première qui échoue arrête tout**. Une étape qui
continue sans son entrée produit un résultat silencieusement faux : c'est
arrivé, l'index s'est construit sans la base française parce qu'un fichier
manquant était seulement signalé.

```bash
python scripts/rejouer_tout.py --lister          # voir les étapes sans rien lancer
python scripts/rejouer_tout.py --sans-collecte   # partir des tables déjà écrites
python scripts/rejouer_tout.py --sans-vecteurs   # sauter l'évaluation dense
```

Compter deux minutes sans la collecte ni les vecteurs. `make tout` fait la même
chose.

### Ce que chaque étape écrit, et où le lire

| Commande | Produit | À lire |
|---|---|---|
| `scripts/build_week1.py --suffixe _40molecules` | les 26 tables consolidées | `data/reference/` |
| `scripts/build_index.py` | les passages de la base française | `data/processed/passages_bdm.jsonl` |
| `scripts/construire_corpus.py` | les passages du registre | `data/processed/corpus_40molecules.jsonl` |
| `scripts/build_unified_index.py` | **l'index unique, 69 102 passages** | `data/processed/passages_all.jsonl` |
| `scripts/build_documents_index.py` | les métadonnées par document | `data/processed/documents_index.json` |
| `scripts/tableau_conformite.py` | le tableau de conformité par source | [`docs/CONFORMITE.md`](docs/CONFORMITE.md) |
| `scripts/run_refusal_eval.py` | les refus sur les questions sans réponse | `eval/results/refusal_eval.md` |
| `scripts/run_trap_eval.py` | reformulation et noms proches | `eval/results/trap_eval.md` |
| `scripts/comparer_tailles_passages.py` | l'effet de la taille des passages | `eval/results/tailles_passages.md` |
| `scripts/run_retrieval_eval.py` | lexical contre vecteurs | `eval/results/retrieval_eval.md` |

> **`passages_all.jsonl` n'est pas au dépôt** : 165 Mo, au-dessus de la limite
> de 100 Mo par fichier de GitHub. Il se rebâtit en cinq secondes avec
> `python scripts/build_unified_index.py`, à partir des trois fichiers sources
> qui, eux, sont versionnés. La sortie doit annoncer **69 102 passages** ; si
> elle en annonce 11 791, c'est que le `git pull` n'a pas été fait.

---

## État d'avancement

| Brique | Module | État |
|---|---|---|
| Modèle de données + provenance | `schemas.py` | ✅ implémenté, testé |
| Contrôle des chiffres | `answer/number_guard.py` | ✅ implémenté, testé |
| Normalisation des noms + ambiguïtés | `normalize/names.py` | ✅ implémenté, testé |
| Réconciliation des sources | `reconcile/conflicts.py` | ✅ implémenté, testé |
| Découpage en rubriques | `extract/sections.py` | ✅ implémenté, testé |
| Recherche BM25 (référence) | `retrieve/bm25.py` | ✅ implémenté, testé |
| Lecture des dosages et conditionnements | `normalize/dosage.py` | ✅ implémenté, testé |
| Catalogue, dictionnaire des noms, équivalents | `normalize/catalogue.py` | ✅ implémenté, testé |
| Lecture des classeurs de la nomenclature | `collect/nomenclature.py` | ✅ implémenté, testé |
| Lecture des exports dzair-pharma | `collect/dzair.py` | ✅ implémenté, testé |
| Comparaison des deux sources | `reconcile/crosscheck.py` | ✅ implémenté, testé |
| Registre des sources + conformité | `collect/registry.py` | ✅ implémenté |
| Collecte effective | `scripts/collect.py` | 🚧 semaine 1–2 |
| Lecture PDF / OCR | `extract/` | 🚧 semaine 2 |
| Index vectoriel | `retrieve/` | 🚧 semaine 3 |
| Chaîne de réponse (RAG) | `answer/pipeline.py` | 🚧 semaine 3 |
| Harnais d'évaluation | `scripts/run_eval.py` | 🚧 semaine 3–4 |
| Interface web | `web/` + `api/` | ✅ maquette complète, à brancher |

Les endpoints qui dépendent du corpus répondent `503` avec la marche à suivre plutôt qu'une réponse vraisemblable sans source. C'est volontaire.

---

## Hiérarchie des sources

Du plus fiable au moins fiable. En cas de contradiction, le rang supérieur l'emporte — et le système dit pourquoi.

| Rang | Source | Accès | Remarque |
|---|---|---|---|
| 4 | RCP et notices officiels (ANPP) | manuel | source prioritaire |
| 3 | Nomenclature officielle (Ministère) | manuel | `robots.txt` interdit l'automatisation |
| 2 | Thésaurus ANSM, DailyMed, EMA | manuel | étrangères : **complément, jamais substitut** |
| 1 | Pharm'Net, MEDAlgérie, dzair-pharma | manuel | non officielles, toujours signalées comme telles |
| 0 | Forums, blogs, réseaux sociaux | interdit | écartés du corpus |

Le registre vit dans [`data/reference/source_registry.yaml`](data/reference/source_registry.yaml) et il est **appliqué par le code** : `assert_collectable()` refuse toute collecte automatique sur une source dont le `robots.txt` et les CGU n'ont pas été consignés. Les relevés bruts de `robots.txt` et des conditions d'utilisation, datés, sont dans [`docs/conformite/`](docs/conformite/).

---

## Les quatre niveaux d'interaction

Classification du Thésaurus de l'ANSM. L'assistant indique **toujours** le niveau et sa source, et ne transforme jamais un niveau léger en rassurance.

| Niveau | Libellé | Signification |
|---|---|---|
| 4 | Contre-indication | l'association ne doit pas être faite |
| 3 | Association déconseillée | à éviter, sauf nécessité |
| 2 | Précaution d'emploi | possible, avec surveillance ou ajustement |
| 1 | À prendre en compte | risque à garder en tête |

« Aucune interaction trouvée » n'est **pas** « sans risque ».

---

## Structure du dépôt

```
pharmeazor/
├── src/pharmeazor/
│   ├── schemas.py            # modèle de données : provenance, citations, conflits
│   ├── config.py             # configuration par variables d'environnement
│   ├── collect/              # registre des sources + conformité robots.txt / CGU
│   ├── extract/              # découpage des notices en rubriques
│   ├── normalize/            # DCI, noms commerciaux, ATC, fautes de frappe
│   ├── retrieve/             # BM25 (référence) + index vectoriel
│   ├── reconcile/            # détection et arbitrage des désaccords
│   ├── answer/               # chaîne de réponse + contrôle des chiffres
│   └── api/                  # application FastAPI
├── web/                      # interface (identité visuelle, splash, plexus)
├── data/
│   ├── raw/ interim/ processed/   # corpus — ignoré par git
│   └── reference/            # registre des sources, liste des médicaments
├── eval/questions.yaml       # jeu de test annoté, rejouable d'un clic
├── scripts/                  # collect · build_index · run_eval
├── tests/                    # 132 tests
└── docs/                     # architecture, sources, évaluation
```

---

## Évaluation

Le projet est noté sur des **chiffres**, pas sur des impressions. Chaque comparaison garde sa trace dans [`eval/`](eval/) : tableau avant/après, méthode, échantillon.

Mesures suivies :

- **exactitude des citations** — le passage cité contient-il réellement l'information ?
- **rappel du retriever @k** — BM25 contre vecteurs sémantiques
- **couverture des rubriques** — sur un échantillon de 20 notices vérifiées à la main
- **normalisation des noms** — sur au moins 40 noms saisis de différentes manières
- **désaccords retrouvés** — au moins 10 conflits réels annotés
- **taux de refus corrects** — sur les questions hors périmètre
- **appels au modèle** — nombre utilisé, cache compris

---

## Périmètre

**Inclus** — identification et noms, indications, contre-indications, posologie, interactions, effets indésirables, équivalents enregistrés en Algérie, sur 30 à 50 médicaments de trois classes : antalgiques et anti-inflammatoires, antibiotiques courants, antihypertenseurs.

**Exclu** — diagnostic, choix d'un traitement, ordonnance, conseil médical personnalisé, compléments alimentaires, dispositifs médicaux.

Le système aide à **retrouver et contrôler** l'information. La décision reste celle du pharmacien. Les ordonnances de test sont fictives ; aucune donnée de vrai patient n'est utilisée.

---

## Documentation

- [`DOSSIER-DE-PREUVES.md`](DOSSIER-DE-PREUVES.md) — contribution par personne et volumes produits, relevés à l'exécution
- [`data/reference/source_registry.yaml`](data/reference/source_registry.yaml) — le registre des sources, appliqué par le code
- [`docs/conformite/`](docs/conformite/) — les relevés de `robots.txt` et des conditions d'utilisation, datés
- [`eval/`](eval/) — le jeu de questions annotées et les résultats chiffrés
- [`explorations/`](explorations/) — les carnets qui montrent le traitement étape par étape
- [`journal_traitement.ipynb`](journal_traitement.ipynb) — le journal du traitement, exécutable
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — conventions de branche, de commit et de revue

---

## Équipe

| Nom | Rôle | GitHub |
|---|---|---|
| *à compléter* | Collecte et conformité des sources | |
| *à compléter* | Extraction et OCR | |
| *à compléter* | Normalisation des noms | |
| *à compléter* | Recherche et évaluation | |
| *à compléter* | Interface et API | |

Encadrant : **Pr. BOURAMOUL** — Module RCR, M1 IA.

---

## Licence

MIT — voir [LICENSE](LICENSE).

> ⚠️ Projet universitaire. Les contenus produits sont des exemples de démonstration et ne sont pas validés pour un usage professionnel.
