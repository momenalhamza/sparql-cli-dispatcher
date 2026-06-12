#!/usr/bin/env python3
"""SPARQL CLI Dispatcher.

Maps a natural-language *intent* (drawn from a fixed, known set) to the
matching backend SPARQL query, then optionally runs it against a live
Fuseki endpoint and prints the results.

This is NOT "a tenth query" — the SPARQL lives in queries.py (reused from
Integration 9A). This module is the *router*: it owns the intent table,
the argparse front-end, normalization/aliasing of the intent phrase, the
unknown-intent error path (usage banner + non-zero exit), and the HTTP
execution + result rendering.

Usage:
    python query.py "list authors at NeurIPS"
    python query.py "papers per topic"
    python query.py "top 5 cited"
    python query.py --list
    python query.py --dry-run "find hinton"
"""

import argparse
import json
import sys

import requests

import queries

# Default Fuseki SPARQL endpoint (matches docker-compose.yml + load_dataset.py).
DEFAULT_ENDPOINT = "http://localhost:3030/publications/sparql"


class Intent:
    """One dispatchable intent.

    canonical : the primary phrase shown to users (e.g. "list authors at NeurIPS")
    aliases   : alternative phrasings that resolve to the same intent
    qtype     : SPARQL query form — "SELECT" | "CONSTRUCT" | "ASK"
    fn        : zero-arg callable from queries.py returning the SPARQL string
    summary   : one-line human description
    """

    def __init__(self, canonical, aliases, qtype, fn, summary):
        self.canonical = canonical
        self.aliases = aliases
        self.qtype = qtype
        self.fn = fn
        self.summary = summary

    def sparql(self):
        return self.fn()


# ---------------------------------------------------------------------------
# Intent registry — the heart of the dispatcher. Each entry binds a
# natural-language intent to a backend query function and its SPARQL form.
# ---------------------------------------------------------------------------
INTENTS = [
    Intent(
        canonical="list authors at NeurIPS",
        aliases=["authors at neurips", "neurips authors", "list neurips authors"],
        qtype="SELECT",
        fn=queries.q1,
        summary="Distinct authors who published at venue :NeurIPS.",
    ),
    Intent(
        canonical="papers per topic",
        aliases=["count papers per topic", "papers by topic", "topic counts"],
        qtype="SELECT",
        fn=queries.q2,
        summary="Number of papers grouped by topic (GROUP BY + COUNT).",
    ),
    Intent(
        canonical="coauthor pairs",
        aliases=["list coauthor pairs", "coauthors", "author pairs"],
        qtype="SELECT",
        fn=queries.q3,
        summary="Canonical (deduplicated, ordered) author/coauthor pairs.",
    ),
    Intent(
        canonical="papers with doi",
        aliases=["papers and dois", "list papers with doi", "doi per paper"],
        qtype="SELECT",
        fn=queries.q4,
        summary="Every paper and its DOI (DOI is OPTIONAL).",
    ),
    Intent(
        canonical="any prolific author",
        aliases=["prolific author", "is there a prolific author", "author over 10 papers"],
        qtype="ASK",
        fn=queries.q5,
        summary="ASK whether any author has more than 10 papers.",
    ),
    Intent(
        canonical="2023 coauthorship graph",
        aliases=["coauthorship graph 2023", "construct 2023 authors", "2023 authored by"],
        qtype="CONSTRUCT",
        fn=queries.q6,
        summary="CONSTRUCT a graph of 2023 papers and their authors.",
    ),
    Intent(
        canonical="top 5 cited",
        aliases=["top 5 cited papers", "most cited", "top cited papers"],
        qtype="SELECT",
        fn=queries.q7,
        summary="Top 5 most-cited papers (ORDER BY DESC + LIMIT).",
    ),
    Intent(
        canonical="find hinton",
        aliases=["hinton", "search hinton", "authors named hinton"],
        qtype="SELECT",
        fn=queries.q8,
        summary="Authors matching 'Hinton' via skos:prefLabel OR skos:altLabel.",
    ),
]


def _normalize(text):
    """Lowercase, strip, and collapse internal whitespace for matching."""
    return " ".join(text.lower().split())


# Build a lookup once: every canonical phrase + every alias -> Intent.
_LOOKUP = {}
for _intent in INTENTS:
    _LOOKUP[_normalize(_intent.canonical)] = _intent
    for _alias in _intent.aliases:
        _LOOKUP[_normalize(_alias)] = _intent


def resolve(intent_text):
    """Return the Intent matching intent_text, or None if unknown."""
    return _LOOKUP.get(_normalize(intent_text))


def supported_intents_banner():
    """Multi-line usage banner listing every supported intent."""
    lines = ["Supported intents:"]
    for intent in INTENTS:
        lines.append(f"  [{intent.qtype:<9}] {intent.canonical}")
        lines.append(f"              - {intent.summary}")
        if intent.aliases:
            lines.append(f"              aliases: {', '.join(intent.aliases)}")
    return "\n".join(lines)


def run_query(sparql, qtype, endpoint, timeout=30):
    """Execute the SPARQL against Fuseki and return parsed results.

    SELECT/ASK -> JSON dict (application/sparql-results+json).
    CONSTRUCT  -> Turtle string (text/turtle).
    """
    accept = "text/turtle" if qtype == "CONSTRUCT" else "application/sparql-results+json"
    resp = requests.get(
        endpoint,
        params={"query": sparql},
        headers={"Accept": accept},
        timeout=timeout,
    )
    resp.raise_for_status()
    if accept == "text/turtle":
        return resp.text
    return resp.json()


def render_results(results, qtype):
    """Turn the raw query result into human-readable text for stdout."""
    if qtype == "CONSTRUCT":
        return results.rstrip()

    if qtype == "ASK":
        return f"ASK -> {results.get('boolean')}"

    # SELECT: print a simple aligned table.
    head = results.get("head", {}).get("vars", [])
    rows = results.get("results", {}).get("bindings", [])
    if not rows:
        return f"(no results) columns: {', '.join(head)}"

    out = ["\t".join(head)]
    for binding in rows:
        out.append("\t".join(binding.get(v, {}).get("value", "") for v in head))
    out.append(f"\n({len(rows)} row{'s' if len(rows) != 1 else ''})")
    return "\n".join(out)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="query.py",
        description="Dispatch a natural-language intent to a SPARQL query "
                    "and run it against Fuseki.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=supported_intents_banner(),
    )
    parser.add_argument(
        "intent",
        nargs="?",
        help='The intent phrase, e.g. "list authors at NeurIPS". '
             'Use --list to see all supported intents.',
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all supported intents and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the resolved SPARQL query without executing it.",
    )
    parser.add_argument(
        "--endpoint",
        default=DEFAULT_ENDPOINT,
        help=f"Fuseki SPARQL endpoint (default: {DEFAULT_ENDPOINT}).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="For SELECT/ASK, print raw SPARQL JSON results instead of a table.",
    )
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        print(supported_intents_banner())
        return 0

    if not args.intent:
        print("error: no intent provided.\n", file=sys.stderr)
        print(supported_intents_banner(), file=sys.stderr)
        return 2

    intent = resolve(args.intent)
    if intent is None:
        print(f"error: unknown intent: {args.intent!r}\n", file=sys.stderr)
        print(supported_intents_banner(), file=sys.stderr)
        return 1

    sparql = intent.sparql()

    if args.dry_run:
        print(f"# intent   : {intent.canonical}")
        print(f"# type     : {intent.qtype}")
        print(f"# endpoint : {args.endpoint}")
        print(sparql)
        return 0

    try:
        results = run_query(sparql, intent.qtype, args.endpoint)
    except requests.RequestException as exc:
        print(f"error: failed to reach Fuseki at {args.endpoint}: {exc}", file=sys.stderr)
        print("hint: start it with `docker compose up -d` then `python load_dataset.py`.",
              file=sys.stderr)
        return 3

    if args.json and intent.qtype != "CONSTRUCT":
        print(json.dumps(results, indent=2))
    else:
        print(render_results(results, intent.qtype))
    return 0


if __name__ == "__main__":
    sys.exit(main())
