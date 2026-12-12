Source and limitations
========================

Upstream service
------------------

Data comes from `festivalbeats.de <https://festivalbeats.de/en>`_. Consult its
`API guide <https://festivalbeats.de/en/api-documentation>`_ and
`OpenAPI specification <https://festivalbeats.de/api/openapi.json>`_. The
service is free and requires no key. Descriptions can be German. This package
is not affiliated with or endorsed by the provider.

The service allows 20 requests per minute and 200 per hour per IP, requests
caching, and prohibits bulk scraping. Use bounded, targeted queries, not
whole-catalogue downloads.

Request controls
------------------

* Network attempts are at least 3.1 seconds apart.
* A rolling 200-attempt hourly budget includes failures and retries.
* Successful JSON responses are cached in memory for five minutes.
* The default timeout is ten seconds per attempt. There are at most two
  retries for request failures, selected 5xx responses, and eligible 429s.
* HTTP 429 respects a numeric ``Retry-After`` in seconds; absent or invalid
  values use 60 seconds. Total deliberate waiting is capped at 30 seconds
  per lookup. Excessive waits or exhausted retries raise an error. Network
  request time is additional; the timeout is not an overall batch deadline.

Controls are shared only within a single Python process. Other processes and
users sharing the same IP may consume the server quota. Use calls sequentially;
this implementation is not designed for concurrent threads. Cache entries and
request history are lost on interpreter restart. Do not use restarts or
multiple processes to evade upstream limits.

Data interpretation
---------------------

An edition is a specific occurrence of a festival, not its whole series.
Missing prices mean unknown rather than free, and currencies depend on the
country. Catalogue approval does not confirm that an event happened; even a
past edition may still be marked scheduled. Artist listings may be incomplete.
Sample counts cannot establish popularity or actual performance counts.

Existing clients and contribution
-----------------------------------

Searches on December 9, 2026 checked the PyPI project-name index and GitHub
queries for ``festivalbeats``, ``festivalbeats language:Python``, and
``"festivalbeats.de" in:readme``. No Python client was found; a same-name
TypeScript repository was found. These searches cannot exclude an unindexed
or differently named client.

This package adds Python query functions, bounded pagination and batches,
shared request controls, tidy lineup tables, and artist-name search and
sample-level counts to the provider's HTTP API.

License
---------

The package's code is MIT-licensed. The code license does not cover upstream
data, editorial text, or images. Retain source attribution when showing data
and check upstream terms before redistributing it. The package does not ship
a full upstream database or an image collection.

.. literalinclude:: ../LICENSE
   :language: text
