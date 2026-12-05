# Tableau de conformité par source

Régénéré par `python scripts/tableau_conformite.py`.

Les trois cas, tels que posés le 21/11/2026 :

1. **Rien ne l'interdit** — automatisation limitée et respectueuse
   (cache, délais, pas de collecte massive).
2. **Conditions floues** — collecte manuelle.
3. **Le site l'interdit** — collecte manuelle obligatoire, ou source écartée.

| Source | Pays | Rang | Cas | robots.txt daté | Méthode | Documents |
|---|---|---|---|---|---|---|
| `anpp_rcp` | DZ | OFFICIAL | 3 | *non relevé* | manuelle | 32 |
| `nomenclature` | DZ | NOMENCLATURE | 1 | [2026-11-15](conformite/robots-miph.gov.dz-2026-11-15.txt) | automatisée (cache, délais) | 5 |
| `ansm_thesaurus` | FR | INSTITUTIONAL | 1 | [2026-11-15](conformite/robots-ansm.sante.fr-2026-11-15.txt) | automatisée (cache, délais) | — |
| `dailymed` | US | INSTITUTIONAL | 2 | *non relevé* | écartée | — |
| `ema` | EU | INSTITUTIONAL | 2 | [2026-11-15](conformite/robots-www.ema.europa.eu-2026-11-15.txt) | manuelle | — |
| `pharmnet` | DZ | PROFESSIONAL | 2 | *non relevé* | manuelle | 853 |
| `ansm_bdpm` | FR | INSTITUTIONAL | 1 | [2026-11-15](conformite/robots-base-donnees-publique.medicaments.gouv.fr-2026-11-15.txt) | automatisée (cache, délais) | 0 *(non présent sur cette machine)* |
| `vidal` | FR | PROFESSIONAL | 3 | *non relevé* | écartée | — |
| `medalgerie` | DZ | PROFESSIONAL | 3 | *non relevé* | écartée | — |
| `dzair_pharma` | DZ | PROFESSIONAL | 3 | [2026-11-15](conformite/robots-www.dzair-pharma.net-2026-11-15.txt) | manuelle | 45 |
| `forums` |  | DISCARDED | 3 | — | écartée | — |

## Pourquoi ce cas, source par source

- **`anpp_rcp`** — cas 3. Collecte manuelle obligatoire, demandée par l'enseignant.
- **`nomenclature`** — cas 1. robots.txt n'interdit rien ; téléchargement manuel des fichiers publiés.
- **`ansm_thesaurus`** — cas 1. robots.txt n'interdit rien ; thésaurus consulté, non aspiré.
- **`dailymed`** — cas 2. Droits de réutilisation des labels non confirmés.
- **`ema`** — cas 2. Conditions de réutilisation non confirmées pour un usage dérivé.
- **`pharmnet`** — cas 2. Aucune CGU identifiée au 13/11/2026 : conditions floues.
- **`ansm_bdpm`** — cas 1. robots.txt autorise les chemins publics ; réutilisation sous attribution.
- **`vidal`** — cas 3. Les CGU interdisent toute reproduction sans consentement.
- **`medalgerie`** — cas 3. robots.txt non vérifiable (certificat TLS invalide au 15/11/2026).
- **`dzair_pharma`** — cas 3. robots.txt interdit /api/, /admin et /diff. Recoupement manuel seulement.
- **`forums`** — cas 3. Écartés du corpus par la règle du projet.

## Ce qui n'est pas utilisé

**Les données de démonstration d'interactions de Pharm'Net ne sont pas
utilisées.** Les 1 510 interactions de `data/reference/interactions_40molecules.csv`
portent toutes `source_origine = ANSM` et `source_relais = dzair_pharma` ;
le fichier ne contient aucune occurrence de Pharm'Net. Ce qui vient de
Pharm'Net, ce sont 853 fiches produit et 270 photographies, sans interaction.

Sont également écartés : les prix, les stocks, les forums, les blogs et les
réseaux sociaux.

**Cinq passages d'une notice sont écartés à la recherche.** Le document
`paracetamol_doliprane_2.4_notice` est l'OCR d'une photographie de notice
papier, et son JSON source ne contient aucun texte de notice. Mesure du
04/12/2026 : les cinq passages les plus abîmés des 69 278 du corpus en
viennent tous, et les deux pires sont une table de doses pédiatriques par
poids où « ml » est devenu « mt » et les milligrammes sont illisibles
(« 4RO ma de lSml de suspension »). Un modèle qui citerait cela donnerait
une dose fausse à un enfant, et aucune vérification ne pourrait le
rattraper, puisque la dose juste n'est dans aucune de nos sources.

Le filtre est `_illisible` dans `answer/pipeline.py`, appliqué sur les deux
voies de recherche : au-delà de 0,5 % de signes de bruit, un passage n'est
pas montré au modèle. Le passage suivant du corpus est à 0,35 %, et aucun
autre document n'atteint le seuil. Les passages restent dans
`passages_all.jsonl` : les retirer changerait la liste des identifiants et
invaliderait le cache des embeddings pour toute l'équipe.

Cette notice est à reprendre : il faut la ressaisir depuis le document
d'origine, ou la retirer du corpus et déclarer la posologie pédiatrique de
ce produit comme non couverte.

**La posologie pédiatrique par poids du Doliprane 2,4 % n'est pas
couverte.** Le tableau de doses du RCP a perdu l'alignement de ses
colonnes à l'extraction. Le produit titre 2,4 %, soit 24 mg/ml, ce qui
permet de vérifier chaque ligne par le calcul :

| poids | volume | mg écrits | volume × 24 | |
|---|---|---|---|---|
| 5–6 kg | 3 ml | 72 mg | 72 | juste |
| 7–8 kg | 4 ml | *absent* | 96 | |
| 9–10 kg | 5 ml | 96 mg | 120 | **faux** |
| 14–16 kg | 8 ml | 120 mg | 192 | **faux** |

La colonne des milligrammes a glissé d'une ligne. Interrogé sur un enfant
de 10 kg, le système répondait « 96 mg, soit 5 ml » — exactement ce que le
document dit, et un cinquième de moins que la dose. Le contrôle des
chiffres validait 3/3 : chaque nombre figure bien dans le passage, mais
rien ne peut vérifier qu'un nombre appartient à la bonne ligne.

Ces passages ne portent aucun signe de bruit : `_illisible` ne les voyait
pas. Le filtre est `_tableau_disloque`, qui cherche deux cellules mises
bout à bout — « 96 mg de 5 ml » là où un texte rédigé écrirait « 96 mg,
soit 5 ml ». Trois passages des 69 278 portent cette signature, tous de ce
produit ; une posologie rédigée qui mentionne un poids (`bdm-67770378`,
« De 6 à 9 ans (22-30kg) : 1 demi comprimé par prise ») ne la porte pas et
continue de répondre.

La dose juste n'est dans aucune de nos sources. La déduire du titrage
serait un calcul de notre part et non une citation : le système se taira
donc sur ce point jusqu'à ce que le tableau soit ressaisi à la main.

## Les copies datées

Les relevés intégraux sont dans [`conformite/`](conformite/), à la date où
ils ont été pris. Le relevé détaillé de dzair-pharma, demandé en semaine 1,
est dans [`conformite/dzair-pharma-2026-11-15.md`](conformite/dzair-pharma-2026-11-15.md).
