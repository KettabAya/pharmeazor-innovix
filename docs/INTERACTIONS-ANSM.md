# Les interactions face au Thesaurus ANSM

Genere par `python scripts/verifier_interactions_ansm.py`.

## 1. La version de la source, etablie

Releve le 04/12/2026 sur la page officielle de l'ANSM :

| Element | Valeur |
|---|---|
| Derniere version du Thesaurus | **15 septembre 2023** |
| Fichier publie le | 07/06/2024 |
| Nom du fichier | `20230915-thesaurus-interactions-medicamenteuses-septembre-2023.pdf` |
| Mise a jour arretee par l'ANSM | oui |
| Reste accessible jusqu'au | 15 juin 2027 |

**L'ANSM a mis fin au Thesaurus.** Elle ecrit que la version du
15 septembre 2023 est la derniere, qu'aucune actualisation ne suivra, et
que les seuls documents de reference opposables sont desormais les RCP et
les notices. Cela concerne directement ce projet : nos interactions
viennent d'un referentiel que son autorite d'origine n'entretient plus.
C'est une limite a declarer, pas un defaut a corriger.

## 2. Ce que portent nos 1 510 lignes

| Champ | Valeurs |
|---|---|
| `source_origine` | ANSM (1510) |
| `source_relais` | dzair_pharma (1510) |
| `autorite_effective` | Secondaire (1510) |

Toutes passent par dzair-pharma et sont declarees **secondaires** : aucune
n'est presentee comme lue dans le Thesaurus lui-meme. La chaine est donc
deja dite, ligne par ligne.

## 3. Les niveaux : l'ANSM en publie quatre, nous en portons trois

| Niveau ANSM | Lignes chez nous |
|---|---|
| Contre-indication | 153 |
| Association deconseillee | 639 |
| Precaution d'emploi | 718 |
| A prendre en compte | **0** |

Niveau publie par l'ANSM et absent de nos donnees : **A prendre en compte**.
Niveau present chez nous et inconnu de l'ANSM : aucun.

L'absence de << A prendre en compte >> n'est pas une perte de donnees de
notre part : c'est le niveau que l'ANSM elle-meme decrit comme
<< depourvu de recommandation pratique >>, et le relais ne le reprend pas.
Mais elle signifie qu'une interaction de ce niveau ne sera JAMAIS signalee
par le systeme. A dire au lecteur plutot qu'a laisser deviner.

## 4. Les 30 lignes a confronter au document

Tirage a pas regulier dans chaque niveau, apres tri : le meme depot rend
les memes lignes. Les trois dernieres colonnes se remplissent a la main,
le Thesaurus ouvert.

| # | Substance (inn) | Substance cible | Type | Niveau chez nous | Niveau ANSM | Concorde ? | Page |
|---|---|---|---|---|---|---|---|
| 1 | ACIDE ACETYLSALICYLIQUE | ACETAZOLAMIDE | Substance | Association déconseillée |  |  |  |
| 2 | ACIDE ACETYLSALICYLIQUE/CAFEIN | PROBENECIDE | Substance | Association déconseillée |  |  |  |
| 3 | ATENOLOL | TOPIQUES GASTRO-INTESTINAUX, ANTIA | Substance | Association déconseillée |  |  |  |
| 4 | CODEINE | BUPROPION | Substance | Association déconseillée |  |  |  |
| 5 | DICLOFENAC POTASSIQUE | NICORANDIL | Substance | Association déconseillée |  |  |  |
| 6 | IBUPROFENE / PARACETAMOL | AUTRES ANTI-INFLAMMATOIRES NON STÉ | Classe | Association déconseillée |  |  |  |
| 7 | MELOXICAM | NICORANDIL | Substance | Association déconseillée |  |  |  |
| 8 | NIFEDIPINE | CICLOSPORINE | Substance | Association déconseillée |  |  |  |
| 9 | PERINDOPRIL ARGININE | ESTRAMUSTINE | Substance | Association déconseillée |  |  |  |
| 10 | RAMIPRIL/FELODIPINE | INHIBITEURS PUISSANTS DU CYP3A4 | Classe | Association déconseillée |  |  |  |
| 11 | ACIDE ACETYLSALICYLIQUE | ANTICOAGULANTS ORAUX | Classe | Contre-indication |  |  |  |
| 12 | AZITHROMYCINE DIHYDRATEE EXPRI | DIHYDROERGOTAMINE | Substance | Contre-indication |  |  |  |
| 13 | CLARITHROMYCINE | ESZOPICLONE | Substance | Contre-indication |  |  |  |
| 14 | CLARITHROMYCINE | VÉNÉTOCLAX | Substance | Contre-indication |  |  |  |
| 15 | DICLOFENAC SODIQUE | MIFAMURTIDE | Substance | Contre-indication |  |  |  |
| 16 | GENTAMICINE SULFATE (GENTAMICI | ATALUREN | Substance | Contre-indication |  |  |  |
| 17 | IBUPROFENE/PSEUDOEPHEDRINE CHL | AUTRES SYMPATHOMIMETIQUES INDIRECT | Classe | Contre-indication |  |  |  |
| 18 | METRONIDAZOLE/MICONAZOLE/LIDOC | AUTRES ANTIARYTHMIQUES | Classe | Contre-indication |  |  |  |
| 19 | PARACETAMOL/PSEUDOEPHEDRINE (S | IMAO IRRÉVERSIBLES | Classe | Contre-indication |  |  |  |
| 20 | PIROXICAM SOUS FORME DE COMPLE | MIFAMURTIDE | Substance | Contre-indication |  |  |  |
| 21 | ACIDE ACETYLSALICYLIQUE | ANTAGONISTES DES RÉCEPTEURS DE L'A | Classe | Précaution d'emploi |  |  |  |
| 22 | ATENOLOL | AMIODARONE | Substance | Précaution d'emploi |  |  |  |
| 23 | CELECOXIB | INHIBITEURS DE L'ENZYME DE CONVERS | Classe | Précaution d'emploi |  |  |  |
| 24 | CLARITHROMYCINE | TOLVAPTAN | Substance | Précaution d'emploi |  |  |  |
| 25 | ENALAPRIL MALEATE/HYDROCHLOROT | EPLERENONE | Substance | Précaution d'emploi |  |  |  |
| 26 | IBUPROFENE/PSEUDOEPHEDRINE CHL | INHIBITEURS DE L'ENZYME DE CONVERS | Classe | Précaution d'emploi |  |  |  |
| 27 | MELOXICAM | TACROLIMUS | Substance | Précaution d'emploi |  |  |  |
| 28 | NEBIVOLOL CHLORHYDRATE (NEBIVO | PROPAFENONE | Substance | Précaution d'emploi |  |  |  |
| 29 | PERINDOPRIL ARGININE/INDAPAMID | ANTI-INFLAMMATOIRES NON STÉROÏDIEN | Classe | Précaution d'emploi |  |  |  |
| 30 | PIROXICAM SOUS FORME DE COMPLE | COBIMÉTINIB | Substance | Précaution d'emploi |  |  |  |

Une ligne qui ne concorde pas n'est pas forcement une erreur de collecte :
le relais peut avoir repris une version anterieure a septembre 2023. Notez
alors ce que dit le document, et la page : c'est la preuve.
