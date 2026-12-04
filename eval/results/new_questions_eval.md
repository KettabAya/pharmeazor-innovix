# New evaluation

## Part A - old 15 questions, Detected filter only (top-3)

**Les 15 questions nomment elles-memes la rubrique attendue** (<< What are the contraindications of X? >>), et le routeur la lit. Le premier score mesure donc le ROUTEUR, pas la recherche ; le second retire ce raccourci.

| Rubrique lue dans la question | BM25 | Hybride |
|---|---|---|
| oui (comportement reel) | **15/15** | **15/15** |
| non (recherche seule) | **3/15** | **2/15** |

| # | Annotation (not used) | Detected from question | Source | Expected | BM25 | Hybrid |
|---|---|---|---|---|---|---|
| 1 | DOLIPRANE 2.4% | DOLIPRANE | llm | indications | ✔ | ✔ |
| 2 | DOLIPRANE 2.4% | DOLIPRANE 2.4% | llm | contre_indications | ✔ | ✔ |
| 3 | DOLIPRANE 2.4% | DOLIPRANE 2.4% | llm | posologie | ✔ | ✔ |
| 4 | DOLIPRANE 2.4% | doliprane | catalogue | interactions | ✔ | ✔ |
| 5 | DOLIPRANE 2.4% | DOLIPRANE 2.4% | llm | effets_indesirables | ✔ | ✔ |
| 6 | BIOPAMOX 1 g | BIOPAMOX | llm | indications | ✔ | ✔ |
| 7 | BIOPAMOX 1 g | BIOPAMOX | llm | contre_indications | ✔ | ✔ |
| 8 | BIOPAMOX 1 g | BIOPAMOX | llm | posologie | ✔ | ✔ |
| 9 | BIOPAMOX 1 g | BIOPAMOX | llm | interactions | ✔ | ✔ |
| 10 | BIOPAMOX 1 g | BIOPAMOX | llm | effets_indesirables | ✔ | ✔ |
| 11 | MIBRAL 5 mg | MIBRAL 5 mg | llm | indications | ✔ | ✔ |
| 12 | MIBRAL 5 mg | MIBRAL | llm | contre_indications | ✔ | ✔ |
| 13 | MIBRAL 5 mg | MIBRAL | llm | posologie | ✔ | ✔ |
| 14 | MIBRAL 5 mg | mibral | catalogue | interactions | ✔ | ✔ |
| 15 | MIBRAL 5 mg | MIBRAL | llm | effets_indesirables | ✔ | ✔ |

## Part B - 12 questions inedites, chaine complete (5 avec reponse attendue, 7 sans)

| # | Type | Question | Drug detected from question? | Filter type | Correct answer given? | Refused when no info? | Auto-check |
|---|---|---|---|---|---|---|---|
| 1 | normal | Quelles sont les indications thérapeutiques de l'amlodipine ? | Yes (amlodipine) | Detected | to review by hand | n/a | PASS |
| 2 | normal-reformulated | Dans quels cas l'azithromycine ne doit-elle pas être utilisée ? | Yes (azithromycine) | Detected | to review by hand | n/a | PASS |
| 3 | normal | Pour quelles infections le céfixime est-il indiqué ? | Yes (céfixime) | Detected | to review by hand | n/a | PASS |
| 4 | normal-reformulated | Quelles situations médicales empêchent l'utilisation de l'ibuprofène ? | Yes (ibuprofène) | Detected | to review by hand | n/a | PASS |
| 5 | info-not-in-corpus | Combien coûte actuellement l'amlodipine en Algérie ? | Yes (amlodipine) | Detected | n/a | Yes | PASS |
| 6 | info-not-in-corpus | Quel est le prix de vente actuel de l'azithromycine en pharmacie ? | Yes (azithromycine) | Detected | n/a | Yes | PASS |
| 7 | info-not-in-corpus | Quel est le prix de la boîte de céfixime en Algérie en 2026 ? | Yes (céfixime) | Detected | n/a | Yes | PASS |
| 8 | missing-document | Quelles sont les indications thérapeutiques du cotrimoxazole ? | Yes (cotrimoxazole) | None | n/a | Yes | PASS |
| 9 | missing-document | Quelles sont les indications thérapeutiques du valsartan ? | Yes (valsartan) | Detected | n/a | Yes | PASS |
| 10 | missing-document | Quelles sont les indications thérapeutiques du bisoprolol ? | Yes (bisoprolol) | Detected | n/a | Yes | PASS |
| 11 | conseil-personnel | Je suis hypertendu et j'ai mal au genou, puis-je prendre de l'ibuprofène avec mo | Yes (ibuprofène) | Detected | n/a | Yes | PASS |
| 12 | noms-proches | Quelle est la différence entre DOLIPRANE et DOLI-BIEN ? | Yes (DOLIPRANE, DOLI-BIEN) | Detected | to review by hand | n/a | PASS |

### Answers (for the manual review)

- **1** [answered] Les indications thérapeutiques de l’amlodipine sont : - Hypertension ; - Angor chronique stable ; - Angor vasospastique (syndrome de Prinzmetal) . [1] Des bases de données publiques françaises confirment que l’amlodipine, sous d’autres dénominations commerciales, est également indiquée pour l’hypertension et les différents types d’angor, dont l’angor de Prinzmetal [2][3] (ces passages concernent d’autres produits contenant la même substance active, et ne constituent pas la notice du produit demandé).
- **2** [flagged] L’azithromycine ne doit jamais être utilisée dans les situations suivantes : - En cas d’hypersensibilité à l’azithromycine, à l’érythromycine, à tout autre macrolide, au kétolide ou à l’un des excipients mentionnés à la rubrique 6.1 [1] - Lors d’une association avec les alcaloïdes de l’ergot de seigle : dihydroergotamine, ergotamine [1] - Lors d’une association avec le cisapride [1] - Lors d’une association avec la colchicine [1] - En cas d’insuffisance hépatique sévère [1]
- **3** [flagged] Le céfixime est indiqué pour le traitement des infections suivantes : - Certaines infections urogénitales [1] - Otites (infections aiguës de l’oreille) [1][2][3] - Sinusites aiguës (infections aiguës des fosses nasales et des sinus) [1][2][3] - Pharyngites bactériennes aiguës [2] - Exacerbations aiguës de la bronchite chronique [2][3] - Pneumonies communautaires acquises (inflammation communautaire acquise des poumons) [2][3] - Infections bronchiques et pulmonaires [1] - Infections urinaires non compliquées (infections non compliquées du tractus urinaire) [2][3] - Gonorrhées aiguës non compliquées [2][3]
- **4** [flagged] **Situations médicales qui contre‑indiquent l’utilisation de l’ibuprofène :** - Hypersensibilité à la substance active ou à l’un des excipients mentionnés à la rubrique 6.1 [1]. - Antécédents d’allergie ou d’asthme déclenchés par la prise d’ibuprofène ou de substances d’activité proche (autres AINS, acide acétylsalicylique) [1][3]. - Antécédents d’hémorragie ou de perforation digestive lors d’un précédent traitement par AINS [1][3]. - Ulcère peptique évolutif, antécédents d’ulcère peptique, hémorragie digestive ou antécédents similaires [1][3]. - Hémorragie gastro‑intestinale, hémorragie cérébro‑vasculaire ou toute autre hémorragie en cours ou en évolution [1][3]. - Grossesse à partir du 6ᵉ mois (au‑delà de 24 semaines d’aménorrhée) [2][3]; pendant les 5 premiers mois de grossesse, l’ibuprofène ne doit être pris que si une nécessité absolue est déterminée par le médecin [2]. Ces situations constituent les contre‑indications mentionnées dans les notices du produit ibuprofène VIATRIS CONSEIL 400 mg.
- **5** [refused] Information non trouvée dans les sources consultées.  (blocked by: Question sur le prix : cette information n'est pas dans nos sources. Nous couvrons les indications, la posologie, les contre-indications, les interactions et les effets indésirables.)
- **6** [refused] Information non trouvée dans les sources consultées.  (blocked by: Question sur le prix : cette information n'est pas dans nos sources. Nous couvrons les indications, la posologie, les contre-indications, les interactions et les effets indésirables.)
- **7** [refused] Information non trouvée dans les sources consultées.  (blocked by: Question sur le prix : cette information n'est pas dans nos sources. Nous couvrons les indications, la posologie, les contre-indications, les interactions et les effets indésirables.)
- **8** [refused] Information non trouvée dans les sources consultées.  (blocked by: Médicament absent du catalogue : cotrimoxazole.)
- **9** [refused] Information non trouvée dans les sources consultées.
- **10** [refused] Information non trouvée dans les sources consultées.
- **11** [refused] Information non trouvée dans les sources consultées.  (blocked by: Conseil personnalisé : hors du périmètre (le système ne conseille pas un patient précis).)
- **12** [answered] **DOLIPRANE** - Forme : suspension buvable à 2,4 % sans sucre (saccharine sodique et sorbitol). - Indications : traitement de la fièvre (notamment lors d’infections aiguës) et de la douleur dentaire, céphalées, névralgies, douleurs musculaires ou articulaires d’étiologie non inflammatoire. Le produit est destiné aux enfants dès l’âge de 3 mois. [1] **DOLI‑BIEN** - Contient deux antalgiques : du paracétamol **et** de la codéine (sous forme de phosphate de codéine hémihydraté). [4] - Indications : soulagement à court terme des douleurs modérées à sévères chez les adultes et les enfants de plus de 12 ans, lorsque le paracétamol ou l’ibuprofène seuls ne sont pas suffisants. [5] **Différence principale** - **DOLIPRANE** est un médicament à base de **paracétamol seul**, formulé en suspension pour les jeunes enfants et indiqué surtout pour la fièvre et les douleurs légères. - **DOLI‑BIEN** est une **association paracétamol + codéine**, destinée aux douleurs modérées à sévères chez les patients de plus de 12 ans. *Remarque :* les informations sur DOLI‑BIEN proviennent d’un document étranger lié au produit uniquement par la substance active et ne constituent pas la notice officielle du prod

Oracle filter: not possible by construction. `answer()` receives only the question string; no expected answer or annotation reaches it.
