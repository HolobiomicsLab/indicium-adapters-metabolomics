"""Module of every msa term: community, curation or local (a draft plan, not yet reviewed by LFX).

community: the notion already exists in a community vocabulary, and msa aligns with it at
convergence; replaced_by names a swap only where the swap loses nothing (today: Analyte);
curation: the curation module msa would contribute, including our extensions of community
scales (five evidence directions where SEPIO has three);
local: our own profile (competition flags, the curation ledger, plumbing).
Concepts take the module of their scheme. In the vocabulary graph, dependencies point down: the
RDFS edges and the msa predicates a term carries never go from community to curation or local,
nor from curation to local (msa:internal, a metadata flag, is exempt). The SHACL shapes do not
follow the modules: at 0.15.0, 35 shape links point up (the Observation shape constrains
curation properties; the Model shape names msa:competitionTrained), so a cut must also split
the shapes per module.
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


# msa:internal marks a term as not for public reuse: metadata about the vocabulary file, which
# each module would drop or carry for itself at a cut, so it is not a dependency.
METADATA = {"internal"}


def _module_of(graph: rdflib.Graph, modules: dict, node: rdflib.term.Node) -> str | None:
    name = _local(node)
    if name in modules:
        return modules[name]["module"]
    scheme = graph.value(node, SKOS.inScheme)
    if scheme is not None and _local(scheme) in modules:
        return modules[_local(scheme)]["module"]
    return None


def test_msa_predicates_a_term_carries_point_down():
    graph, modules = _graph(), msa_modules()
    for name in METADATA:
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.AnnotationProperty) in graph
    upward, examined = [], 0
    for subject, predicate, _ in graph:
        name, owner = _local(predicate), _module_of(graph, modules, subject)
        if name is None or name in METADATA or owner is None:
            continue
        examined += 1
        if RANK[modules[name]["module"]] > RANK[owner]:
            upward.append((_local(subject), name))
    assert examined >= 5  # the five verdict ranks at 0.15.0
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


# Terms whose values are the concepts of a scheme (direction is typed xsd:string in the graph).
VALUE_SCHEMES = {"direction": "DirectionScheme", "AnnotationLevel": "AnnotationLevelScheme"}
SWAP_MAPPINGS = (SKOS.exactMatch, SKOS.closeMatch)


def test_replacements_keep_every_distinction():
    """replaced_by names a swap only when the swap loses nothing.

    The term must be an exact or close match of its replacement (a subclass or a related match
    is not a swap), and a term whose values come from a scheme must map each value to its own
    external term: five directions cannot collapse onto SEPIO's three.
    """
    graph, modules = _graph(), msa_modules()
    for term, scheme in VALUE_SCHEMES.items():
        assert term in modules and scheme in modules
    lossy = []
    for term, row in modules.items():
        replacement = row["replaced_by"]
        if not replacement:
            continue
        swap = {str(o) for p in SWAP_MAPPINGS for o in graph.objects(MSA[term], p)}
        if replacement not in swap:
            lossy.append((term, "not an exact or close match"))
            continue
        if term in VALUE_SCHEMES:
            values = list(graph.subjects(SKOS.inScheme, MSA[VALUE_SCHEMES[term]]))
            targets = [{str(o) for p in SWAP_MAPPINGS for o in graph.objects(v, p)} for v in values]
            one_each = all(len(t) == 1 for t in targets)
            if not one_each or len(set().union(*targets)) != len(values):
                lossy.append((term, "values do not map one to one"))
    assert lossy == []
