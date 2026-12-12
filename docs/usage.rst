Using the package
===================

Install
---------

Use Python 3.12 or newer. Install from TestPyPI:

.. code-block:: bash

   pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ festivalbeats-zl3785

For local development, from the repository root:

.. code-block:: bash

   uv sync
   uv run python

To install from this directory in another Python environment, run ``pip install .``.

Query festival editions
-------------------------

.. code-block:: python

   import festivalbeats_zl3785 as fb

   festivals = fb.list_festivals(
       country="DE", category="electronic",
       start_date="2027-01-01", end_date="2027-12-31",
       per_page=10, max_pages=2,
   )
   print(festivals[["name", "date_start", "country"]])
   print(festivals.attrs["collection"])

Country codes are normalized to uppercase. Categories are ``electronic``,
``90s``, ``2000s``, or ``mixed``. ``include_past=True`` allows past editions.
Date bounds use YYYY-MM-DD and select overlapping editions; an edition may
start before the lower bound if it ends within the interval.

``get_festivals_page`` returns one page. ``list_festivals`` fetches up to five
pages of 25 records by default. Check ``table.attrs["collection"]`` for the
reported total, pages processed, stop reason, and completeness. Cached pages
also count toward ``pages_processed``. A changing catalogue can affect totals.

Collect lineups
-----------------

.. code-block:: python

   edition = fb.get_festival("parookaville-2026")
   batch = fb.get_lineups(["parookaville-2026", "nature-one-2026"])
   lineup = batch["lineup"]
   print(batch["editions"])
   print(batch["failures"])
   print(batch["summary"])

The detail function returns a dictionary preserving the nested artist and FAQ
records. The batch accepts a list or tuple of slugs. Duplicate slugs are
looked up once; more than ``max_festivals`` unique inputs raises ``ValueError``
before any request. The default is ten editions.

The batch result contains:

* ``lineup``: one row per festival ID and artist ID pair, with original names,
  edition dates, country, event status, artist slug, and artist URL.
* ``editions``: a row for every unique input, with status ``ok``,
  ``empty_lineup``, ``failed``, or ``not_requested``.
* ``failures``: unsuccessful inputs, safe error messages, and ``attempted``.
  An attempted lookup may use the cache rather than the network.
* ``summary``: counts of inputs, unique slugs, successes, failures, and skipped
  entries. Its ``complete`` means all requested lookups succeeded, not that
  every published lineup is complete.

An empty lineup is reported separately from a failed lookup. Ordinary failures
allow the batch to continue; rate or waiting limits stop it and mark the rest
``not_requested``. See :doc:`api` for response validation details.

Search and count
------------------

.. code-block:: python

   matches = fb.search_artist(lineup, "charlotte de witte", exact=True)
   counts = fb.count_artist_appearances(lineup)

Search ignores case and repeated whitespace and normalizes B2B spellings.
By default it uses a literal substring, not a regular expression.
The output retains the source names and adds ``artist_name_normalized``.
Normalization can also be called without an API request:

.. code-block:: pycon

   >>> fb.normalize_artist_name("  DJ X  B 2 B  DJ Y  ")
   'dj x b2b dj y'

Counts use distinct festival IDs for each artist ID, with the first observed
name as the display name. Different IDs stay separate, and B2B acts are not
split. Counts describe this sample, not popularity or confirmed performances.

Errors and cache
------------------

Invalid local arguments raise ``ValueError``. Request and response errors raise
``fb.FestivalbeatsError``. Do not repeatedly rerun a failed query to bypass a
rate limit. See :doc:`limits` for timeouts, retry limits, and caching.

.. code-block:: python

   try:
       edition = fb.get_festival("example-edition-2027")
   except fb.FestivalbeatsError as error:
       print(error)

   fb.clear_cache()

``clear_cache`` does not reset request history or cooldowns. The notebook
includes offline examples for 404, empty lineups, and a long 429 wait.

Develop and build documentation
---------------------------------

.. code-block:: bash

   uv run pytest
   uv run sphinx-build -W --keep-going -b html docs docs/_build/html

Open ``docs/_build/html/index.html``. Tests use invented responses and a fake
clock, with real HTTP blocked. Documentation imports the installed package;
no source-path modification is needed.
