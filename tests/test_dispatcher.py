"""Tests for the SPARQL CLI dispatcher.

These tests do NOT require a live Fuseki — they exercise the routing layer:
  * every intent resolves to the expected SPARQL *structure* (query form +
    distinctive content),
  * aliases resolve to the same intent as their canonical phrase,
  * an unknown intent exits non-zero and prints the usage banner.

Run with: pytest tests/
"""

import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import query  # noqa: E402

QUERY_PY = os.path.join(os.path.dirname(__file__), "..", "query.py")


# --------------------------- structure per intent ---------------------------

# (canonical phrase, expected query form, substrings that MUST appear in SPARQL)
EXPECTED = [
    ("list authors at NeurIPS", "SELECT", ["SELECT", ":NeurIPS", ":publishedIn"]),
    ("papers per topic", "SELECT", ["SELECT", "GROUP BY", "COUNT"]),
    ("coauthor pairs", "SELECT", ["SELECT DISTINCT", "FILTER"]),
    ("papers with doi", "SELECT", ["SELECT", "OPTIONAL", ":doi"]),
    ("any prolific author", "ASK", ["ASK", "GROUP BY", "COUNT", "HAVING"]),
    ("2023 coauthorship graph", "CONSTRUCT", ["CONSTRUCT", "2023", ":authoredBy"]),
    ("top 5 cited", "SELECT", ["SELECT", "ORDER BY", "DESC", "LIMIT"]),
    ("find hinton", "SELECT", ["SELECT", "Hinton", "skos:prefLabel", "skos:altLabel"]),
]


@pytest.mark.parametrize("phrase, qtype, must_contain", EXPECTED)
def test_intent_resolves_to_expected_structure(phrase, qtype, must_contain):
    intent = query.resolve(phrase)
    assert intent is not None, f"{phrase!r} should resolve to a known intent."
    assert intent.qtype == qtype, (
        f"{phrase!r} expected query form {qtype}, got {intent.qtype}."
    )
    sparql = intent.sparql()
    assert isinstance(sparql, str) and sparql.strip(), "SPARQL must be a non-empty string."
    for token in must_contain:
        assert token in sparql, (
            f"{phrase!r} SPARQL missing expected token {token!r}.\n---\n{sparql}"
        )


def test_query_form_keyword_present_in_sparql():
    """The declared qtype keyword must actually appear in the SPARQL body."""
    for intent in query.INTENTS:
        assert intent.qtype in intent.sparql().upper(), (
            f"{intent.canonical!r}: declared {intent.qtype} not present in SPARQL."
        )


def test_all_three_query_forms_covered():
    """The suite must include at least one SELECT, one CONSTRUCT, one ASK."""
    forms = {i.qtype for i in query.INTENTS}
    for required in ("SELECT", "CONSTRUCT", "ASK"):
        assert required in forms, f"No intent uses {required}."


def test_at_least_five_intents():
    assert len(query.INTENTS) >= 5, "Spec requires at least 5 intents."


# ------------------------------- aliasing ----------------------------------

def test_aliases_resolve_to_same_intent():
    for intent in query.INTENTS:
        for alias in intent.aliases:
            resolved = query.resolve(alias)
            assert resolved is intent, (
                f"alias {alias!r} should resolve to {intent.canonical!r}."
            )


def test_resolution_is_case_and_whitespace_insensitive():
    assert query.resolve("  LIST   Authors  AT  neurips ") is query.resolve(
        "list authors at NeurIPS"
    )


# --------------------------- unknown intent path ----------------------------

def test_unknown_intent_returns_nonzero():
    rc = query.main(["this is not a known intent"])
    assert rc != 0, "Unknown intent must produce a non-zero exit code."


def test_unknown_intent_cli_exit_code_and_banner():
    """End-to-end: the process exits non-zero and prints the usage banner."""
    result = subprocess.run(
        [sys.executable, QUERY_PY, "totally unknown intent"],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, "CLI must exit non-zero on unknown intent."
    combined = result.stdout + result.stderr
    assert "Supported intents:" in combined, "Usage banner must list supported intents."
    # The banner must enumerate the real intents.
    assert "list authors at NeurIPS" in combined


def test_no_intent_returns_nonzero():
    rc = query.main([])
    assert rc != 0, "Missing intent must produce a non-zero exit code."


# ------------------------------- --list / --dry-run -------------------------

def test_list_flag_exits_zero_and_lists_all(capsys):
    rc = query.main(["--list"])
    assert rc == 0
    out = capsys.readouterr().out
    for intent in query.INTENTS:
        assert intent.canonical in out


def test_dry_run_prints_sparql_without_network(capsys):
    rc = query.main(["--dry-run", "top 5 cited"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "ORDER BY" in out and "LIMIT" in out
    assert "# type     : SELECT" in out


def test_banner_contains_every_intent():
    banner = query.supported_intents_banner()
    for intent in query.INTENTS:
        assert intent.canonical in banner
        assert intent.qtype in banner
