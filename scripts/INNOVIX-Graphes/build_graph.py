import pandas as pd
import networkx as nx
import matplotlib.pyplot as plt
import json
import unicodedata

from collections import Counter
from pathlib import Path

DATA_DIR = Path("data")

drugs = pd.read_csv(
    DATA_DIR / "drugs_40molecules.csv",
    dtype=str,
    keep_default_na=False
)

enrichment = pd.read_csv(
    DATA_DIR / "enrichissement_dzair_40molecules.csv",
    dtype=str,
    keep_default_na=False
)

equivalents = pd.read_csv(
    DATA_DIR / "equivalents_40molecules.csv",
    dtype=str,
    keep_default_na=False
)

aliases = pd.read_csv(
    DATA_DIR / "name_index_40molecules.csv",
    dtype=str,
    keep_default_na=False
)
g = nx.MultiDiGraph()
for row in drugs.to_dict("records"):

    drug_id = f"drug:{row['drug_id']}"

    g.add_node(
        drug_id,
        type="Medicament",
        **row
    )

for inn in drugs["inn"].unique():

    substance_id = f"substance:{inn}"

    g.add_node(
        substance_id,
        type="Substance",
        name=inn
    )

for row in drugs.to_dict("records"):

    drug_id = f"drug:{row['drug_id']}"

    substance_id = f"substance:{row['inn']}"

    g.add_edge(
        drug_id,
        substance_id,
        key="CONTIENT",
        relation="CONTIENT",
        strength=row["strength_raw"],
        form=row["form"]
    )

for lab_name, group in drugs.groupby("lab_name"):

    lab_id = f"lab:{lab_name}"

    countries = group["lab_country"].unique().tolist()

    g.add_node(
        lab_id,
        type="Laboratoire",
        name=lab_name,
        countries=countries
    )
for row in drugs.to_dict("records"):

    drug_id = f"drug:{row['drug_id']}"

    lab_id = f"lab:{row['lab_name']}"

    g.add_edge(
        drug_id,
        lab_id,
        key="FABRIQUE_PAR",
        relation="FABRIQUE_PAR",
        country=row["lab_country"]
    )

merged = drugs[
    ["drug_id", "inn", "registration_no", "brand_name"]
].merge(
    enrichment,
    on=["registration_no", "brand_name"],
    how="inner",
    validate="one_to_one"
)


merged.head()

for row in merged.to_dict("records"):

    code_atc = row["code_atc"].strip()

    if not code_atc:
        continue

    code = code_atc.split()[0]

    atc_id = f"atc:{code}"

    g.add_node(
        atc_id,
        type="ClasseATC",
        code=code,
        label=code_atc
    )

for row in merged.to_dict("records"):

    code_atc = row["code_atc"].strip()

    if not code_atc:
        continue

    code = code_atc.split()[0]

    substance_id = f"substance:{row['inn']}"

    atc_id = f"atc:{code}"

    g.add_edge(
        substance_id,
        atc_id,
        key="APPARTIENT_A",
        relation="APPARTIENT_A"
    )

    evidence = g[substance_id][atc_id][
        "APPARTIENT_A"
    ].setdefault("evidence", [])

    evidence.append({
        "drug_id": row["drug_id"],
        "source": row["source"],
        "url": row["url"],
        "code_atc_raw": code_atc
    })
for row in merged.to_dict("records"):

    drug_id = f"drug:{row['drug_id']}"

    g.nodes[drug_id]["enrichment"] = {
        col: row[col]
        for col in enrichment.columns
        if col not in ["registration_no", "brand_name"]
    }

for group_id, group in equivalents.groupby("group_id"):

    row = group.iloc[0]

    node_id = f"group:{group_id}"

    g.add_node(
        node_id,
        type="GroupeEquivalence",
        group_id=group_id,
        inn=row["inn"],
        strength=row["strength"],
        form_family=row["form_family"],
        group_size=int(row["group_size"]),
        differences=row["differences_dans_le_groupe"]
    )

for row in equivalents.to_dict("records"):

    drug_id = f"drug:{row['drug_id']}"

    group_id = f"group:{row['group_id']}"

    if drug_id not in g:
        raise ValueError(f"Unknown drug: {drug_id}")

    g.add_edge(
        drug_id,
        group_id,
        key="MEMBRE_DE",
        relation="MEMBRE_DE",
        inn_produit=row["inn_produit"],
        sel_produit=row["sel_produit"],
        packaging=row["packaging"],
        form=row["form"]
    )
def normalize(text):

    text = str(text).casefold()

    text = unicodedata.normalize("NFKD", text)

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    text = " ".join(text.split())

    return text

alias_index = {}

for row in aliases.to_dict("records"):

    drug_id = row["drug_id"]

    if f"drug:{drug_id}" not in g:
        raise ValueError(f"Unknown drug: {drug_id}")

    names = {
        normalize(row["alias"]),
        normalize(row["alias_normalized"])
    }

    for name in names:

        if not name:
            continue

        if name not in alias_index:
            alias_index[name] = []

        if drug_id not in alias_index[name]:
            alias_index[name].append(drug_id)

# Sort results
for name in alias_index:
    alias_index[name].sort()

# Save index inside the graph
g.graph["alias_index"] = alias_index

# Preserve original alias records
g.graph["alias_records"] = aliases.to_dict("records")


def noeud_pour_alias(g, nom):

    nom = normalize(nom)

    drug_ids = g.graph["alias_index"].get(nom, [])

    return list(drug_ids)


results = noeud_pour_alias(g, "DOLIPRANE")



def get_drug_information(g, nom):

    drug_ids = noeud_pour_alias(g, nom)

    results = []

    for drug_id in drug_ids:

        node_id = f"drug:{drug_id}"

        drug_data = dict(g.nodes[node_id])

        information = {
            "drug_id": drug_id,
            "brand_name": drug_data["brand_name"],
            "strength": drug_data["strength_raw"],
            "form": drug_data["form"],
            "substances": [],
            "laboratories": [],
            "equivalence_groups": [],
            "atc_classes": []
        }

        for neighbor in g.successors(node_id):

            node = g.nodes[neighbor]

            node_type = node["type"]

            if node_type == "Substance":

                information["substances"].append(
                    node["name"]
                )

                for atc in g.successors(neighbor):

                    if g.nodes[atc]["type"] == "ClasseATC":

                        code = g.nodes[atc]["code"]

                        if code not in information["atc_classes"]:
                            information["atc_classes"].append(code)

            elif node_type == "Laboratoire":

                information["laboratories"].append({
                    "name": node["name"],
                    "country": drug_data["lab_country"]
                })

            elif node_type == "GroupeEquivalence":

                information["equivalence_groups"].append(
                    node["group_id"]
                )

        results.append(information)

    return results

def drugs_by_country(g, country):

    results = []

    for node_id, data in g.nodes(data=True):

        if data["type"] != "Medicament":
            continue

        if normalize(data["lab_country"]) == normalize(country):

            results.append({
                "drug_id": data["drug_id"],
                "brand_name": data["brand_name"],
                "laboratory": data["lab_name"],
                "country": data["lab_country"]
            })

    return results

def compter(g):

    nodes = Counter(
        data["type"]
        for _, data in g.nodes(data=True)
    )

    edges = Counter(
        data["relation"]
        for _, _, data in g.edges(data=True)
    )

    return {
        "nodes": dict(nodes),
        "relationships": dict(edges),
        "total_nodes": g.number_of_nodes(),
        "total_edges": g.number_of_edges(),
        "alias_records": len(g.graph["alias_records"])
    }
    
statistics = compter(g)
with open("compter.json", "w", 
encoding="utf-8") as file:

        json.dump(
           statistics,
            file,
            indent=4,
            ensure_ascii=False
        )
        
def visualize_drug(g, drug_id):

    drug_node = f"drug:{drug_id}"

    if drug_node not in g:

        print("Drug not found")

        return

    selected_nodes = {drug_node}

    for neighbor in g.successors(drug_node):

        selected_nodes.add(neighbor)

        if g.nodes[neighbor]["type"] == "Substance":

            for atc in g.successors(neighbor):

                selected_nodes.add(atc)

    subgraph = g.subgraph(selected_nodes)

    colors = {
        "Medicament": "#3498db",
        "Substance": "#2ecc71",
        "Laboratoire": "#f39c12",
        "ClasseATC": "#e74c3c",
        "GroupeEquivalence": "#9b59b6"
    }

    node_colors = [
        colors[subgraph.nodes[node]["type"]]
        for node in subgraph.nodes()
    ]

    labels = {}

    for node, data in subgraph.nodes(data=True):

        labels[node] = (
            data.get("brand_name")
            or data.get("name")
            or data.get("code")
            or data.get("group_id")
            or node
        )

    edge_labels = {
        (u, v, k): data["relation"]
        for u, v, k, data in subgraph.edges(
            keys=True,
            data=True
        )
    }

    plt.figure(figsize=(14, 10))

    pos = nx.spring_layout(
        subgraph,
        seed=42,
        k=2
    )

    nx.draw(
        subgraph,
        pos,
        labels=labels,
        node_color=node_colors,
        node_size=3500,
        font_size=9,
        with_labels=True,
        arrows=True,
        arrowsize=20,
        edge_color="gray"
    )

    nx.draw_networkx_edge_labels(
        subgraph,
        pos,
        edge_labels=edge_labels,
        font_size=8
    )

    plt.title(f"Knowledge Graph - {drug_id}")

    plt.axis("off")

    plt.tight_layout()

    plt.show()

def save_graph(g, filename="knowledge_graph.json"):

    graph_data = nx.node_link_data(
        g,
        edges="edges"
    )

    with open(filename, "w", encoding="utf-8") as file:

        json.dump(
            graph_data,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("Graph saved successfully!")

save_graph(g)

def load_graph(filename="knowledge_graph.json"):

    with open(filename, "r", encoding="utf-8") as file:

        graph_data = json.load(file)

    graph = nx.node_link_graph(
        graph_data,
        edges="edges"
    )

    return graph