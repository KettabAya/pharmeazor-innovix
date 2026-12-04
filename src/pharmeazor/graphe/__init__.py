"""Le graphe de connaissances : ses types, et la provenance qui les accompagne.

Le graphe dit les memes choses que les tableaux de ``data/reference/``, mais il
les dit sous une forme ou l'on peut se deplacer : d'une marque vers sa
substance, de la substance vers sa classe, de la classe vers une interaction.
C'est ce deplacement que le module demande en semaine 4, et qu'un tableau seul
ne permet pas sans rejoindre plusieurs fichiers a la main.

Le paquet est decoupe pour que cinq personnes y travaillent le meme jour sans
se marcher dessus :

    ontologie.py     les types et la regle de provenance   (le contrat commun)
    noeuds.py        produits, substances, labos, classes   (Kettab Aya)
    interactions.py  interactions et retraits               (Aya Belmir)
    documents.py     le pont vers les RCP et leurs passages (Aya Belmir)
    raisonnement.py  les regles R1 a R5 et les chemins      (Dounia Beddiaf)
    requetes.py      les requetes d'exemple sur le graphe   (Alaa N. Adjimi)

Seul ``ontologie.py`` est partage : les autres modules l'appellent et n'ecrivent
jamais dans les fichiers les uns des autres.

Le decoupage prevoyait ``regles.py`` et ``parcourir.py`` separement ; les regles
et les chemins ont finalement ete ecrits ensemble dans ``raisonnement.py``,
parce qu'une regle a besoin du chemin qui la justifie.
"""
