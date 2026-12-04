# L'adaptateur de mots-clés : ce qu'il est, et d'où viennent ses mots

> « Évitez d'ajuster l'adaptateur de mots-clés sur les questions du jeu de
> test. »

Cette page répond à cette consigne par la mesure, et non par une promesse.
Elle dit où l'adaptateur se trouve, ce que chacun de ses mots vaut, et lesquels
ne tiennent pas l'examen. Les chiffres sont reproductibles : ils viennent du
corpus versionné et des jeux de questions du dépôt.

## Où il est

L'adaptateur est le dictionnaire `RUBRIQUES`, dans
`src/pharmeazor/answer/pipeline.py` (ligne 175). Il associe à chaque rubrique
clinique une liste de mots : si l'un d'eux figure dans la question, la
recherche est restreinte à cette rubrique.

Il n'est pas seul. `rubrique_demandee()` l'appelle d'abord, puis se rabat sur
`rubrique_par_le_sens()`, qui compare la question aux **descriptions** des huit
sections du corpus par cosinus d'embeddings. Les deux voies se distinguent sur
ce point précis :

| | d'où viennent ses termes | ajustable sur une question ? |
|---|---|---|
| `RUBRIQUES` (mots-clés) | écrits à la main | **oui**, un mot de plus suffit |
| `DESCRIPTIONS_RUBRIQUES` (sens) | les noms des sections du corpus | non : décrire une section ne vise aucune question |

Ce choix est la réponse de conception à la consigne : devant une question mal
routée, nous avons ajouté **une voie sémantique** au lieu d'ajouter un mot-clé
par question manquée. Un mot-clé par échec aurait fait monter le score sans
rien améliorer ailleurs — c'est exactement ce que la consigne interdit.

## D'où vient chaque mot : le compte

Mesure du 04/12/2026. Un mot-clé qui figure dans les 69 278 passages est le
vocabulaire des documents eux-mêmes : il serait là même sans jeu de test. Un
mot absent du corpus et présent dans une question a été écrit en regardant les
questions.

Sur les **39 mots-clés** des cinq rubriques cliniques :

| | nombre | lecture |
|---|---|---|
| présents dans le corpus | **22** | vocabulaire des documents, légitime |
| absents du corpus, présents dans une question du dépôt | **4** | **à déclarer**, voir ci-dessous |
| absents des deux | 13 | termes anglais écrits a priori, jamais vérifiés |

Les 22 premiers se comptent dans le corpus : « contre indication » 7 494 fois,
« effets indésirables » 32 707, « interaction » 19 836, « dosage » 62 957,
« indication » 17 535. Aucun n'a été inventé pour une question.

### Les quatre mots que nous déclarons

```
contre_indications  'contraindication'   0 fois dans le corpus,  12 dans les questions
effets_indesirables 'adverse'            0 fois dans le corpus,   7 dans les questions
interactions        'combined with'      0 fois dans le corpus,   2 dans les questions
indications         'indicated'          0 fois dans le corpus,   3 dans les questions
```

Ces quatre mots sont **anglais**, et le corpus est français à 93,7 % : un corpus
français ne peut pas les contenir, donc l'absence seule ne prouve pas
l'ajustement. Mais ils ne sont pas non plus la traduction d'un terme vu dans un
document — ils ont été ajoutés parce que des questions les employaient. Nous ne
pouvons pas affirmer qu'ils auraient été écrits sans le jeu de test. **Nous les
déclarons donc comme ajustés sur les questions**, et tout score obtenu sur des
questions anglaises doit être lu avec cette réserve.

Les 13 derniers (`must not`, `should not take`, `allergy`, `side effect`,
`undesirable`, `other medicines`, `taken together`, `take together`,
`taken with`, `take with`, `combine with`, `how much`, `treats`) ne se trouvent
ni dans le corpus ni dans aucune question : ils ne décident rien aujourd'hui.
Ils ne faussent aucun score, mais ils ne sont pas mesurés non plus.

## Ce que l'adaptateur décide réellement

Mesure sur 22 questions (les 15 `answerable` du jeu de travail plus 7
reformulations) :

- les mots-clés tranchent **18 fois sur 22** ;
- sur les 4 questions qu'ils laissent sans rubrique, le sens rend 0,839 et
  0,842 pour les deux reformulations cliniques — les deux correctes — contre
  0,789 et 0,825 pour deux questions de prix, qui n'ont pas de rubrique.

Les deux groupes **se chevauchent** : aucun seuil ne les sépare. Ce n'est donc
pas `SEUIL_RUBRIQUE_PAR_LE_SENS` qui protège des questions de prix, c'est
`HORS_PERIMETRE` dans `checks.py`, qui les refuse quelle que soit la rubrique.
Le seuil ne sert qu'à s'abstenir quand rien ne ressort.

## L'état réel du jeu de questions

*Corrigé le 04/12/2026. Une version antérieure de cette page affirmait que le
jeu de test « n'est pas encore un jeu de test ». C'était faux, et le comptage
ci-dessous le montre.*

**30 questions sont écrites**, ce qui est exactement la cible annoncée en tête
de `eval/questions.yaml` (« Target: at least 30 questions »).

| fichier | écrites | à finir |
|---|---|---|
| `eval/questions.yaml` | 6 (Q006, Q008, Q010–Q013) | 7 (Q001–Q005, Q007, Q009) |
| `eval/questions_subset.yaml` | 24 (15 answerable, 4 unanswerable, 5 multi_step) | 0 |
| **total** | **30** | 7 |

Les 7 restantes sont des **modèles à trous** — `[medicament]`, `[X]`, `[Y]` —
avec `expected_answer: TODO`. Elles couvrent les niveaux 1 à 3 et deux cas de
comportement ; les finir ajouterait de la variété, mais leur absence n'empêche
pas de mesurer.

### Ce qui, lui, était vraiment cassé

Les trois références de `questions.yaml` écrites le 15/11/2026 pointaient
**toutes le mauvais passage** :

| question | identifiant écrit | ce qu'il désignait au 04/12 |
|---|---|---|
| Q010 — PLANADIX CONFORT + | `nom-produit-DZ-0033` | PARACETAMOL CODEINE PHYSIOPHARM |
| Q011 — équivalents de BIOPAMOX | `nom-equiv-EQ-0009` | CO SARTEG (valsartan) |
| Q012 — DOLIRHUME | `interaction-0072` | ACIDE ACÉTYLSALICYLIQUE + NICORANDIL |

Les identifiants du catalogue sont **positionnels** : ils suivent l'ordre des
groupes dans les tables, pas le produit. Quand le corpus est passé de 417 à
69 278 passages, chacun a glissé vers un autre produit — sans rien signaler,
puisque l'identifiant existait toujours.

Une évaluation lancée dans cet état aurait mesuré la justesse des citations
contre le mauvais passage : un système citant le **bon** passage aurait été
compté en erreur.

Corrigé (`DZ-0040`, `EQ-0031`, `interaction-1331`), et chaque référence porte
désormais des **ancres** — des bouts de texte que le passage doit contenir.
`tests/test_jeu_de_questions.py` les vérifie à chaque exécution : une référence
qui glisse fait maintenant échouer un test au lieu de fausser une mesure.

### La réserve qui demeure

Les questions sont écrites par nous, et l'adaptateur de mots-clés aussi. Un
score mesuré sur ce jeu mesure donc en partie notre accord avec nous-mêmes,
quelle que soit sa valeur. C'est pourquoi les mesures que ce dépôt publie
(`eval/results/refusal_eval.md`, `trap_eval.md`, `tailles_passages.md`,
`retrieval_eval.md`) portent sur des **comportements vérifiables** — un refus,
un piège de reformulation, une longueur — plutôt que sur un seul taux de bonnes
réponses. Un « n/n » présenté seul reste à éviter.

## Refaire les mesures

```
python scripts/run_refusal_eval.py
python scripts/run_trap_eval.py
```

L'audit des 39 mots-clés ci-dessus se refait en comptant chaque mot dans
`data/processed/passages_all.jsonl` d'une part, dans `eval/` et les deux
scripts d'évaluation d'autre part.
