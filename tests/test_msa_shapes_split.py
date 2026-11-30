"""The msa shapes in two files: SHACL-core shapes, and the hand-written SPARQL rules.

LinkML can generate the first kind; the multi-node SPARQL rules (count once, confirmed cap,
profile refusals, tool-attributed interpretations) stay hand-written, so they live in a file of
their own that a later community module can ship beside a generated core. The union must stay
the frozen 0.15.0 shapes graph, so that every data graph conforms or fails exactly as before.
"""
from __future__ import annotations

import re
from pathlib import Path

import rdflib
from rdflib.compare import isomorphic

from indicium_adapters_metabolomics.ms_annotation import MSA, MsAnnotationAdapter

ROOT = Path(__file__).resolve().parents[1]
SHAPES = ROOT / "src/indicium_adapters_metabolomics/shapes"
CORE = SHAPES / "ms_annotation.shapes.ttl"
RULES = SHAPES / "ms_annotation.rules.shapes.ttl"
FROZEN = ROOT / "tests/fixtures/ms_annotation_0.15.0.shapes.ttl"
SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")


def _parse(path: Path) -> rdflib.Graph:
    return rdflib.Graph().parse(path, format="turtle")


def test_core_file_has_no_sparql():
    assert len(list(_parse(CORE).triples((None, SH.sparql, None)))) == 0


def test_rules_file_holds_only_sparql_constraints():
    rules = _parse(RULES)
    constraints = list(rules.objects(None, SH.sparql))
    assert len(constraints) == 26
    for subject in {s for s in rules.subjects() if isinstance(s, rdflib.URIRef)}:
        assert set(rules.predicates(subject)) == {SH.sparql}, subject
    for node in constraints:
        assert (node, rdflib.RDF.type, SH.SPARQLConstraint) in rules
        assert rules.value(node, SH.message) is not None
        assert rules.value(node, SH.select) is not None


def test_union_is_the_frozen_015_shapes_graph():
    shapes = MsAnnotationAdapter().shacl_shapes()
    frozen = _parse(FROZEN)
    assert len(shapes) == len(frozen) == 1044
    assert isomorphic(shapes, frozen)


def test_every_term_a_rule_names_exists():
    vocabulary = MsAnnotationAdapter().vocabulary()
    shapes = MsAnnotationAdapter().shacl_shapes()
    for query in shapes.objects(None, SH.select):
        text = str(query)
        assert "PREFIX msa: <https://w3id.org/asb/msa#>" in text
        for name in re.findall(r"\bmsa:(\w+)", text):
            assert any(vocabulary.triples((MSA[name], None, None))), name
