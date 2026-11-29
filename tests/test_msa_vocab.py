"""Offline contract tests for the bundled MSA application ontology."""
from __future__ import annotations

import csv
from pathlib import Path

import rdflib
from rdflib.collection import Collection

from indicium_adapters_metabolomics.ms_annotation import MSA, MsAnnotationAdapter, external_terms

ROOT = Path(__file__).resolve().parents[1]
VOCAB = ROOT / "src/indicium_adapters_metabolomics/vocab/msa.ttl"
TERMS = ROOT / "src/indicium_adapters_metabolomics/vocab/external_terms.tsv"
ONTOLOGY = rdflib.URIRef("https://w3id.org/asb/msa")
SKOS = rdflib.Namespace("http://www.w3.org/2004/02/skos/core#")
SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")

MAPPING_PREDICATES = {
    SKOS.exactMatch,
    SKOS.closeMatch,
    SKOS.broadMatch,
    SKOS.relatedMatch,
    rdflib.RDFS.subClassOf,
    rdflib.RDFS.subPropertyOf,
}
STRUCTURAL_NAMESPACES = (
    str(rdflib.RDF),
    str(rdflib.RDFS),
    str(rdflib.OWL),
    str(rdflib.XSD),
    str(SH),
)


def _msa_terms(graph: rdflib.Graph) -> set[rdflib.URIRef]:
    return {
        term
        for triple in graph
        for term in triple
        if isinstance(term, rdflib.URIRef) and str(term).startswith(str(MSA))
    }


def _list_values(graph: rdflib.Graph, head: rdflib.term.Node) -> set[str]:
    return {str(value) for value in Collection(graph, head)}


def test_vocabulary_parses_and_declares_the_ontology():
    graph = MsAnnotationAdapter().vocabulary()
    assert len(graph) > 0
    assert (ONTOLOGY, rdflib.RDF.type, rdflib.OWL.Ontology) in graph
    assert graph.value(ONTOLOGY, rdflib.OWL.versionInfo) == rdflib.Literal("0.14.0")
    assert graph.value(ONTOLOGY, rdflib.OWL.versionIRI) == rdflib.URIRef(
        "https://w3id.org/asb/msa/0.14.0"
    )
    assert not list(graph.objects(ONTOLOGY, rdflib.OWL.imports))
    required = {
        "AnnotationHypothesis",
        "Observation",
        "VerificationProbe",
        "Interpretation",
        "Verdict",
        "Decision",
        "CompatibleStructureSet",
        "CurationInstrument",
        "MeasurementNode",
        "AnnotationLevel",
        "ecoClass",
        "hasMeasurement",
        "measurementName",
        "measurementStatus",
        "measurementReason",
        "quantityTerm",
        "annotationLevel",
        "curatedWith",
        "instrumentModel",
        "skillSha256",
        "toolPoolSha256",
        "verificationCategory",
        "probeOutcome",
        "vacuous",
        "hasCompatibleStructureSet",
        "memberStructure",
    }
    assert all(any(graph.triples((MSA[name], None, None))) for name in required)


def test_every_msa_term_is_labelled_defined_and_mapped():
    graph = MsAnnotationAdapter().vocabulary()
    missing: dict[str, list[str]] = {}
    for term in sorted(_msa_terms(graph), key=str):
        absent = []
        if graph.value(term, rdflib.RDFS.label) is None:
            absent.append("rdfs:label")
        if graph.value(term, SKOS.definition) is None:
            absent.append("skos:definition")
        aligned = any(graph.objects(term, predicate) for predicate in MAPPING_PREDICATES)
        application_value = (
            (term, rdflib.RDF.type, SKOS.Concept) in graph
            and graph.value(term, SKOS.inScheme) is not None
        )
        application_scheme = (term, rdflib.RDF.type, SKOS.ConceptScheme) in graph
        internal = graph.value(term, MSA.internal) == rdflib.Literal(True)
        if not (aligned or application_value or application_scheme or internal):
            absent.append("alignment or msa:internal")
        if absent:
            missing[str(term)] = absent
    assert not missing


def test_every_literal_the_shapes_allow_has_a_concept():
    vocabulary = MsAnnotationAdapter().vocabulary()
    shapes = MsAnnotationAdapter().shacl_shapes()
    schemes = {
        MSA.evidenceLevel: MSA.EvidenceLevelScheme,
        MSA.direction: MSA.DirectionScheme,
        MSA.evidenceKind: MSA.EvidenceKindScheme,
        MSA.evidenceRole: MSA.EvidenceRoleScheme,
        MSA.actorKind: MSA.ActorKindScheme,
        MSA.epistemicStatus: MSA.EpistemicStatusScheme,
        MSA.probeStrength: MSA.ProbeStrengthScheme,
        MSA.verdict: MSA.VerdictScheme,
        MSA.confidenceLabel: MSA.ConfidenceScheme,
        MSA.decision: MSA.DecisionScheme,
        MSA.analogueUtility: MSA.AnalogueUtilityScheme,
    }
    missing = []
    for property_shape, prop in shapes.subject_objects(SH.path):
        if prop not in schemes:
            continue
        candidates = {property_shape, *shapes.transitive_objects(property_shape, None)}
        for candidate in candidates:
            for head in shapes.objects(candidate, SH["in"]):
                for notation in _list_values(shapes, head):
                    concepts = set(vocabulary.subjects(SKOS.notation, rdflib.Literal(notation)))
                    declared = any(
                        (concept, SKOS.inScheme, schemes[prop]) in vocabulary
                        for concept in concepts
                    )
                    if not declared:
                        missing.append((str(prop), notation))
    assert not missing


def test_verdict_scheme_is_ordered():
    graph = MsAnnotationAdapter().vocabulary()
    expected = {
        "confirmed": 5,
        "plausible": 4,
        "undecidable": 3,
        "disfavoured": 2,
        "contradicted": 1,
    }
    for notation, rank in expected.items():
        concept = next(
            concept
            for concept in graph.subjects(SKOS.notation, rdflib.Literal(notation))
            if (concept, SKOS.inScheme, MSA.VerdictScheme) in graph
        )
        assert graph.value(concept, MSA.rank) == rdflib.Literal(rank)
    not_computed = next(
        concept
        for concept in graph.subjects(SKOS.notation, rdflib.Literal("not_computed"))
        if (concept, SKOS.inScheme, MSA.VerdictScheme) in graph
    )
    assert graph.value(not_computed, MSA.rank) is None


def test_direction_concepts_map_to_sepio_and_sio():
    graph = MsAnnotationAdapter().vocabulary()
    sepio = rdflib.Namespace("http://purl.obolibrary.org/obo/SEPIO_")
    sio = rdflib.Namespace("http://semanticscience.org/resource/SIO_")
    expected = {
        "supports": (SKOS.exactMatch, sepio["0000403"], sio["000206"]),
        "disputes": (SKOS.broadMatch, sepio["0000404"], sio["000774"]),
        "disfavours": (SKOS.broadMatch, sepio["0000404"], sio["000207"]),
        "inconclusive": (SKOS.exactMatch, sepio["0000405"], None),
    }
    for notation, (predicate, sepio_term, sio_term) in expected.items():
        concept = next(
            concept
            for concept in graph.subjects(SKOS.notation, rdflib.Literal(notation))
            if (concept, SKOS.inScheme, MSA.DirectionScheme) in graph
        )
        assert (concept, predicate, sepio_term) in graph
        if sio_term is not None:
            assert (concept, SKOS.relatedMatch, sio_term) in graph


def test_external_iris_are_known_and_live():
    known = external_terms()
    graph = MsAnnotationAdapter().vocabulary() + MsAnnotationAdapter().shacl_shapes()
    # The ontology's own IRI and version IRI are the only non-msa# IRIs it may mint.
    own_iris = {"https://w3id.org/asb/msa", "https://w3id.org/asb/msa/0.14.0"}
    unknown = {
        str(term)
        for triple in graph
        for term in triple
        if isinstance(term, rdflib.URIRef)
        and not str(term).startswith((str(MSA), *STRUCTURAL_NAMESPACES))
        and str(term) not in known
        and str(term) not in own_iris
    }
    assert not unknown
    assert all(row["obsolete"] == "false" for row in known.values())


def test_external_term_table_is_well_formed():
    expected_columns = {
        "iri",
        "ontology",
        "kind",
        "label",
        "definition",
        "ontology_version",
        "obsolete",
        "replaced_by",
        "checked",
    }
    with TERMS.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = list(reader)
    assert set(reader.fieldnames or ()) == expected_columns
    iris = [row["iri"] for row in rows]
    assert len(iris) == len(set(iris))
    assert all(row["checked"] for row in rows)
    assert external_terms() == {row["iri"]: row for row in rows}


LEDGER_CLASSES = ("TruthKeyEntry",)
LEDGER_DATATYPE_PROPERTIES = {
    "isTrueCandidate": rdflib.XSD.boolean,
    "passesTruthCriteria": rdflib.XSD.boolean,
    "decoyRule": rdflib.XSD.string,
    "evaluationSet": rdflib.XSD.string,
    "expertVerdict": rdflib.XSD.string,
    "querySmiles": rdflib.XSD.string,
    "queryInChIKey": rdflib.XSD.string,
    "inchikeyFirstBlock": rdflib.XSD.string,
    "murckoScaffold": rdflib.XSD.string,
    "derivedFormula": rdflib.XSD.string,
    "truthCsiRank": rdflib.XSD.integer,
}
LEDGER_ROLES = {
    "roleDossier": "dossier",
    "roleKey": "key",
    "roleDerived": "derived",
    "roleVocabulary": "vocabulary",
}


def test_ledger_terms_present():
    graph = MsAnnotationAdapter().vocabulary()
    for name in LEDGER_CLASSES:
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.Class) in graph, name
    for name, datatype in LEDGER_DATATYPE_PROPERTIES.items():
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.DatatypeProperty) in graph, name
        assert graph.value(MSA[name], rdflib.RDFS.range) == datatype, name
    report = MSA.validationReport
    assert (report, rdflib.RDF.type, rdflib.OWL.ObjectProperty) in graph
    assert graph.value(report, rdflib.RDFS.range) == SH.ValidationReport
    assert graph.value(report, MSA.internal) == rdflib.Literal(True)
    scheme = MSA.LedgerGraphRoleScheme
    assert (scheme, rdflib.RDF.type, SKOS.ConceptScheme) in graph
    members = set(graph.subjects(SKOS.inScheme, scheme))
    assert members == {MSA[name] for name in LEDGER_ROLES}
    for name, notation in LEDGER_ROLES.items():
        assert graph.value(MSA[name], SKOS.notation) == rdflib.Literal(notation), name
    for name in (*LEDGER_CLASSES, *LEDGER_DATATYPE_PROPERTIES, "validationReport"):
        assert graph.value(MSA[name], rdflib.RDFS.label) is not None, name
        assert graph.value(MSA[name], SKOS.definition) is not None, name


LOOP_DATATYPE_PROPERTIES = {
    "loopRound": rdflib.XSD.nonNegativeInteger,
    "committedRank": rdflib.XSD.positiveInteger,
    "questionText": rdflib.XSD.string,
    "requestsProbe": rdflib.XSD.string,
}


def test_loop_terms_present():
    graph = MsAnnotationAdapter().vocabulary()
    assert (MSA.OpenQuestion, rdflib.RDF.type, rdflib.OWL.Class) in graph
    for name, datatype in LOOP_DATATYPE_PROPERTIES.items():
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.DatatypeProperty) in graph, name
        assert graph.value(MSA[name], rdflib.RDFS.range) == datatype, name
    assert (MSA.resolvedBy, rdflib.RDF.type, rdflib.OWL.ObjectProperty) in graph
    assert graph.value(MSA.resolvedBy, rdflib.RDFS.range) == MSA.Observation
    for name in ("OpenQuestion", *LOOP_DATATYPE_PROPERTIES, "resolvedBy"):
        assert graph.value(MSA[name], rdflib.RDFS.label) is not None, name
        assert graph.value(MSA[name], SKOS.definition) is not None, name


def test_loop_round_shape_rejects_negative_round():
    from pyshacl import validate

    shapes = MsAnnotationAdapter().shacl_shapes()
    data = rdflib.Graph()
    question = rdflib.URIRef("https://example.org/q1")
    data.add((question, rdflib.RDF.type, MSA.OpenQuestion))
    data.add((question, MSA.questionText, rdflib.Literal("which isomer?")))
    data.add((question, MSA.requestsProbe, rdflib.Literal("ms2_fragments")))
    data.add((question, MSA.loopRound, rdflib.Literal(1, datatype=rdflib.XSD.nonNegativeInteger)))
    conforms, _, _ = validate(data, shacl_graph=shapes)
    assert conforms
    data.set((question, MSA.loopRound, rdflib.Literal(-1, datatype=rdflib.XSD.integer)))
    conforms, _, _ = validate(data, shacl_graph=shapes)
    assert not conforms
    data.set((question, MSA.loopRound, rdflib.Literal(1, datatype=rdflib.XSD.nonNegativeInteger)))
    data.remove((question, MSA.questionText, None))
    conforms, _, _ = validate(data, shacl_graph=shapes)
    assert not conforms
