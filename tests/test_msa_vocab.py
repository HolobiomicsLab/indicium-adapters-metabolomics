"""Offline contract tests for the bundled MSA application ontology."""
from __future__ import annotations

import csv
from pathlib import Path

import rdflib
from rdflib.collection import Collection

from indicium_adapters_metabolomics import ms_annotation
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


def _unclassified(graph: rdflib.Graph) -> dict[str, list[str]]:
    """msa terms missing a label, a definition, or an anchor outside msa (or msa:internal)."""
    missing: dict[str, list[str]] = {}
    for term in sorted(_msa_terms(graph), key=str):
        absent = []
        if graph.value(term, rdflib.RDFS.label) is None:
            absent.append("rdfs:label")
        if graph.value(term, SKOS.definition) is None:
            absent.append("skos:definition")
        aligned = any(
            isinstance(obj, rdflib.URIRef) and not str(obj).startswith(str(MSA))
            for predicate in MAPPING_PREDICATES
            for obj in graph.objects(term, predicate)
        )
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
    return missing


def _list_values(graph: rdflib.Graph, head: rdflib.term.Node) -> set[str]:
    return {str(value) for value in Collection(graph, head)}


def test_vocabulary_parses_and_declares_the_ontology():
    graph = MsAnnotationAdapter().vocabulary()
    assert len(graph) > 0
    assert (ONTOLOGY, rdflib.RDF.type, rdflib.OWL.Ontology) in graph
    assert graph.value(ONTOLOGY, rdflib.OWL.versionInfo) == rdflib.Literal("0.15.0")
    assert graph.value(ONTOLOGY, rdflib.OWL.versionIRI) == rdflib.URIRef(
        "https://w3id.org/asb/msa/0.15.0"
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
    assert _unclassified(MsAnnotationAdapter().vocabulary()) == {}


def test_unanchored_term_is_reported():
    graph = rdflib.Graph()
    for name in ("Foo", "Bar"):
        graph.add((MSA[name], rdflib.RDFS.label, rdflib.Literal(name)))
        graph.add((MSA[name], SKOS.definition, rdflib.Literal(f"A {name}.")))
    graph.add((MSA.Foo, rdflib.RDF.type, rdflib.OWL.Class))
    graph.add((MSA.Bar, rdflib.RDFS.subClassOf, MSA.Foo))  # msa to msa is not an anchor
    reported = _unclassified(graph)
    assert reported[str(MSA.Foo)] == ["alignment or msa:internal"]
    assert reported[str(MSA.Bar)] == ["alignment or msa:internal"]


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
        MSA.inputLevel: MSA.AcquisitionLevelScheme,
        MSA.acquisitionLevel: MSA.AcquisitionLevelScheme,
        MSA.readsLevel: MSA.AcquisitionLevelScheme,
        MSA.hypothesisKind: MSA.HypothesisKindScheme,
        MSA.speaksToLevel: MSA.EvidenceLevelScheme,
        MSA.setLevel: MSA.EvidenceLevelScheme,
        MSA.inDomain: MSA.InDomainScheme,
        MSA.statementStatus: MSA.MeasurementStatusScheme,
        MSA.toolStatus: MSA.ToolStatusScheme,
        MSA.costClass: MSA.CostClassScheme,
        MSA.refusesFlag: MSA.ProfileFlagScheme,
        MSA.setMethod: MSA.SetMethodScheme,
        MSA.questionMotive: MSA.QuestionMotiveScheme,
        MSA.answersMotive: MSA.QuestionMotiveScheme,
        MSA.requestOutcome: MSA.RequestOutcomeScheme,
        MSA.noveltyClass: MSA.NoveltyClassScheme,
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
    # The ontology's own IRI and version IRI are the only non-msa# IRIs it may mint; the
    # licence its header points to is a document, not a term.
    own_iris = {"https://w3id.org/asb/msa", "https://w3id.org/asb/msa/0.15.0", str(APACHE_2)}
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


PIPELINE_GRAPH = ROOT / "tests/fixtures/msa_015_graph.ttl"
OWN_VERSION_IRI = "https://w3id.org/asb/msa/0.15.0"
EXEMPT_PREFIXES = (
    "https://w3id.org/asb/msa/run/",
    "urn:",
    str(rdflib.RDF),
    str(rdflib.RDFS),
    str(rdflib.XSD),
)


def test_w3c_rows_are_terms_of_their_vocabulary():
    # rdflib's PROV, DCTERMS and SKOS namespaces are strict: an unknown name raises.
    strict = {
        str(rdflib.namespace.PROV): rdflib.namespace.PROV,
        str(rdflib.namespace.DCTERMS): rdflib.namespace.DCTERMS,
        str(rdflib.namespace.SKOS): rdflib.namespace.SKOS,
    }
    checked = 0
    for iri, row in external_terms().items():
        if row["ontology"] != "w3c":
            continue
        for base, namespace in strict.items():
            if iri.startswith(base):
                getattr(namespace, iri[len(base):])
                checked += 1
    assert checked >= 18  # dcat:Dataset is skipped: rdflib's DCAT namespace is not strict


def test_every_iri_the_pipeline_graph_uses_is_declared_or_tabled():
    vocabulary = MsAnnotationAdapter().vocabulary()
    known = external_terms()
    graph = rdflib.Graph().parse(PIPELINE_GRAPH, format="turtle")
    used = {p for _, p, _ in graph} | {o for _, _, o in graph if isinstance(o, rdflib.URIRef)}
    unknown = set()
    for iri in used:
        text = str(iri)
        if text.startswith(EXEMPT_PREFIXES) or text == OWN_VERSION_IRI:
            continue
        if text.startswith(str(MSA)):
            if vocabulary.value(iri, rdflib.RDFS.label) is None:
                unknown.add(text)
        elif text not in known:
            unknown.add(text)
    assert unknown == set()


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


GRAPH_CLASSES = (
    "Analyte",
    "IonSignal",
    "CandidateSet",
    "Calibration",
    "Tool",
    "Model",
    "Profile",
    "ToolRequest",
)
GRAPH_OBJECT_PROPERTIES = {
    "aboutAnalyte": MSA.Analyte,
    "aboutIonSignal": MSA.IonSignal,
    "ionSignalOf": MSA.Analyte,
    "dataUnit": None,
    "entails": rdflib.URIRef("https://w3id.org/asb#Claim"),
    "readUnder": rdflib.URIRef("https://w3id.org/asb#Claim"),
    "inCandidateSet": MSA.CandidateSet,
    "candidateSet": MSA.CandidateSet,
    "calibratedBy": MSA.Calibration,
    "usesModel": MSA.Model,
    "underProfile": MSA.Profile,
    "concerns": None,
    "answersQuestion": MSA.OpenQuestion,
    "requestsTool": MSA.Tool,
    "produced": MSA.Observation,
    "onBehalfOf": None,
    "scoreMeasure": None,
}
GRAPH_DATATYPE_PROPERTIES = {
    "signalMz": rdflib.XSD.decimal,
    "signalRt": rdflib.XSD.decimal,
    "signalCcs": rdflib.XSD.decimal,
    "collisionEnergyEv": rdflib.XSD.decimal,
    "inputLevel": rdflib.XSD.string,
    "acquisitionLevel": rdflib.XSD.string,
    "hypothesisKind": rdflib.XSD.string,
    "givenByInput": rdflib.XSD.boolean,
    "rawScore": rdflib.XSD.decimal,
    "scoreName": rdflib.XSD.string,
    "higherIsBetter": rdflib.XSD.boolean,
    "scoreRank": rdflib.XSD.positiveInteger,
    "setSize": rdflib.XSD.positiveInteger,
    "marginToNext": rdflib.XSD.decimal,
    "probability": rdflib.XSD.decimal,
    "inDomain": rdflib.XSD.string,
    "inDomainReason": rdflib.XSD.string,
    "statementStatus": rdflib.XSD.string,
    "calibrationMethod": rdflib.XSD.string,
    "calibrationSet": rdflib.XSD.string,
    "calibrationSetSize": rdflib.XSD.positiveInteger,
    "calibrationPrevalence": rdflib.XSD.decimal,
    "calibrationDate": rdflib.XSD.date,
    "calibrationDomain": rdflib.RDF.JSON,
    "modelSha256": rdflib.XSD.string,
    "trainingSource": rdflib.XSD.string,
    "competitionTrained": rdflib.XSD.boolean,
    "nistDerived": rdflib.XSD.boolean,
    "usesSirius": rdflib.XSD.boolean,
    "needsNetwork": rdflib.XSD.boolean,
    "speaksToLevel": rdflib.XSD.string,
    "readsLevel": rdflib.XSD.string,
    "answersMotive": rdflib.XSD.string,
    "costClass": rdflib.XSD.string,
    "toolStatus": rdflib.XSD.string,
    "profileName": rdflib.XSD.string,
    "refusesFlag": rdflib.XSD.string,
    "setLevel": rdflib.XSD.string,
    "setMethod": rdflib.XSD.string,
    "setParams": rdflib.RDF.JSON,
    "coverage": rdflib.XSD.decimal,
    "coverageSource": rdflib.XSD.string,
    "rankingSha256": rdflib.XSD.string,
    "questionMotive": rdflib.XSD.string,
    "requestArgs": rdflib.RDF.JSON,
    "requestOutcome": rdflib.XSD.string,
    "skipReason": rdflib.XSD.string,
    "orderChanged": rdflib.XSD.boolean,
    "usesOption": rdflib.XSD.string,
    "finalRank": rdflib.XSD.positiveInteger,
    "stopReason": rdflib.XSD.string,
    "noveltyClass": rdflib.XSD.string,
    "trainable": rdflib.XSD.boolean,
    "actorVersion": rdflib.XSD.string,
    "modelRequested": rdflib.XSD.string,
    "modelObserved": rdflib.XSD.string,
    "effortRequested": rdflib.XSD.string,
    "effortObserved": rdflib.XSD.string,
}
CLOSED_LISTS = {
    MSA.AcquisitionLevelScheme: ("ACQUISITION_LEVELS", MSA.acquisitionLevel),
    MSA.HypothesisKindScheme: ("HYPOTHESIS_KINDS", MSA.hypothesisKind),
    MSA.InDomainScheme: ("IN_DOMAIN", MSA.inDomain),
    MSA.ToolStatusScheme: ("TOOL_STATUSES", MSA.toolStatus),
    MSA.CostClassScheme: ("COST_CLASSES", MSA.costClass),
    MSA.ProfileFlagScheme: ("PROFILE_FLAGS", MSA.refusesFlag),
    MSA.SetMethodScheme: ("SET_METHODS", MSA.setMethod),
    MSA.QuestionMotiveScheme: ("QUESTION_MOTIVES", MSA.questionMotive),
    MSA.RequestOutcomeScheme: ("REQUEST_OUTCOMES", MSA.requestOutcome),
    MSA.NoveltyClassScheme: ("NOVELTY_CLASSES", MSA.noveltyClass),
}


def test_graph_terms_present():
    graph = MsAnnotationAdapter().vocabulary()
    for name in GRAPH_CLASSES:
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.Class) in graph, name
    for name, range_ in GRAPH_OBJECT_PROPERTIES.items():
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.ObjectProperty) in graph, name
        if range_ is not None:
            assert graph.value(MSA[name], rdflib.RDFS.range) == range_, name
    for name, datatype in GRAPH_DATATYPE_PROPERTIES.items():
        assert (MSA[name], rdflib.RDF.type, rdflib.OWL.DatatypeProperty) in graph, name
        assert graph.value(MSA[name], rdflib.RDFS.range) == datatype, name


OBO = rdflib.Namespace("http://purl.obolibrary.org/obo/")
# The anchors msa shares with MetaboLinkAI, MetaboKG and indicium (study of 30 Nov 2026).
SHARED_ANCHORS = {
    (MSA.scoreMeasure, SKOS.relatedMatch, OBO.MS_1002888),
    (MSA.probability, SKOS.relatedMatch, OBO.STATO_0000703),
    (MSA.Analyte, SKOS.closeMatch, OBO.CHMO_0002467),
    (MSA.AnnotationLevel, SKOS.relatedMatch, OBO.MS_1002896),
}


def test_anchors_shared_with_metabolinkai_and_indicium():
    graph = MsAnnotationAdapter().vocabulary()
    assert {triple for triple in SHARED_ANCHORS if triple not in graph} == set()
    assert graph.value(MSA.scoreMeasure, rdflib.RDFS.domain) == MSA.Observation
    known = external_terms()
    assert all(str(obj) in known for _, _, obj in SHARED_ANCHORS)


def test_probe_strength_is_not_tied_to_a_likelihood_ratio():
    # SEPIO:0000429 (evidence_line_strength_score) holds a likelihood ratio in MetaboLinkAI;
    # msa:probeStrength holds a calibration state or an uncalibrated number, never a ratio.
    graph = MsAnnotationAdapter().vocabulary()
    assert OBO.SEPIO_0000429 not in set(graph.objects(MSA.probeStrength, None))


def test_the_score_measures_the_pipeline_writes_are_verified():
    assert external_terms()[str(OBO.MS_1002890)]["label"] == "fragmentation score"


def test_closed_lists_match_the_python_sets():
    graph = MsAnnotationAdapter().vocabulary()
    for scheme, (constant_name, _) in CLOSED_LISTS.items():
        notations = {str(value) for value in graph.objects(None, SKOS.notation)}
        scheme_notations = {
            str(graph.value(concept, SKOS.notation))
            for concept in graph.subjects(SKOS.inScheme, scheme)
        }
        assert scheme_notations == getattr(ms_annotation, constant_name)
        assert scheme_notations <= notations

    statement_statuses = {
        str(graph.value(concept, SKOS.notation))
        for concept in graph.subjects(SKOS.inScheme, MSA.MeasurementStatusScheme)
    }
    assert statement_statuses == {"computed", "not_observed", "not_computed"}


# The IRI MetaboKG's ontology uses for the same licence (dcterms:license).
APACHE_2 = rdflib.URIRef("https://www.apache.org/licenses/LICENSE-2.0")


def test_vocabulary_declares_apache_2():
    """LFX, 30 Nov 2026: the msa vocabulary and its mappings are under Apache-2.0."""
    graph = MsAnnotationAdapter().vocabulary()
    assert (ONTOLOGY, rdflib.DCTERMS.license, APACHE_2) in graph
