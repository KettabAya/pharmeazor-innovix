# Codes ATC — confirmation auprès de la source officielle

L'enseignant a remis les codes « à titre indicatif » et demande de les
confirmer avant usage. La source est l'index ATC/DDD du centre
collaborateur de l'OMS, <https://atcddd.fhi.no/atc_ddd_index/>.

Son `robots.txt` n'interdit rien et demande dix secondes entre deux
requêtes : le relevé daté est dans [`conformite/`](conformite/), et le
script respecte ce délai. Chaque page est mise en cache, donc jamais
redemandée.

**40 codes sur 40 sont justes.** 36 confirmes par comparaison automatique du
nom, et 4 relus a la main : des associations que l'index nomme par leur
principe actif plutot que par leur nom usuel.

| # | Substance | Code ATC | Nom à l'index |
|---|---|---|---|
| 1 | paracétamol | `N02BE01` | paracetamol |
| 2 | ibuprofène | `M01AE01` | ibuprofen |
| 3 | diclofénac | `M01AB05` | diclofenac |
| 4 | kétoprofène | `M01AE03` | ketoprofen |
| 5 | naproxène | `M01AE02` | naproxen |
| 7 | méloxicam | `M01AC06` | meloxicam |
| 8 | piroxicam | `M01AC01` | piroxicam |
| 9 | célécoxib | `M01AH01` | celecoxib |
| 10 | tramadol | `N02AX02` | tramadol |
| 12 | néfopam | `N02BG06` | nefopam |
| 13 | amoxicilline | `J01CA04` | amoxicillin |
| 15 | céfixime | `J01DD08` | cefixime |
| 16 | céfuroxime | `J01DC02` | cefuroxime |
| 17 | ceftriaxone | `J01DD04` | ceftriaxone |
| 18 | azithromycine | `J01FA10` | azithromycin |
| 19 | clarithromycine | `J01FA09` | clarithromycin |
| 20 | ciprofloxacine | `J01MA02` | ciprofloxacin |
| 21 | lévofloxacine | `J01MA12` | levofloxacin |
| 22 | doxycycline | `J01AA02` | doxycycline |
| 24 | métronidazole | `J01XD01` | metronidazole |
| 25 | gentamicine | `J01GB03` | gentamicin |
| 26 | clindamycine | `J01FF01` | clindamycin |
| 27 | amlodipine | `C08CA01` | amlodipine |
| 28 | nifédipine | `C08CA05` | nifedipine |
| 29 | périndopril | `C09AA04` | perindopril |
| 30 | ramipril | `C09AA05` | ramipril |
| 31 | énalapril | `C09AA02` | enalapril |
| 32 | losartan | `C09CA01` | losartan |
| 33 | valsartan | `C09CA03` | valsartan |
| 34 | bisoprolol | `C07AB07` | bisoprolol |
| 35 | aténolol | `C07AB03` | atenolol |
| 36 | nébivolol | `C07AB12` | nebivolol |
| 37 | hydrochlorothiazide | `C03AA03` | hydrochlorothiazide |
| 38 | indapamide | `C03BA11` | indapamide |
| 39 | spironolactone | `C03DA01` | spironolactone |
| 40 | méthyldopa | `C02AB01` | methyldopa (levorotatory) |

## Les quatre que la comparaison automatique n'a pas su rapprocher

Le script compare le nom français de la liste au nom anglais de l'index. Ces
quatre-là ne se ressemblent pas assez pour qu'un rapprochement automatique soit
honnête — ce sont trois associations, que l'index nomme par leur principe, et
un nom dont l'ordre des mots change d'une langue à l'autre.

**Relus un par un : les quatre codes sont justes.** Ce que dit l'index, et
pourquoi cela correspond :

| # | Substance | Code ATC | Ce que dit l'index | Lecture |
|---|---|---|---|---|
| 6 | acide acétylsalicylique | `N02BA01` | acetylsalicylic acid | Le même nom, dans l'ordre anglais. |
| 11 | paracétamol + codéine | `N02AA59` | codeine, combinations excl. psycholeptics | L'index classe cette association sous la codéine ; le paracétamol en est le composant non opioïde. |
| 14 | amoxicilline + acide clavulanique | `J01CR02` | amoxicillin and beta-lactamase inhibitor | L'acide clavulanique **est** l'inhibiteur de bêta-lactamase de cette association. |
| 23 | cotrimoxazole (sulfaméthoxazole + triméthoprime) | `J01EE01` | sulfamethoxazole and trimethoprim | « Cotrimoxazole » est le nom usuel de cette association ; l'index la nomme par ses deux composants. |

<details><summary>Ce que le script a écrit, sans relecture</summary>

| # | Substance | Code ATC | Ce que dit l'index |
|---|---|---|---|
| 6 | acide acétylsalicylique | `N02BA01` | acetylsalicylic acid |
| 11 | paracétamol + codéine | `N02AA59` | codeine, combinations excl. psycholeptics |
| 14 | amoxicilline + acide clavulanique | `J01CR02` | amoxicillin and beta-lactamase inhibitor |
| 23 | cotrimoxazole (sulfaméthoxazole + triméthoprime) | `J01EE01` | sulfamethoxazole and trimethoprim |

</details>
