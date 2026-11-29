"""Tests for the curated mass-spectrometry annotation adapter."""
from __future__ import annotations

import rdflib
from indicium import ASB_BASE, validate_graph
from indicium_adapters import DomainAdapter, SHACLProvider

from indicium_adapters_metabolomics.ms_annotation import (
    ACTOR_KINDS,
    ANNOTATION_LEVELS,
    DECISIONS,
    DIRECTIONS,
    EPISTEMIC_STATUSES,
    EVIDENCE_KINDS,
    EVIDENCE_LEVELS,
    EVIDENCE_ROLES,
    MSA,
    VERDICTS,
    MsAnnotationAdapter,
)

ASB = rdflib.Namespace(ASB_BASE)
PROV = rdflib.Namespace("http://www.w3.org/ns/prov#")
SEPIO = rdflib.Namespace("http://purl.obolibrary.org/obo/SEPIO_")
EX = rdflib.Namespace("https://example.org/")


def _valid_graph() -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.bind("asb", ASB)
    graph.bind("msa", MSA)
    graph.bind("prov", PROV)

    graph.add((EX.claim, rdflib.RDF.type, ASB.Claim))
    graph.add((EX.claim, ASB.subject, rdflib.Literal("feature-1")))
    graph.add((EX.claim, ASB.object, rdflib.Literal("2a")))
    graph.add((EX.claim, ASB.context, rdflib.Literal("run-1")))
    graph.add((EX.claim, ASB.relation, rdflib.Literal("has annotation level")))
    graph.add((EX.claim, ASB.domainQualifier, rdflib.Literal("ms_annotation_level")))
    graph.add((EX.claim, MSA.annotationId, rdflib.Literal("annotation-1")))

    graph.add((EX.observation, rdflib.RDF.type, MSA.Observation))
    graph.add((EX.observation, MSA.evidenceLevel, rdflib.Literal("signal")))
    graph.add((EX.observation, MSA.direction, rdflib.Literal("supports")))
    graph.add((EX.observation, PROV.wasGeneratedBy, EX.probe_activity))
    graph.add((EX.observation, MSA.actorKind, rdflib.Literal("tool")))
    graph.add((EX.observation, MSA.epistemicStatus, rdflib.Literal("observed")))
    graph.add((EX.observation, MSA.evidenceRole, rdflib.Literal("data")))
    graph.add((EX.observation, SEPIO["0000427"], EX.claim))

    graph.add((EX.interpretation, rdflib.RDF.type, MSA.Interpretation))
    graph.add((EX.interpretation, MSA.evidenceLevel, rdflib.Literal("signal")))
    graph.add((EX.interpretation, MSA.verdict, rdflib.Literal("confirmed")))
    graph.add((EX.interpretation, MSA.confidenceLabel, rdflib.Literal("high")))
    graph.add((EX.interpretation, MSA.rationale, rdflib.Literal("Signal is clean.")))
    graph.add((EX.interpretation, MSA.aboutClaim, EX.claim))
    graph.add((EX.interpretation, PROV.wasAttributedTo, EX.agent))
    graph.add((EX.interpretation, MSA.actorKind, rdflib.Literal("agent")))
    graph.add((EX.interpretation, MSA.epistemicStatus, rdflib.Literal("inferred")))
    graph.add((EX.interpretation, MSA.citesEvidence, EX.observation))

    graph.add((EX.decision, rdflib.RDF.type, MSA.Decision))
    graph.add((EX.decision, MSA.decision, rdflib.Literal("proceed")))
    graph.add((EX.decision, MSA.aboutClaim, EX.claim))
    graph.add((EX.decision, MSA.citesEvidence, EX.interpretation))
    graph.add((EX.decision, PROV.wasAttributedTo, EX.agent))
    return graph


def _conforms(graph: rdflib.Graph) -> tuple[bool, str]:
    return validate_graph(graph, extra_shapes=MsAnnotationAdapter().shacl_shapes())


def _copy_interpretation(
    graph: rdflib.Graph,
    node: rdflib.URIRef,
    claim: rdflib.URIRef,
    citation: rdflib.URIRef,
) -> None:
    for predicate, value in graph.predicate_objects(EX.interpretation):
        if predicate not in {MSA.aboutClaim, MSA.citesEvidence, PROV.wasRevisionOf}:
            graph.add((node, predicate, value))
    graph.add((node, MSA.aboutClaim, claim))
    graph.add((node, MSA.citesEvidence, citation))


def _add_second_claim_chain(graph: rdflib.Graph) -> None:
    for predicate, value in graph.predicate_objects(EX.claim):
        graph.add((EX.other_claim, predicate, value))
    for predicate, value in graph.predicate_objects(EX.observation):
        if predicate not in {SEPIO["0000427"], MSA.dependsOn}:
            graph.add((EX.other_observation, predicate, value))
    graph.add((EX.other_observation, SEPIO["0000427"], EX.other_claim))
    _copy_interpretation(
        graph,
        EX.other_interpretation,
        EX.other_claim,
        EX.other_observation,
    )


def test_satisfies_protocols():
    adapter = MsAnnotationAdapter()
    assert isinstance(adapter, DomainAdapter)
    assert isinstance(adapter, SHACLProvider)


def test_domain_id_and_api():
    adapter = MsAnnotationAdapter()
    assert adapter.domain_id == "ms_annotation"
    assert adapter.api_version == 1
    assert adapter.primary_domain == "metabolomics"


def test_vocabulary_constants():
    assert ANNOTATION_LEVELS == frozenset({"1", "2a", "2b", "3", "4", "5", "undecidable"})
    assert EVIDENCE_LEVELS == frozenset(
        {
            "signal", "ion", "formula", "class", "structure", "sota", "context", "analogue",
            "overall",
        }
    )
    assert VERDICTS == frozenset(
        {
            "confirmed",
            "plausible",
            "undecidable",
            "disfavoured",
            "contradicted",
            "not_computed",
        }
    )
    assert DIRECTIONS == frozenset(
        {"supports", "disputes", "disfavours", "inconclusive", "not_computed"}
    )
    assert EVIDENCE_KINDS == frozenset({"standalone", "comparative"})
    assert EVIDENCE_ROLES == frozenset({"data", "prior"})
    assert ACTOR_KINDS == frozenset({"human", "agent", "tool", "unknown"})
    assert EPISTEMIC_STATUSES == frozenset({"observed", "inferred", "proposed", "asserted"})
    assert DECISIONS == frozenset(
        {"proceed", "next_candidate", "stop_confirmed", "stop_undecidable", "stop_contradicted"}
    )
    assert MsAnnotationAdapter.qualifiers == frozenset(
        {
            "has_molecular_formula",
            "has_ion_form",
            "ms_annotation_level",
            "shares_partial_structure_with",
        }
    )


def test_qualifiers_disjoint_from_sibling_adapters():
    from indicium_adapters_metabolomics import EMIAdapter, MetaboKGAdapter, MetabolomicsAdapter

    for sibling in (MetabolomicsAdapter(), MetaboKGAdapter(), EMIAdapter()):
        assert not (MsAnnotationAdapter.qualifiers & sibling.qualifiers), sibling.domain_id


def test_composes_with_sibling_adapters():
    from indicium_adapters import compose_adapters

    from indicium_adapters_metabolomics import EMIAdapter, MetaboKGAdapter, MetabolomicsAdapter

    composite = compose_adapters(
        [MetabolomicsAdapter(), MetaboKGAdapter(), EMIAdapter(), MsAnnotationAdapter()]
    )
    assert composite.domain_id == "metabolomics+metabokg+emi+ms_annotation"
    assert {"identifies", "has_chemical_class", "ms_annotation_level"} <= composite.qualifiers


def test_enrich_annotation_level_valid_and_invalid():
    valid = MsAnnotationAdapter().enrich_claim(
        {"qualifier": "ms_annotation_level", "object": "2a", "ontology_terms": {}}
    )
    invalid = MsAnnotationAdapter().enrich_claim(
        {"qualifier": "ms_annotation_level", "object": "level_9", "ontology_terms": {}}
    )
    assert valid["enum_valid"] is True
    assert invalid["enum_valid"] is False


def test_shapes_accept_minimal_valid_graph():
    conforms, report = _conforms(_valid_graph())
    assert conforms, report


def test_shapes_accept_several_measurements_per_observation():
    graph = _valid_graph()
    for name in ("signal_to_noise", "blank_ratio"):
        graph.add(
            (
                EX.observation,
                MSA.measurement,
                rdflib.Literal(f'{{"name": "{name}"}}', datatype=rdflib.RDF.JSON),
            )
        )
    conforms, report = _conforms(graph)
    assert conforms, report


def test_observation_role_and_basis_shapes():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.evidenceRole, rdflib.Literal("guess")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph = _valid_graph()
    graph.remove((EX.observation, MSA.evidenceRole, None))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph = _valid_graph()
    graph.add((EX.observation, MSA.evidenceRole, rdflib.Literal("prior")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph = _valid_graph()
    conforms, report = _conforms(graph)
    assert conforms, report

    graph.add((EX.observation, MSA.evidenceBasis, rdflib.Literal("sirius-fingerprint")))
    conforms, report = _conforms(graph)
    assert conforms, report

    graph.add((EX.observation, MSA.evidenceBasis, rdflib.Literal("lotus")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph = _valid_graph()
    graph.add((EX.observation, MSA.evidenceBasis, rdflib.Literal("SIRIUS fingerprint")))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_compatible_structure_pattern():
    graph = _valid_graph()
    graph.set((EX.interpretation, MSA.evidenceLevel, rdflib.Literal("structure")))
    graph.add((EX.interpretation, MSA.compatibleStructure, rdflib.Literal("ABCDEFGHIJKLMN")))
    graph.add((EX.interpretation, MSA.compatibleStructure, rdflib.Literal("NOPQRSTUVWXYZA")))
    conforms, report = _conforms(graph)
    assert conforms, report

    graph.set((EX.interpretation, MSA.compatibleStructure, rdflib.Literal("not-an-inchikey")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.set((EX.interpretation, MSA.compatibleStructure, rdflib.Literal("ABCDEFGHIJKLMN")))
    graph.set((EX.interpretation, MSA.evidenceLevel, rdflib.Literal("ion")))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_leave_measurement_status_value_semantics_to_python_model():
    graph = _valid_graph()
    for payload in (
        '{"name":"signal_to_noise","status":"computed","value":null}',
        '{"name":"blank_ratio","status":"not_observed","value":42}',
    ):
        graph.add(
            (
                EX.observation,
                MSA.measurement,
                rdflib.Literal(payload, datatype=rdflib.RDF.JSON),
            )
        )
    conforms, report = _conforms(graph)
    assert conforms, report


def test_shapes_reject_observation_without_exactly_one_claim():
    graph = _valid_graph()
    graph.remove((EX.observation, SEPIO["0000427"], EX.claim))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.add((EX.observation, SEPIO["0000427"], EX.claim))
    graph.add((EX.observation, SEPIO["0000427"], EX.other_claim))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_observation_link_to_non_claim():
    graph = _valid_graph()
    graph.set((EX.observation, SEPIO["0000427"], EX.not_a_claim))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_dangling_observation_dependency():
    graph = _valid_graph()
    graph.add((EX.observation, MSA.dependsOn, EX.missing_observation))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph = _valid_graph()
    graph.add((EX.observation, MSA.dependsOn, EX.interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_self_revision():
    graph = _valid_graph()
    graph.add((EX.interpretation, PROV.wasRevisionOf, EX.interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_dangling_revision():
    graph = _valid_graph()
    graph.add((EX.interpretation, PROV.wasRevisionOf, EX.missing_interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_cross_claim_revision():
    graph = _valid_graph()
    _add_second_claim_chain(graph)
    graph.add((EX.interpretation, PROV.wasRevisionOf, EX.other_interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_accept_same_claim_revision():
    graph = _valid_graph()
    _copy_interpretation(graph, EX.previous_interpretation, EX.claim, EX.observation)
    graph.add((EX.interpretation, PROV.wasRevisionOf, EX.previous_interpretation))
    conforms, report = _conforms(graph)
    assert conforms, report


def test_shapes_reject_cross_claim_observation_citation():
    graph = _valid_graph()
    _add_second_claim_chain(graph)
    graph.set((EX.interpretation, MSA.citesEvidence, EX.other_observation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_cross_claim_interpretation_citation():
    graph = _valid_graph()
    _add_second_claim_chain(graph)
    graph.set((EX.interpretation, MSA.citesEvidence, EX.other_interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_decision_without_claim():
    graph = _valid_graph()
    graph.remove((EX.decision, MSA.aboutClaim, None))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_cross_claim_decision_citation():
    graph = _valid_graph()
    _add_second_claim_chain(graph)
    graph.set((EX.decision, MSA.citesEvidence, EX.other_interpretation))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_interpretation_without_evidence():
    graph = _valid_graph()
    graph.remove((EX.interpretation, MSA.citesEvidence, None))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_dangling_citation():
    graph = _valid_graph()
    graph.set((EX.interpretation, MSA.citesEvidence, EX.missing_evidence))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_not_computed_without_reason():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.direction, rdflib.Literal("not_computed")))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_agent_observation():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.actorKind, rdflib.Literal("agent")))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_shapes_reject_bad_annotation_level():
    graph = _valid_graph()
    graph.set((EX.claim, ASB.object, rdflib.Literal("level_9")))
    conforms, _ = _conforms(graph)
    assert not conforms


def test_disfavoured_verdict_and_disfavours_direction_validate():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.direction, rdflib.Literal("disfavours")))
    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("comparative", datatype=rdflib.XSD.string),
        )
    )
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("disfavoured")))
    conforms, report = _conforms(graph)
    assert conforms, report


def test_disputes_requires_standalone_kind():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.direction, rdflib.Literal("disputes")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("comparative", datatype=rdflib.XSD.string),
        )
    )
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.set(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("standalone", datatype=rdflib.XSD.string),
        )
    )
    conforms, report = _conforms(graph)
    assert conforms, report


def test_disfavours_requires_comparative_kind():
    graph = _valid_graph()
    graph.set((EX.observation, MSA.direction, rdflib.Literal("disfavours")))
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("standalone", datatype=rdflib.XSD.string),
        )
    )
    conforms, _ = _conforms(graph)
    assert not conforms

    graph.set(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("comparative", datatype=rdflib.XSD.string),
        )
    )
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("disfavoured")))
    conforms, report = _conforms(graph)
    assert conforms, report


def test_contradicted_needs_a_cited_disputing_observation():
    graph = _valid_graph()
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("contradicted")))
    conforms, report = _conforms(graph)
    assert not conforms
    assert "cited observation with direction disputes" in report

    graph.set((EX.observation, MSA.direction, rdflib.Literal("disputes")))
    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("standalone", datatype=rdflib.XSD.string),
        )
    )
    conforms, report = _conforms(graph)
    assert conforms, report


def test_disfavoured_needs_a_cited_disfavouring_or_disputing_observation():
    graph = _valid_graph()
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("disfavoured")))
    conforms, report = _conforms(graph)
    assert not conforms
    assert "cited observation with direction disfavours or disputes" in report

    graph.set((EX.observation, MSA.direction, rdflib.Literal("disfavours")))
    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("comparative", datatype=rdflib.XSD.string),
        )
    )
    conforms, report = _conforms(graph)
    assert conforms, report


def test_overall_contradicted_needs_a_contradicted_level_interpretation():
    graph = _valid_graph()
    _copy_interpretation(
        graph,
        EX.overall_interpretation,
        EX.claim,
        EX.interpretation,
    )
    graph.set((EX.overall_interpretation, MSA.evidenceLevel, rdflib.Literal("overall")))
    graph.set((EX.overall_interpretation, MSA.verdict, rdflib.Literal("contradicted")))
    conforms, report = _conforms(graph)
    assert not conforms
    assert "cited contradicted level interpretation" in report

    graph.set((EX.observation, MSA.direction, rdflib.Literal("disputes")))
    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("standalone", datatype=rdflib.XSD.string),
        )
    )
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("contradicted")))
    conforms, report = _conforms(graph)
    assert conforms, report


def test_overall_disfavoured_needs_a_disfavoured_or_contradicted_level_interpretation():
    graph = _valid_graph()
    _copy_interpretation(
        graph,
        EX.overall_interpretation,
        EX.claim,
        EX.interpretation,
    )
    graph.set((EX.overall_interpretation, MSA.evidenceLevel, rdflib.Literal("overall")))
    graph.set((EX.overall_interpretation, MSA.verdict, rdflib.Literal("disfavoured")))
    conforms, report = _conforms(graph)
    assert not conforms
    assert "cited disfavoured or contradicted level interpretation" in report

    graph.set((EX.observation, MSA.direction, rdflib.Literal("disfavours")))
    graph.add(
        (
            EX.observation,
            MSA.evidenceKind,
            rdflib.Literal("comparative", datatype=rdflib.XSD.string),
        )
    )
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal("disfavoured")))
    conforms, report = _conforms(graph)
    assert conforms, report


def test_graph_without_evidence_kind_still_validates():
    graph = _valid_graph()
    assert not list(graph.objects(None, MSA.evidenceKind))
    conforms, report = _conforms(graph)
    assert conforms, report


# --------------------------------------------------------------------------- #
# Analogue claims: "the query shares this partial structure with neighbour N"
# --------------------------------------------------------------------------- #
from indicium_adapters_metabolomics.ms_annotation import ANALOGUE_UTILITIES  # noqa: E402


def _analogue_graph(core: rdflib.URIRef | None = EX.core) -> rdflib.Graph:
    graph = _valid_graph()
    graph.remove((EX.claim, ASB.domainQualifier, None))
    graph.remove((EX.claim, ASB.object, None))
    graph.add((EX.claim, ASB.domainQualifier, rdflib.Literal("shares_partial_structure_with")))
    graph.add((EX.claim, ASB.object, rdflib.Literal("IKLDVZQZPWYTCX-UHFFFAOYSA-N")))
    graph.add((EX.claim, MSA.neighbour, rdflib.Literal("IKLDVZQZPWYTCX-UHFFFAOYSA-N")))
    graph.add((EX.claim, MSA.neighbourSpectrum, rdflib.Literal("spectrum-7")))
    if core is not None:
        _add_core(graph, core)
    return graph


def _add_core(graph: rdflib.Graph, core: rdflib.URIRef, revises=None) -> None:
    graph.add((core, rdflib.RDF.type, MSA.PartialStructure))
    graph.add((core, MSA.coreSmiles, rdflib.Literal("*c1ccccc1")))
    graph.add((core, MSA.coreFormula, rdflib.Literal("C6H5")))
    graph.add((core, MSA.neighbour, rdflib.Literal("IKLDVZQZPWYTCX-UHFFFAOYSA-N")))
    graph.add((core, MSA.openPosition, rdflib.Literal(3)))
    graph.add((EX.claim, MSA.partialStructure, core))
    if revises is not None:
        graph.add((core, PROV.wasRevisionOf, revises))


def _set_overall(graph: rdflib.Graph, verdict: str, utility: str) -> None:
    graph.set((EX.interpretation, MSA.evidenceLevel, rdflib.Literal("overall")))
    graph.set((EX.interpretation, MSA.verdict, rdflib.Literal(verdict)))
    graph.add((EX.interpretation, MSA.analogueUtility, rdflib.Literal(utility)))
    if verdict == "contradicted":
        graph.set((EX.observation, MSA.direction, rdflib.Literal("disputes")))
        graph.set((EX.observation, MSA.evidenceKind, rdflib.Literal("standalone")))


def test_analogue_vocabulary_constants():
    assert "analogue" in EVIDENCE_LEVELS
    assert ANALOGUE_UTILITIES == frozenset(
        {"useful_analogue", "family_hint", "to_review", "insufficient_evidence"}
    )
    assert "shares_partial_structure_with" in MsAnnotationAdapter.qualifiers


def test_partial_structure_claim_validates():
    ok, report = _conforms(_analogue_graph())
    assert ok, report


def test_partial_structure_needs_core_smiles():
    graph = _analogue_graph()
    graph.remove((EX.core, MSA.coreSmiles, None))
    ok, _ = _conforms(graph)
    assert not ok


def test_analogue_utility_values():
    graph = _analogue_graph()
    _set_overall(graph, "plausible", "very_useful")
    ok, _ = _conforms(graph)
    assert not ok


def test_analogue_utility_must_match_verdict():
    allowed = {
        ("plausible", "useful_analogue"),
        ("confirmed", "family_hint"),
        ("undecidable", "to_review"),
        ("undecidable", "insufficient_evidence"),
        ("not_computed", "insufficient_evidence"),
    }
    refused = {
        ("plausible", "to_review"),
        ("undecidable", "useful_analogue"),
        ("not_computed", "family_hint"),
        ("plausible", "insufficient_evidence"),
    }
    for verdict, utility in allowed:
        graph = _analogue_graph()
        _set_overall(graph, verdict, utility)
        ok, report = _conforms(graph)
        assert ok, (verdict, utility, report)
    for verdict, utility in refused:
        graph = _analogue_graph()
        _set_overall(graph, verdict, utility)
        ok, _ = _conforms(graph)
        assert not ok, (verdict, utility)


def test_terminal_analogue_claim_needs_one_current_core():
    graph = _analogue_graph(core=None)
    graph.set((EX.decision, MSA.decision, rdflib.Literal("stop_undecidable")))
    ok, _ = _conforms(graph)
    assert not ok
    _add_core(graph, EX.core)
    ok, report = _conforms(graph)
    assert ok, report
    _add_core(graph, EX.core2)
    ok, _ = _conforms(graph)
    assert not ok
    graph.add((EX.core2, PROV.wasRevisionOf, EX.core))
    ok, report = _conforms(graph)
    assert ok, report


def test_analogue_shapes_match_typed_string_qualifier():
    graph = _analogue_graph(core=None)
    graph.remove((EX.claim, ASB.domainQualifier, None))
    graph.add((EX.claim, ASB.domainQualifier, rdflib.Literal(
        "shares_partial_structure_with", datatype=rdflib.XSD.string
    )))
    graph.set((EX.decision, MSA.decision, rdflib.Literal("stop_undecidable")))
    ok, _ = _conforms(graph)
    assert not ok
    graph.remove((EX.claim, MSA.neighbour, None))
    _add_core(graph, EX.core)
    ok, _ = _conforms(graph)
    assert not ok  # neighbour is required on analogue claims


def test_terminal_analogue_claim_needs_a_current_not_a_self_revised_core():
    graph = _analogue_graph(core=None)
    graph.set((EX.decision, MSA.decision, rdflib.Literal("stop_confirmed")))
    _add_core(graph, EX.core, revises=EX.core)
    ok, _ = _conforms(graph)
    assert not ok


def test_overall_interpretation_of_analogue_claim_needs_utility():
    graph = _analogue_graph()
    graph.set((EX.interpretation, MSA.evidenceLevel, rdflib.Literal("overall")))
    ok, _ = _conforms(graph)
    assert not ok
    graph.add((EX.interpretation, MSA.analogueUtility, rdflib.Literal("family_hint")))
    ok, report = _conforms(graph)
    assert ok, report
