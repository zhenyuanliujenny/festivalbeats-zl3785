# Festivalbeats Python client

A Python client for querying festival editions and turning published lineups into pandas tables. This is an Option A project for QMSS G5072.

Documentation: [Read the Docs](https://festivalbeats-zl3785.readthedocs.io/en/latest/).

Package: [TestPyPI](https://test.pypi.org/project/festivalbeats-zl3785/0.1.0/). Source: [GitHub](https://github.com/zhenyuanliujenny/festivalbeats-zl3785).

## Installation

Requires Python 3.12 or newer. Install from TestPyPI:

```bash
pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ festivalbeats-zl3785
```

For local development, from the repository root:

```bash
uv sync
```

Run Python with `uv run python`, or install the package from source in another environment with `pip install .`.

## Quick example

```python
import festivalbeats_zl3785 as fb

festivals = fb.list_festivals(
    country="DE", category="electronic",
    start_date="2027-01-01", end_date="2027-12-31",
    per_page=10, max_pages=2,
)
print(festivals[["name", "date_start", "country"]])
print(festivals.attrs["collection"])
```

Check `collection` to see whether the result is complete or stopped at `max_pages`. Date filters include editions overlapping the requested interval.

A small example that does not make a network request:

```python
fb.normalize_artist_name("  DJ X  B 2 B  DJ Y  ")
# 'dj x b2b dj y'
```

## Lineups and artist listings

```python
edition = fb.get_festival("parookaville-2026")
batch = fb.get_lineups(["parookaville-2026", "nature-one-2026"])
lineup = batch["lineup"]
print(batch["editions"])
print(batch["failures"])

matches = fb.search_artist(lineup, "charlotte de witte", exact=True)
counts = fb.count_artist_appearances(lineup)
```

`get_lineups` returns the lineup, edition outcomes, failures, and a summary. The default limit is ten unique editions. Check the outcomes for failed, empty, or unrequested lineups.

Artist counts use unique festival–artist ID pairs within the supplied sample. They do not measure confirmed performances or popularity. Names are preserved and B2B acts are not split.

## Data source and request limits

Data: [festivalbeats.de](https://festivalbeats.de/en). See the [API guide](https://festivalbeats.de/en/api-documentation) and [OpenAPI specification](https://festivalbeats.de/api/openapi.json). This project is unofficial and is not endorsed by Festivalbeats. No API key is required. Descriptions may be in German.

The service allows 20 requests per minute and 200 per hour per IP and prohibits bulk scraping. The client uses request spacing, a five-minute memory cache, a 10-second timeout, and bounded retries. Request limits are shared within one Python process; use calls sequentially. See `docs/limits.rst` for the exact retry and waiting rules.

Missing prices mean unknown, not free; currencies can differ by country. Catalogue approval and a scheduled status do not prove an event occurred. Coverage and lineup completeness are not guaranteed.

## Tests and documentation

```bash
uv run pytest
uv run sphinx-build -W --keep-going -b html docs docs/_build/html
```

Tests use invented responses, block unmocked HTTP requests, and replace waiting with a fake clock. They do not need a network connection or an API key.

Open `docs/_build/html/index.html` for the local documentation. The example notebook is `notebooks/festivalbeats_demo.ipynb`. Open it with the project's Python environment.

## Existing client search

On December 9, 2026, I checked the PyPI project-name index and GitHub repository searches for `festivalbeats`, `festivalbeats language:Python`, and `"festivalbeats.de" in:readme`. No Python client was found. A same-name TypeScript repository was found, rather than a Python client.

This package adds pagination, batch lineup tables, request controls, and artist search and counts to the HTTP API.

## License

The package code is released under the MIT License; see `LICENSE`. That license does not grant rights to Festivalbeats data, editorial descriptions, or images. This package does not ship a full upstream database or image collection. Keep source attribution when displaying results and consult upstream terms before redistributing data.
