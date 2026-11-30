"""Adapter vocabulary and SHACL shapes for auditable MS annotation curation.

The bundled shapes combine structural SHACL constraints with SPARQL constraints
for cross-node claim consistency. :func:`indicium.validate_graph` evaluates both.
"""
from __future__ import annotations

import csv
from importlib.resources import files
from typing import Final

import rdflib

MSA = rdflib.Namespace("https://w3id.org/asb/msa#")


def external_terms() -> dict[str, dict[str, str]]:
    """Return the bundled, offline-verified external ontology term table by IRI."""
    resource = files("indicium_adapters_metabolomics.vocab").joinpath("external_terms.tsv")
    with resource.open("r", encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle, delimiter="\t")
        return {row["iri"]: dict(row) for row in rows}


def msa_modules() -> dict[str, dict[str, str]]:
    """Return the module of each msa term that is not a concept, by local name.

    ``community`` terms name notions a community vocabulary already carries (``replaced_by`` is
    set only where a swap loses nothing), ``curation`` terms form the module msa would
    contribute, ``local`` terms stay in our own profile. The table is a draft plan for the
    convergence with a community schema, not a commitment; the SHACL shapes do not follow it.
    """
    resource = files("indicium_adapters_metabolomics.vocab").joinpath("msa_modules.tsv")
    with resource.open("r", encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle, delimiter="\t")
        return {row["term"]: dict(row) for row in rows}

ANNOTATION_LEVELS: Final[frozenset[str]] = frozenset(
    {"1", "2a", "2b", "3", "4", "5", "undecidable"}
)
EVIDENCE_LEVELS: Final[frozenset[str]] = frozenset(
    {"signal", "ion", "formula", "class", "structure", "sota", "context", "analogue", "overall"}
)
ANALOGUE_UTILITIES: Final[frozenset[str]] = frozenset(
    {"useful_analogue", "family_hint", "to_review", "insufficient_evidence"}
)
VERDICTS: Final[frozenset[str]] = frozenset(
    {"confirmed", "plausible", "undecidable", "disfavoured", "contradicted", "not_computed"}
)
DIRECTIONS: Final[frozenset[str]] = frozenset(
    {"supports", "disputes", "disfavours", "inconclusive", "not_computed"}
)
EVIDENCE_KINDS: Final[frozenset[str]] = frozenset({"standalone", "comparative"})
EVIDENCE_ROLES: Final[frozenset[str]] = frozenset({"data", "prior"})
ACTOR_KINDS: Final[frozenset[str]] = frozenset({"human", "agent", "tool", "unknown"})
EPISTEMIC_STATUSES: Final[frozenset[str]] = frozenset(
    {"observed", "inferred", "proposed", "asserted"}
)
DECISIONS: Final[frozenset[str]] = frozenset(
    {"proceed", "next_candidate", "stop_confirmed", "stop_undecidable", "stop_contradicted"}
)
ACQUISITION_LEVELS: Final[frozenset[str]] = frozenset(
    {"ms1_scan", "lcms_feature", "cross_sample", "ms2_spectrum", "ims"}
)
HYPOTHESIS_KINDS: Final[frozenset[str]] = frozenset({"listed", "none_of_listed"})
IN_DOMAIN: Final[frozenset[str]] = frozenset({"yes", "no", "unknown"})
TOOL_STATUSES: Final[frozenset[str]] = frozenset(
    {"run", "available", "refused_by_profile", "not_implemented"}
)
COST_CLASSES: Final[frozenset[str]] = frozenset({"low", "medium", "high"})
PROFILE_FLAGS: Final[frozenset[str]] = frozenset(
    {"nist_derived", "sirius", "network", "competition_trained"}
)
SET_METHODS: Final[frozenset[str]] = frozenset(
    {"given", "blind_enumeration", "known_structures", "library_hits", "bottom_up"}
)
QUESTION_MOTIVES: Final[frozenset[str]] = frozenset(
    {"small_margin", "tools_disagree", "coverage", "out_of_domain", "missing_evidence"}
)
REQUEST_OUTCOMES: Final[frozenset[str]] = frozenset(
    {"run", "skipped", "refused_by_profile"}
)
NOVELTY_CLASSES: Final[frozenset[str]] = frozenset(
    {"library", "database", "novel", "undecidable"}
)

MS_ANNOTATION_PREFIXES: Final[dict[str, str]] = {
    "MSA": str(MSA),
    "ASB": "https://w3id.org/asb#",
    "PROV": "http://www.w3.org/ns/prov#",
    "SEPIO": "http://purl.obolibrary.org/obo/SEPIO_",
    "ECO": "http://purl.obolibrary.org/obo/ECO_",
    "MEM": "http://kgmemory.org/ns#",
}


class MsAnnotationAdapter:
    """Domain adapter for evidence-led mass-spectrometry annotation curation."""

    domain_id = "ms_annotation"
    api_version = 1
    primary_domain = "metabolomics"

    # Only the qualifiers this adapter adds. Curated candidates reuse the sibling
    # adapters' terms: ``identifies`` (MetabolomicsAdapter) and ``has_chemical_class``
    # (EMIAdapter); qualifier sets stay disjoint across adapters.
    qualifiers: frozenset[str] = frozenset(
        {
            "has_molecular_formula",
            "has_ion_form",
            "ms_annotation_level",
            "shares_partial_structure_with",
        }
    )
    ontology_prefixes: dict[str, str] = MS_ANNOTATION_PREFIXES

    def extraction_context(self) -> str:
        return (
            "Domain: ms_annotation (auditable mass-spectrometry annotation curation). "
            "Extra qualifiers: has_molecular_formula, has_ion_form, ms_annotation_level, "
            "shares_partial_structure_with (query shares a partial structure with a neighbour) "
            "(candidates themselves use 'identifies' and 'has_chemical_class' from the "
            "metabolomics and emi adapters). Annotation levels are 1, 2a, 2b, "
            "3, 4, 5, or undecidable. Keep observations, interpretations, and decisions "
            "distinct; every interpretation must cite typed evidence."
        )

    def enrich_claim(self, claim: dict) -> dict:
        enriched = dict(claim)
        if "ontology_terms" in claim:
            enriched["ontology_terms"] = dict(claim["ontology_terms"])

        qualifier = claim.get("qualifier", "")
        obj = (claim.get("object") or "").strip()
        if qualifier == "ms_annotation_level":
            enriched["enum_valid"] = obj.lower() in ANNOTATION_LEVELS
        return enriched

    def shacl_shapes(self) -> rdflib.Graph:
        """The core shapes and the hand-written SHACL-SPARQL rules, as one graph."""
        graph = rdflib.Graph()
        shapes = files("indicium_adapters_metabolomics.shapes")
        for name in ("ms_annotation.shapes.ttl", "ms_annotation.rules.shapes.ttl"):
            graph.parse(shapes.joinpath(name).open("rb"), format="turtle")
        return graph

    def vocabulary(self) -> rdflib.Graph:
        """Load the bundled MSA OWL application ontology without network access."""
        graph = rdflib.Graph()
        ttl = files("indicium_adapters_metabolomics.vocab").joinpath("msa.ttl")
        graph.parse(ttl.open("rb"), format="turtle")
        return graph
