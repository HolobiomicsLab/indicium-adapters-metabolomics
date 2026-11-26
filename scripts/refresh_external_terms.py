"""Re-check the external terms the msa vocabulary uses against OLS4 (network).

Usage: python scripts/refresh_external_terms.py [--tsv PATH] [--add IRI ONTOLOGY ...]

Reads the term table (columns below), queries OLS4 for every row whose ontology is not
``w3c``, and rewrites label, definition, ontology version, obsolete flag, replacement and check
date. W3C vocabularies (PROV, SKOS, OWL, RDFS, DCTERMS) are not in OLS and are kept as written.
The offline test in tests/test_msa_vocab.py reads this table; it never calls the network.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

COLUMNS = (
    "iri",
    "ontology",
    "kind",
    "label",
    "definition",
    "ontology_version",
    "obsolete",
    "replaced_by",
    "checked",
)
DEFAULT_TSV = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "indicium_adapters_metabolomics"
    / "vocab"
    / "external_terms.tsv"
)
OLS = "https://www.ebi.ac.uk/ols4/api"
USER_AGENT = "metabopipe-curate/0.1 (research prototype)"
_VERSIONS: dict[str, str] = {}


def _get(url: str) -> dict | None:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            time.sleep(2 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"OLS unreachable: {url}")


def _version(ontology: str) -> str:
    if ontology not in _VERSIONS:
        data = _get(f"{OLS}/ontologies/{ontology}") or {}
        config = data.get("config") or {}
        _VERSIONS[ontology] = str(
            config.get("version") or config.get("versionIri") or data.get("updated") or ""
        )
    return _VERSIONS[ontology]


def _lookup(iri: str, ontology: str) -> tuple[str, dict] | None:
    encoded = urllib.parse.quote(urllib.parse.quote(iri, safe=""), safe="")
    for kind in ("terms", "properties", "individuals"):
        data = _get(f"{OLS}/ontologies/{ontology}/{kind}/{encoded}")
        if data and data.get("iri") == iri:
            return kind, data
    return None


def _first(value: object) -> str:
    if isinstance(value, list):
        value = value[0] if value else ""
    return " ".join(str(value or "").split())


def refresh(rows: list[dict[str, str]], recheck: bool = False) -> list[dict[str, str]]:
    today = dt.date.today().isoformat()
    out = []
    for row in rows:
        row = {column: row.get(column, "") for column in COLUMNS}
        checked_today = row["checked"] == today and row["obsolete"] == "false"
        if row["ontology"] == "w3c" or (checked_today and not recheck):
            out.append(row)
            continue
        found = _lookup(row["iri"], row["ontology"])
        if found is None:
            row.update(kind="", label="", definition="", obsolete="missing", checked=today)
            print(f"MISSING {row['iri']} in {row['ontology']}", file=sys.stderr)
        else:
            kind, data = found
            annotation = data.get("annotation") or {}
            replaced = annotation.get("term replaced by") or data.get("term_replaced_by") or ""
            row.update(
                kind={"terms": "class", "properties": "property", "individuals": "individual"}[
                    kind
                ],
                label=_first(data.get("label")),
                definition=_first(data.get("description"))[:300],
                ontology_version=_version(row["ontology"]),
                obsolete="true" if data.get("is_obsolete") else "false",
                replaced_by=_first(replaced),
                checked=today,
            )
        out.append(row)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tsv", type=Path, default=DEFAULT_TSV)
    parser.add_argument("--add", nargs=2, action="append", metavar=("IRI", "ONTOLOGY"))
    parser.add_argument(
        "--recheck", action="store_true", help="re-query rows already checked today"
    )
    args = parser.parse_args()
    rows = (
        list(csv.DictReader(args.tsv.open(), delimiter="\t")) if args.tsv.exists() else []
    )
    known = {row["iri"] for row in rows}
    for iri, ontology in args.add or []:
        if iri not in known:
            rows.append({"iri": iri, "ontology": ontology})
    rows = refresh(rows, recheck=args.recheck)
    rows.sort(key=lambda row: (row["ontology"], row["iri"]))
    with args.tsv.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    bad = [row["iri"] for row in rows if row["obsolete"] in ("true", "missing")]
    print(f"{len(rows)} terms; obsolete or missing: {bad or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
