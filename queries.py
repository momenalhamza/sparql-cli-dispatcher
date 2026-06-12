"""Eight SPARQL queries against the publications ontology.

Each function returns a SPARQL query string. See learner_notes.md for the
intent and result snapshot per query.
"""

PREFIX = """\
PREFIX : <http://aispire.example.org/publications/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""


def q1():
    """Q1 — List all authors who have published at venue :NeurIPS.

    Variables in the SELECT: ?author.
    """
    return PREFIX + """\
SELECT DISTINCT ?author
WHERE {
  ?paper :authoredBy ?author ;
         :publishedIn :NeurIPS .
}
"""


def q2():
    """Q2 — For each topic, count the number of papers on that topic.

    Variables in the SELECT: ?topic ?n.
    Use GROUP BY ?topic and COUNT(?paper) AS ?n.
    """
    return PREFIX + """\
SELECT ?topic (COUNT(?paper) AS ?n)
WHERE {
  ?paper :topic ?topic .
}
GROUP BY ?topic
"""


def q3():
    """Q3 — All author-coauthor pairs in canonical form.

    Variables in the SELECT: ?a ?b.

    Two requirements (omit either and the row count is wrong):
    1. `SELECT DISTINCT ?a ?b` — coauthors who share multiple papers
       otherwise produce one row per shared paper (~230 rows on this
       fixture); DISTINCT collapses them to one row per pair (~215).
    2. `FILTER (str(?a) < str(?b))` — without it, each unordered pair
       appears twice (a,b) and (b,a).
    """
    return PREFIX + """\
SELECT DISTINCT ?a ?b
WHERE {
  ?paper :authoredBy ?a ;
         :authoredBy ?b .
  FILTER (str(?a) < str(?b))
}
"""


def q4():
    """Q4 — Every paper and its DOI, DOI OPTIONAL.

    Variables in the SELECT: ?paper ?doi.
    The :doi triple must live inside OPTIONAL { ... } — putting it in the
    main WHERE drops papers without a DOI.
    """
    return PREFIX + """\
SELECT ?paper ?doi
WHERE {
  ?paper a :Paper .
  OPTIONAL { ?paper :doi ?doi . }
}
"""


def q5():
    """Q5 — ASK whether any author has more than 10 papers.

    Returns a boolean.
    """
    return PREFIX + """\
ASK {
  {
    SELECT ?author
    WHERE {
      ?p :authoredBy ?author .
    }
    GROUP BY ?author
    HAVING (COUNT(?p) > 10)
  }
}
"""


def q6():
    """Q6 — CONSTRUCT a graph of 2023 papers and their authors.

    Returns triples ?paper :authoredBy ?author for papers with :year 2023.
    """
    return PREFIX + """\
CONSTRUCT { ?paper :authoredBy ?author . }
WHERE {
  ?paper a :Paper ;
         :year 2023 ;
         :authoredBy ?author .
}
"""


def q7():
    """Q7 — Top 5 most-cited papers by literal :citationCount, DESC.

    Variables in the SELECT: ?paper ?cc.
    """
    return PREFIX + """\
SELECT ?paper ?cc
WHERE {
  ?paper :citationCount ?cc .
}
ORDER BY DESC(?cc)
LIMIT 5
"""


def q8():
    """Q8 — Authors whose name matches "Hinton" via skos:prefLabel OR skos:altLabel.

    Variables in the SELECT: ?author.
    """
    return PREFIX + """\
SELECT DISTINCT ?author
WHERE {
  ?author ?label "Hinton" .
  FILTER (?label = skos:prefLabel || ?label = skos:altLabel)
}
"""
