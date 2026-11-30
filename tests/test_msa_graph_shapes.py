"""Shapes of the msa 0.15 annotation graph: analyte, hypotheses, links, score statements."""
from __future__ import annotations

from pathlib import Path

import rdflib
from indicium import ASB_BASE, validate_graph
from rdflib import Literal, URIRef
from rdflib.namespace import RDF, XSD

from indicium_adapters_metabolomics.ms_annotation import MSA, MsAnnotationAdapter

FIXTURES = Path(__file__).parent / "fixtures"
ASB = rdflib.Namespace(ASB_BASE)
PROV = rdflib.Namespace("http://www.w3.org/ns/prov#")
SEPIO = rdflib.Namespace("http://purl.obolibrary.org/obo/SEPIO_")
EX = rdflib.Namespace("https://example.org/ms2/")
ANALYTE = URIRef("urn:metabopipe:ms2:molecule:mol-7")
OTHER_ANALYTE = URIRef("urn:metabopipe:ms2:molecule:mol-8")


def _load(name: str) -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.parse(FIXTURES / name, format="turtle")
    return graph


def _ms2() -> rdflib.Graph:
    return _load("msa_015_ms2_example.ttl")


def _conforms(graph: rdflib.Graph) -> tuple[bool, str]:
    return validate_graph(graph, extra_shapes=MsAnnotationAdapter().shacl_shapes())


def _refused(graph: rdflib.Graph, message: str) -> None:
    ok, report = _conforms(graph)
    assert not ok
    assert message in report, report


def _positive(value: int) -> Literal:
    return Literal(value, datatype=XSD.positiveInteger)


def _add_other_analyte_formula(graph: rdflib.Graph) -> URIRef:
    """A formula hypothesis of a second analyte, valid on its own."""
    claim = EX["claim-formula-other"]
    graph.add((OTHER_ANALYTE, RDF.type, MSA.Analyte))
    for predicate, value in graph.predicate_objects(EX["claim-formula-1"]):
        if predicate not in (MSA.aboutAnalyte, MSA.annotationId, ASB.subject):
            graph.add((claim, predicate, value))
    graph.add((claim, MSA.aboutAnalyte, OTHER_ANALYTE))
    graph.add((claim, MSA.annotationId, Literal("ann-mol-8-formula-C10H12O", datatype=XSD.string)))
    graph.add((claim, ASB.subject, Literal(str(OTHER_ANALYTE), datatype=XSD.string)))
    return claim


def test_ms2_example_conforms():
    ok, report = _conforms(_ms2())
    assert ok, report


def test_lcms_example_conforms():
    ok, report = _conforms(_load("msa_015_lcms_example.ttl"))
    assert ok, report


def test_the_other_analyte_helper_alone_conforms():
    graph = _ms2()
    _add_other_analyte_formula(graph)
    ok, report = _conforms(graph)
    assert ok, report


def test_probability_without_calibration_is_refused():
    graph = _ms2()
    graph.remove((EX["obs-prob"], MSA.calibratedBy, None))
    _refused(graph, "A probability needs its calibration and an in-domain flag.")


def test_probability_without_in_domain_is_refused():
    graph = _ms2()
    graph.remove((EX["obs-prob"], MSA.inDomain, None))
    _refused(graph, "A probability needs its calibration and an in-domain flag.")


def test_probability_above_one_is_refused():
    graph = _ms2()
    graph.set((EX["obs-prob"], MSA.probability, Literal("1.2", datatype=XSD.decimal)))
    ok, _ = _conforms(graph)
    assert not ok


def test_rank_without_candidate_set_is_refused():
    graph = _ms2()
    graph.remove((EX["obs-rank"], MSA.candidateSet, None))
    _refused(graph, "A rank needs the candidate set it refers to and the size of that set.")


def test_rank_above_set_size_is_refused():
    graph = _ms2()
    graph.set((EX["obs-rank"], MSA.scoreRank, _positive(61)))
    _refused(graph, "A rank cannot exceed the size of its candidate set.")


def test_observation_with_claim_and_analyte_is_refused():
    graph = _ms2()
    graph.add((EX["obs-rank"], MSA.aboutAnalyte, ANALYTE))
    ok, _ = _conforms(graph)
    assert not ok


def test_observation_with_neither_is_refused():
    graph = _ms2()
    graph.remove((EX["obs-rank"], SEPIO["0000427"], None))
    ok, _ = _conforms(graph)
    assert not ok


def test_entails_across_analytes_is_refused():
    graph = _ms2()
    other = _add_other_analyte_formula(graph)
    graph.add((EX["claim-structure-1"], MSA.entails, other))
    _refused(graph, "An entailment joins two hypotheses of one analyte.")


def test_entails_from_a_formula_to_a_structure_is_refused():
    graph = _ms2()
    graph.add((EX["claim-formula-2"], MSA.entails, EX["claim-structure-1"]))
    _refused(graph, "An entailment goes from a structure to a formula or a class")


def test_read_under_a_formula_claim_is_refused():
    graph = _ms2()
    graph.set((EX["obs-rank"], MSA.readUnder, EX["claim-formula-2"]))
    _refused(graph, "A statement is read under an ion-form hypothesis of its own analyte.")


def test_ion_claim_without_signal_is_refused():
    graph = _ms2()
    graph.remove((EX["claim-ion"], MSA.aboutIonSignal, None))
    _refused(graph, "An ion-form hypothesis of an analyte names exactly one ion signal")


def test_ion_claim_with_a_signal_of_another_analyte_is_refused():
    graph = _ms2()
    graph.add((OTHER_ANALYTE, RDF.type, MSA.Analyte))
    signal = URIRef(f"{OTHER_ANALYTE}#ion-M-H-pos")
    graph.add((signal, RDF.type, MSA.IonSignal))
    graph.add((signal, MSA.ionSignalOf, OTHER_ANALYTE))
    graph.add((signal, MSA.signalMz, Literal("149.096091", datatype=XSD.decimal)))
    graph.set((EX["claim-ion"], MSA.aboutIonSignal, signal))
    _refused(graph, "An ion-form hypothesis of an analyte names exactly one ion signal")


def test_unknown_acquisition_level_is_refused():
    graph = _ms2()
    graph.set((EX["obs-rank"], MSA.acquisitionLevel, Literal("nmr")))
    ok, _ = _conforms(graph)
    assert not ok


def test_depends_on_across_analytes_is_refused():
    graph = _ms2()
    other = _add_other_analyte_formula(graph)
    observation = EX["obs-other"]
    for predicate, value in graph.predicate_objects(EX["obs-mass"]):
        if predicate not in (SEPIO["0000427"], MSA.dependsOn):
            graph.add((observation, predicate, value))
    graph.add((observation, SEPIO["0000427"], other))
    ok, report = _conforms(graph)
    assert ok, report
    graph.add((observation, MSA.dependsOn, EX["obs-rank"]))
    _refused(graph, "A dependence joins records of one analyte.")


def test_ion_signal_without_mz_is_refused():
    graph = _ms2()
    graph.remove((URIRef(f"{ANALYTE}#ion-M-H-pos"), MSA.signalMz, None))
    ok, _ = _conforms(graph)
    assert not ok


def test_claim_about_something_that_is_not_an_analyte_is_refused():
    graph = _ms2()
    graph.remove((ANALYTE, RDF.type, MSA.Analyte))
    ok, _ = _conforms(graph)
    assert not ok
