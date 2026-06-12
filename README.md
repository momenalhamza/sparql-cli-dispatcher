# SPARQL CLI Dispatcher

A command-line tool that takes a natural-language **intent** (from a fixed,
known set) and dispatches it to the matching backend **SPARQL query**, then
runs that query against a live [Apache Jena Fuseki](https://jena.apache.org/documentation/fuseki2/)
endpoint over the publications dataset.

This is **not** "a tenth query". The eight SPARQL queries are reused as-is from
Integration 9A and live in [`queries.py`](queries.py). The new, substantive work
is the **dispatcher** in [`query.py`](query.py): an intent registry, an
`argparse` front-end, intent normalization + aliasing, HTTP execution against
Fuseki, result rendering, and a clean unknown-intent error path.

```
$ python query.py "list authors at NeurIPS"
$ python query.py "papers per topic"
$ python query.py "top 5 cited"
```

---

## Intent → SPARQL mapping

| Intent (canonical phrase)   | Query form              | Backend | What it returns |
|-----------------------------|-------------------------|---------|-----------------|
| `list authors at NeurIPS`   | **SELECT**              | `q1`    | Distinct authors who published at `:NeurIPS`. |
| `papers per topic`          | **SELECT** + GROUP BY   | `q2`    | Paper count grouped by topic (`COUNT(?paper)`). |
| `coauthor pairs`            | **SELECT** DISTINCT + FILTER | `q3` | Canonical (deduped, ordered) author/coauthor pairs. |
| `papers with doi`           | **SELECT** + OPTIONAL   | `q4`    | Every paper and its DOI (DOI optional). |
| `any prolific author`       | **ASK**                 | `q5`    | Boolean: does any author have > 10 papers? |
| `2023 coauthorship graph`   | **CONSTRUCT**           | `q6`    | A graph of 2023 papers and their authors. |
| `top 5 cited`               | **SELECT** + ORDER BY + LIMIT | `q7` | Top 5 most-cited papers, descending. |
| `find hinton`               | **SELECT** (SKOS)       | `q8`    | Authors matching "Hinton" via `skos:prefLabel` OR `skos:altLabel`. |

The three required query forms are all covered: **SELECT** (q1–q4, q7, q8),
**CONSTRUCT** (q6), and **ASK** (q5).

### Aliases

Each intent also accepts looser phrasings that resolve to the same query.
Matching is case- and whitespace-insensitive.

| Canonical | Aliases |
|-----------|---------|
| `list authors at NeurIPS` | `authors at neurips`, `neurips authors`, `list neurips authors` |
| `papers per topic` | `count papers per topic`, `papers by topic`, `topic counts` |
| `coauthor pairs` | `list coauthor pairs`, `coauthors`, `author pairs` |
| `papers with doi` | `papers and dois`, `list papers with doi`, `doi per paper` |
| `any prolific author` | `prolific author`, `is there a prolific author`, `author over 10 papers` |
| `2023 coauthorship graph` | `coauthorship graph 2023`, `construct 2023 authors`, `2023 authored by` |
| `top 5 cited` | `top 5 cited papers`, `most cited`, `top cited papers` |
| `find hinton` | `hinton`, `search hinton`, `authors named hinton` |

Run `python query.py --list` to print the live banner of every supported intent.

---

## How to run

### 1. Install dependencies

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Bring up Fuseki and load the data

The included [`docker-compose.yml`](docker-compose.yml) starts Fuseki with a
`publications` dataset on `http://localhost:3030`.

```bash
docker compose up -d          # start Fuseki
python load_dataset.py        # POST data/publications.ttl into the dataset
```

`load_dataset.py` waits for Fuseki's health endpoint, then uploads
[`data/publications.ttl`](data/publications.ttl). Default credentials
(`admin`/`admin`) match the compose file; override with `FUSEKI_USER` /
`FUSEKI_PASSWORD` if you change them.

### 3. Dispatch intents

```bash
# Run a query against Fuseki:
python query.py "list authors at NeurIPS"
python query.py "papers per topic"
python query.py "top 5 cited"
python query.py "any prolific author"
python query.py "2023 coauthorship graph"

# See the resolved SPARQL without hitting the network:
python query.py --dry-run "find hinton"

# List every supported intent:
python query.py --list

# Raw SPARQL JSON for SELECT/ASK:
python query.py --json "papers per topic"

# Point at a different endpoint:
python query.py --endpoint http://otherhost:3030/publications/sparql "top 5 cited"
```

### Unknown intent

An unrecognized intent prints an error plus the full usage banner and exits
with a **non-zero** status code:

```bash
$ python query.py "do something weird"
error: unknown intent: 'do something weird'

Supported intents:
  [SELECT   ] list authors at NeurIPS
              - Distinct authors who published at venue :NeurIPS.
  ...
$ echo $?
1
```

Exit codes: `0` success · `1` unknown intent · `2` no intent given ·
`3` Fuseki unreachable.

---

## Testing

```bash
pytest tests/
```

The tests in [`tests/test_dispatcher.py`](tests/test_dispatcher.py) **do not
require a running Fuseki** — they exercise the routing layer:

- every intent resolves to the expected query form and distinctive SPARQL content;
- aliases (and case/whitespace variants) resolve to the same intent;
- all three query forms (SELECT / CONSTRUCT / ASK) are present;
- an unknown intent exits non-zero and prints the usage banner (checked both
  in-process and end-to-end via `subprocess`).

---

## Design notes

- **Dispatcher, not a query.** The value here is the indirection layer: a
  declarative `INTENTS` registry where each `Intent` binds a canonical phrase,
  aliases, a query form (`SELECT`/`CONSTRUCT`/`ASK`), and a backend function.
  Adding a new intent is a single list entry — no control-flow changes.

- **`argparse`, not manual `sys.argv`.** The intent is a positional argument;
  `--list`, `--dry-run`, `--json`, and `--endpoint` are flags. The supported-
  intents banner is wired into argparse's `epilog`, so `--help` and the
  error path show the same source of truth.

- **Normalization + aliasing.** Intent text is lowercased, stripped, and its
  internal whitespace collapsed before lookup. A single `_LOOKUP` dict maps
  every canonical phrase and every alias to its `Intent`, so resolution is O(1)
  and tolerant of casing/spacing.

- **Fail loud, fail typed.** Unknown intent → exit `1` + banner. Network failure
  → exit `3` + a hint to start Fuseki. The query form drives the HTTP `Accept`
  header (`text/turtle` for CONSTRUCT, SPARQL-results JSON otherwise) and the
  rendering path (table / boolean / Turtle).

- **Reused backend.** `queries.py`, `data/publications.ttl`, `docker-compose.yml`,
  and `load_dataset.py` come from Integration 9A unchanged, keeping this project
  focused on the dispatching concern.
