"""Module of every msa term: community, curation or local (a draft plan, reviewed by LFX).

community: expected to give way to an existing community term at convergence;
curation: the curation module msa would contribute;
local: our own profile (competition flags, the curation ledger, plumbing).
Concepts take the module of their scheme. Dependencies point down: a community term never
depends on a curation or local term, and a curation term never depends on a local one, so the
vocabulary can be cut along these lines without a cycle.
"""
from __future__ import annotations

import csv
from pathlib import Path

import rdflib
from rdflib.collection import Collection

from indicium_adapters_metabolomics.ms_annotation import (
    MSA,
    MsAnnotationAdapter,
    external_terms,
    msa_modules,
)

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "src/indicium_adapters_metabolomics/vocab/msa_modules.tsv"
SKOS = rdflib.Namespace("http://www.w3.org/2004/02/skos/core#")
RANK = {"community": 0, "curation": 1, "local": 2}
EDGES = (rdflib.RDFS.domain, rdflib.RDFS.range, rdflib.RDFS.subClassOf, rdflib.RDFS.subPropertyOf)
MAPPINGS = (
    SKOS.exactMatch,
    SKOS.closeMatch,
    SKOS.broadMatch,
    SKOS.relatedMatch,
    rdflib.RDFS.subClassOf,
    rdflib.RDFS.subPropertyOf,
)


def _local(term: rdflib.term.Node) -> str | None:
    text = str(term)
    return text[len(str(MSA)):] if text.startswith(str(MSA)) else None


def _graph() -> rdflib.Graph:
    return MsAnnotationAdapter().vocabulary()


def _non_concept_terms(graph: rdflib.Graph) -> set[str]:
    subjects = {_local(s) for s in graph.subjects() if _local(s)}
    concepts = {_local(c) for c in graph.subjects(rdflib.RDF.type, SKOS.Concept) if _local(c)}
    return subjects - concepts


def test_every_non_concept_msa_term_has_one_module():
    with TABLE.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    terms = [row["term"] for row in rows]
    assert terms == sorted(terms) and len(terms) == len(set(terms))
    assert set(terms) == _non_concept_terms(_graph())
    assert {row["module"] for row in rows} <= set(RANK)
    assert msa_modules() == {row["term"]: row for row in rows}


def test_concepts_take_their_scheme_module():
    graph, modules = _graph(), msa_modules()
    for concept in graph.subjects(rdflib.RDF.type, SKOS.Concept):
        assert _local(concept) not in modules
        (scheme,) = graph.objects(concept, SKOS.inScheme)
        assert _local(scheme) in modules, concept


def _targets(graph: rdflib.Graph, node: rdflib.term.Node) -> list[rdflib.term.Node]:
    union = graph.value(node, rdflib.OWL.unionOf)
    return list(Collection(graph, union)) if union is not None else [node]


def test_module_dependencies_point_down():
    graph, modules = _graph(), msa_modules()
    upward, examined = [], 0
    for term, row in modules.items():
        for relation in EDGES:
            for obj in graph.objects(MSA[term], relation):
                for target in _targets(graph, obj):
                    name = _local(target)
                    if not name:
                        continue
                    examined += 1
                    if RANK[modules[name]["module"]] > RANK[row["module"]]:
                        upward.append((term, relation.n3(graph.namespace_manager), name))
    assert examined >= 100  # 129 msa-to-msa edges at 0.15.0: the check must not go vacuous
    assert upward == []


def test_replacements_are_existing_public_mappings():
    graph, modules, known = _graph(), msa_modules(), external_terms()
    for term, row in modules.items():
        replacement = row["replaced_by"]
        if not replacement:
            continue
        assert row["module"] == "community", term
        assert known[replacement]["obsolete"] == "false", term
        mapped = {str(o) for p in MAPPINGS for o in graph.objects(MSA[term], p)}
        assert replacement in mapped, term
