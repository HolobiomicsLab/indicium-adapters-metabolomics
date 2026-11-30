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


def test_score_measure_as_an_ontology_term_conforms():
    graph = _ms2()
    fragmentation_score = URIRef("http://purl.obolibrary.org/obo/MS_1002890")
    graph.add((EX["obs-rank"], MSA.scoreMeasure, fragmentation_score))
    ok, report = _conforms(graph)
    assert ok, report


def test_score_measure_as_a_literal_is_refused():
    graph = _ms2()
    graph.add((EX["obs-rank"], MSA.scoreMeasure, Literal("MS:1002890")))
    ok, _ = _conforms(graph)
    assert not ok


def test_two_score_measures_are_refused():
    graph = _ms2()
    for term in ("MS_1002890", "MS_1002891"):
        graph.add((EX["obs-rank"], MSA.scoreMeasure,
                   URIRef(f"http://purl.obolibrary.org/obo/{term}")))
    ok, _ = _conforms(graph)
    assert not ok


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


def _add_tool(graph: rdflib.Graph, tool: URIRef, *, nist_derived: bool) -> None:
    graph.add((tool, RDF.type, MSA.Tool))
    graph.add((tool, rdflib.RDFS.label, Literal("formula scorer", datatype=XSD.string)))
    graph.add((tool, MSA.actorVersion, Literal("1.0", datatype=XSD.string)))
    graph.add((tool, MSA.nistDerived, Literal(nist_derived)))
    graph.add((tool, MSA.usesSirius, Literal(False)))
    graph.add((tool, MSA.needsNetwork, Literal(False)))
    graph.add((tool, MSA.competitionTrained, Literal(False)))
    graph.add((tool, MSA.toolStatus, Literal("run")))


def _add_profiled_record(
    graph: rdflib.Graph,
    *,
    refused_flag: str | None,
    tool: URIRef | None = None,
    model: URIRef | None = None,
) -> None:
    indicium = rdflib.Namespace("https://w3id.org/indicium/")
    dataset = EX["dataset"]
    profile = EX["profile"]
    graph.add((EX["obs-rank"], indicium.of_dataset, dataset))
    graph.add((dataset, MSA.underProfile, profile))
    graph.add((profile, RDF.type, MSA.Profile))
    graph.add((profile, MSA.profileName, Literal("ms2-kaggle", datatype=XSD.string)))
    if refused_flag is not None:
        graph.add((profile, MSA.refusesFlag, Literal(refused_flag)))
    if tool is not None:
        graph.add((EX["activity-formula"], PROV.wasAssociatedWith, tool))
    if model is not None:
        graph.add((EX["activity-formula"], MSA.usesModel, model))


def _add_open_question(graph: rdflib.Graph) -> URIRef:
    question = EX["question"]
    graph.add((question, RDF.type, MSA.OpenQuestion))
    graph.add((question, MSA.questionText, Literal("Which formula?", datatype=XSD.string)))
    graph.add((question, MSA.loopRound, Literal(1, datatype=XSD.nonNegativeInteger)))
    return question


def _add_interpretation(
    graph: rdflib.Graph,
    node: URIRef,
    claim: URIRef,
    evidence: URIRef,
    *,
    level: str,
    verdict: str,
) -> None:
    graph.add((node, RDF.type, MSA.Interpretation))
    graph.add((node, MSA.evidenceLevel, Literal(level)))
    graph.add((node, MSA.verdict, Literal(verdict)))
    graph.add((node, MSA.confidenceLabel, Literal("high")))
    graph.add((node, MSA.rationale, Literal("synthetic test", datatype=XSD.string)))
    graph.add((node, MSA.aboutClaim, claim))
    graph.add((node, PROV.wasAttributedTo, EX["agent"]))
    graph.add((node, MSA.actorKind, Literal("agent")))
    graph.add((node, MSA.epistemicStatus, Literal("inferred")))
    graph.add((node, MSA.citesEvidence, evidence))


def _clone_observation(graph: rdflib.Graph, source: URIRef, target: URIRef) -> None:
    for predicate, value in graph.predicate_objects(source):
        graph.add((target, predicate, value))


def test_015_pipeline_graph_conforms_under_current_shapes():
    ok, report = _conforms(_load("msa_015_graph.ttl"))
    assert ok, report


def test_014_graph_conforms_under_015_shapes():
    ok, report = _conforms(_load("msa_014_graph.ttl"))
    assert ok, report


def test_record_from_a_nist_tool_is_refused_under_kaggle_profile():
    graph = _ms2()
    tool = EX["tool-nist"]
    _add_tool(graph, tool, nist_derived=True)
    _add_profiled_record(graph, refused_flag="nist_derived", tool=tool)
    _refused(graph, "The active profile refuses a flag used by this observation's tool or model.")


def test_record_using_a_nist_model_is_refused_under_kaggle_profile():
    graph = _ms2()
    model = EX["model-nist"]
    graph.add((model, RDF.type, MSA.Model))
    graph.add((model, MSA.modelSha256, Literal("abc123", datatype=XSD.string)))
    graph.add((model, MSA.competitionTrained, Literal(False)))
    graph.add((model, MSA.nistDerived, Literal(True)))
    _add_profiled_record(graph, refused_flag="nist_derived", model=model)
    _refused(graph, "The active profile refuses a flag used by this observation's tool or model.")


def test_same_record_conforms_under_a_profile_that_refuses_nothing():
    graph = _ms2()
    tool = EX["tool-nist"]
    _add_tool(graph, tool, nist_derived=True)
    _add_profiled_record(graph, refused_flag=None, tool=tool)
    ok, report = _conforms(graph)
    assert ok, report


def test_run_request_without_produced_record_is_refused():
    graph = _ms2()
    tool = EX["tool-requested"]
    request = EX["request"]
    _add_tool(graph, tool, nist_derived=False)
    graph.add((request, RDF.type, MSA.ToolRequest))
    graph.add((request, MSA.answersQuestion, _add_open_question(graph)))
    graph.add((request, MSA.requestsTool, tool))
    graph.add((request, MSA.requestOutcome, Literal("run")))
    _refused(graph, "A run tool request needs at least one produced observation.")


def test_skipped_request_without_reason_is_refused():
    graph = _ms2()
    tool = EX["tool-requested"]
    request = EX["request"]
    _add_tool(graph, tool, nist_derived=False)
    graph.add((request, RDF.type, MSA.ToolRequest))
    graph.add((request, MSA.answersQuestion, _add_open_question(graph)))
    graph.add((request, MSA.requestsTool, tool))
    graph.add((request, MSA.requestOutcome, Literal("skipped")))
    _refused(graph, "A skipped or profile-refused tool request needs a skip reason.")


def test_final_rank_on_a_structure_level_interpretation_is_refused():
    graph = _ms2()
    interpretation = EX["interpretation-structure"]
    _clone_observation(graph, EX["obs-rank"], EX["obs-structure"])
    graph.set((EX["obs-structure"], SEPIO["0000427"], EX["claim-structure-1"]))
    _add_interpretation(
        graph,
        interpretation,
        EX["claim-structure-1"],
        EX["obs-structure"],
        level="structure",
        verdict="plausible",
    )
    graph.add((interpretation, MSA.finalRank, _positive(1)))
    _refused(graph, "A final rank is allowed only on an overall interpretation.")


def test_confirmed_over_a_contradicted_formula_is_refused():
    graph = _ms2()
    graph.set((EX["obs-rank"], MSA.direction, Literal("disputes")))
    graph.add((EX["obs-rank"], MSA.evidenceKind, Literal("standalone")))
    formula_level = EX["interpretation-formula-level"]
    formula_overall = EX["interpretation-formula-overall"]
    structure_overall = EX["interpretation-structure-overall"]
    _clone_observation(graph, EX["obs-rank"], EX["obs-structure"])
    graph.set((EX["obs-structure"], SEPIO["0000427"], EX["claim-structure-1"]))
    _add_interpretation(
        graph,
        formula_level,
        EX["claim-formula-1"],
        EX["obs-rank"],
        level="formula",
        verdict="contradicted",
    )
    _add_interpretation(
        graph,
        formula_overall,
        EX["claim-formula-1"],
        formula_level,
        level="overall",
        verdict="contradicted",
    )
    _add_interpretation(
        graph,
        structure_overall,
        EX["claim-structure-1"],
        EX["obs-structure"],
        level="overall",
        verdict="confirmed",
    )
    _refused(graph, "A confirmed hypothesis cannot entail a currently contradicted hypothesis.")


def test_count_once_is_a_warning():
    graph = _ms2()
    duplicate = EX["obs-rank-duplicate"]
    interpretation = EX["interpretation-count-once"]
    _clone_observation(graph, EX["obs-rank"], duplicate)
    _add_interpretation(
        graph,
        interpretation,
        EX["claim-formula-1"],
        EX["obs-rank"],
        level="formula",
        verdict="plausible",
    )
    graph.add((interpretation, MSA.citesEvidence, duplicate))
    ok, report = _conforms(graph)
    assert ok, report
    assert "CountOnceShape" in report


def _interpretation_by(actor_kind: str, verdict: str) -> rdflib.Graph:
    from tests.test_ms_annotation import _valid_graph

    graph = _valid_graph()
    node = rdflib.URIRef("https://example.org/interpretation")
    graph.set((node, MSA.actorKind, Literal(actor_kind)))
    graph.set((node, MSA.verdict, Literal(verdict)))
    graph.set((node, MSA.confidenceLabel, Literal("none")))
    return graph


def test_the_pipeline_may_record_that_nothing_was_decided():
    ok, report = _conforms(_interpretation_by("tool", "undecidable"))
    assert ok, report


def test_a_tool_cannot_give_a_verdict():
    _refused(_interpretation_by("tool", "plausible"),
             "A tool-attributed interpretation can only say undecidable.")
