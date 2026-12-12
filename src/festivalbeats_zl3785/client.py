"""Query the Festivalbeats public API."""

from collections import deque
from copy import deepcopy
from datetime import date
import time
import re

import pandas as pd
import requests

BASE_URL = "https://festivalbeats.de/api/v1/public"
FESTIVAL_COLUMNS = [
    "id", "name", "slug", "category", "date_start", "date_end",
    "event_status", "city", "region", "country", "latitude", "longitude",
    "price_min", "price_max", "url",
]


class FestivalbeatsError(Exception):
    """A request to Festivalbeats could not be completed.

    stop_batch is True when a batch should stop issuing further requests.
    """

    def __init__(self, message, *, stop_batch=False):
        super().__init__(message)
        self.stop_batch = stop_batch


# The shared state covers requests made by this package in one Python process.
# Other programs on the same IP can still consume the server's quota.
_REQUEST_TIMES = deque()
_CACHE = {}
_BLOCKED_UNTIL = 0.0
MIN_INTERVAL = 3.1
HOURLY_LIMIT = 200
CACHE_TTL = 300
MAX_RETRIES = 2
MAX_WAIT = 30


def clear_cache():
    """Clear cached responses without resetting request limits."""
    _CACHE.clear()


def _request_json(path, params, timeout):
    global _BLOCKED_UNTIL
    key = (path, tuple(sorted(params.items())))
    now = time.monotonic()
    cached = _CACHE.get(key)
    if cached and now - cached[0] < CACHE_TTL:
        return deepcopy(cached[1])
    waited = 0.0
    for attempt in range(MAX_RETRIES + 1):
        now = time.monotonic()
        while _REQUEST_TIMES and now - _REQUEST_TIMES[0] >= 3600:
            _REQUEST_TIMES.popleft()
        if len(_REQUEST_TIMES) >= HOURLY_LIMIT:
            raise FestivalbeatsError("Local hourly request budget reached. Try again later.", stop_batch=True)
        delay = max(0.0, _BLOCKED_UNTIL - now)
        if _REQUEST_TIMES:
            delay = max(delay, MIN_INTERVAL - (now - _REQUEST_TIMES[-1]))
        if waited + delay > MAX_WAIT:
            raise FestivalbeatsError("Required wait exceeds the 30-second waiting limit. Try again later.", stop_batch=True)
        if delay > 0:
            time.sleep(delay)
            waited += delay
        # Failed requests and retries also consume the request budget.
        _REQUEST_TIMES.append(time.monotonic())
        try:
            response = requests.get(
                BASE_URL + path, params=params, timeout=timeout,
                headers={"Accept": "application/json", "User-Agent": "festivalbeats-zl3785/0.1.0"},
            )
        except requests.exceptions.RequestException:
            if attempt < MAX_RETRIES:
                continue
            raise FestivalbeatsError("Could not reach Festivalbeats. Check your connection or try again later.") from None

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            # The API documents Retry-After as a number of seconds.
            seconds = int(retry_after) if retry_after and retry_after.isdigit() else 60
            seconds = max(seconds, 1)
            _BLOCKED_UNTIL = max(_BLOCKED_UNTIL, time.monotonic() + seconds)
            if attempt < MAX_RETRIES and waited + seconds <= MAX_WAIT:
                continue
            raise FestivalbeatsError(
                f"Festivalbeats rate limit reached. Retry after {seconds} seconds; automatic waiting or retry limit reached.",
                stop_batch=True,
            )
        if response.status_code in (500, 502, 503, 504) and attempt < MAX_RETRIES:
            continue
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError:
            if response.status_code == 422:
                message = "Festivalbeats rejected the query parameters (HTTP 422)."
            elif response.status_code == 404:
                message = "Festival edition not found (HTTP 404)."
            else:
                message = f"Festivalbeats returned HTTP {response.status_code}."
            raise FestivalbeatsError(message) from None
        try:
            payload = response.json()
        except ValueError:
            raise FestivalbeatsError("Festivalbeats returned invalid JSON.") from None
        if not isinstance(payload, dict):
            raise FestivalbeatsError("Festivalbeats returned an unexpected response structure.")
        _CACHE[key] = (time.monotonic(), deepcopy(payload))
        return payload


def _date_filters(start_date, end_date):
    params = {}
    parsed = {}
    for name, value, api_name in [("start_date", start_date, "von"), ("end_date", end_date, "bis")]:
        if value is not None:
            try:
                parsed[name] = date.fromisoformat(value)
                if parsed[name].isoformat() != value:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValueError(f"{name} must use YYYY-MM-DD format.") from None
            params[api_name] = value
    if start_date is not None and end_date is not None:
        if parsed["start_date"] > parsed["end_date"]:
            raise ValueError("start_date must not be after end_date.")
    return params


def get_festivals_page(
    country=None,
    category=None,
    include_past=False,
    page=1,
    per_page=10,
    timeout=10,
    start_date=None,
    end_date=None,
):
    """Get one page of festival editions as a DataFrame.

    Parameters
    ----------
    country : str or None
        Two-letter country code, such as "DE".
    category : str or None
        One of "electronic", "90s", "2000s", or "mixed".
    include_past : bool
        Include past editions when True.
    page : int
        Page number, starting at 1.
    per_page : int
        Number of editions per page, from 1 to 100.
    timeout : float
        Positive request timeout in seconds, for each attempt.
    start_date, end_date : str or None
        YYYY-MM-DD bounds. The API selects editions overlapping this interval.

    Returns
    -------
    pandas.DataFrame
        One row per edition. Pagination metadata is in
        ``result.attrs["pagination"]``. This function fetches only one page.
        Uses the shared cache and request limits; see the usage documentation.
        Missing prices mean unknown, rather than free. Currency depends
        on the event country, so prices are not directly comparable.

    Examples
    --------
    >>> from festivalbeats_zl3785 import get_festivals_page
    >>> festivals = get_festivals_page(country="DE", per_page=3)
    >>> festivals[["name", "date_start"]]  # doctest: +SKIP
    """
    if type(page) is not int or page < 1:
        raise ValueError("page must be a positive integer.")
    if type(per_page) is not int or not 1 <= per_page <= 100:
        raise ValueError("per_page must be an integer from 1 to 100.")
    if not isinstance(include_past, bool):
        raise ValueError("include_past must be True or False.")
    _validate_timeout(timeout)
    if category is not None and category not in ("electronic", "90s", "2000s", "mixed"):
        raise ValueError("category must be electronic, 90s, 2000s, or mixed.")
    if country is not None:
        if not isinstance(country, str) or len(country.strip()) != 2:
            raise ValueError("country must be a two-letter country code.")
        country = country.strip().upper()
        if not country.isascii() or not country.isalpha():
            raise ValueError("country must be a two-letter country code.")

    params = {"page": page, "per_page": per_page, "include_past": int(include_past)}
    if country is not None:
        params["land"] = country
    if category is not None:
        params["kategorie"] = category

    params.update(_date_filters(start_date, end_date))
    payload = _request_json("/festivals", params, timeout)
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise FestivalbeatsError("Festivalbeats returned an unexpected response structure.")
    if not all(isinstance(record, dict) for record in payload["data"]):
        raise FestivalbeatsError("Festivalbeats returned an invalid festival record.")

    festivals = pd.DataFrame(payload["data"]).reindex(columns=FESTIVAL_COLUMNS)
    for column in ["date_start", "date_end"]:
        festivals[column] = pd.to_datetime(festivals[column], errors="coerce")
    for column in ["latitude", "longitude", "price_min", "price_max"]:
        festivals[column] = pd.to_numeric(festivals[column], errors="coerce")
    festivals.attrs["pagination"] = payload.get("meta", {})
    return festivals


def list_festivals(
    country=None,
    category=None,
    include_past=False,
    start_date=None,
    end_date=None,
    per_page=25,
    max_pages=5,
    timeout=10,
):
    """Get a bounded sequence of festival pages as one DataFrame.

    Parameters
    ----------
    country, category, include_past, start_date, end_date, timeout
        Query options accepted by get_festivals_page. Date filtering is
        performed by the API, using overlapping event date ranges.
    per_page : int
        Editions per page (1 to 100), default 25.
    max_pages : int
        Maximum number of pages, starting at page 1, default 5.

    Returns
    -------
    pandas.DataFrame
        One row per festival ID. ``result.attrs["collection"]`` records
        pages processed, reported total, stop reason, and whether the
        result is complete. A partial result is never silently marked complete.
        Page counts include cached pages, not just network requests.
        If a request fails, the function raises FestivalbeatsError rather
        than returning an unmarked partial result.

    Examples
    --------
    >>> from festivalbeats_zl3785 import list_festivals
    >>> festivals = list_festivals(country="DE", max_pages=2)
    >>> festivals.attrs["collection"]["pages_processed"]  # doctest: +SKIP
    """
    if type(max_pages) is not int or max_pages < 1:
        raise ValueError("max_pages must be a positive integer.")
    frames = []
    total = None
    last_page = None
    reason = "max_pages"
    for page in range(1, max_pages + 1):
        frame = get_festivals_page(
            country=country, category=category, include_past=include_past,
            page=page, per_page=per_page, timeout=timeout,
            start_date=start_date, end_date=end_date,
        )
        meta = frame.attrs.get("pagination")
        if not isinstance(meta, dict):
            raise FestivalbeatsError("Festivalbeats returned invalid pagination metadata.")
        last_page = meta.get("last_page")
        total = meta.get("total")
        if type(last_page) is not int or last_page < 1 or type(total) is not int or total < 0:
            raise FestivalbeatsError("Festivalbeats returned invalid pagination metadata.")
        if meta.get("current_page") != page:
            raise FestivalbeatsError("Festivalbeats returned the wrong page number.")
        if not frame.empty and (frame["id"].isna().any() or frame["id"].duplicated().any()):
            raise FestivalbeatsError("Festivalbeats returned missing or repeated edition IDs.")
        frame.attrs = {}
        frames.append(frame)
        if frame.empty:
            reason = "empty_page"
            break
        if page >= last_page:
            reason = "last_page"
            break
    nonempty = [frame for frame in frames if not frame.empty]
    result = pd.concat(nonempty, ignore_index=True) if nonempty else frames[0].copy()
    # An edition can move between pages if the live catalogue changes.
    result = result.drop_duplicates(subset="id", keep="first").reset_index(drop=True)
    complete = reason in ("last_page", "empty_page") and len(result) == total
    result.attrs["collection"] = {
        "pages_processed": len(frames), "records_returned": len(result),
        "api_total": total, "last_page": last_page, "complete": complete,
        "truncated": reason == "max_pages", "stop_reason": reason,
    }
    return result


LINEUP_COLUMNS = [
    "festival_id", "festival_name", "festival_slug", "date_start", "date_end",
    "country", "event_status", "artist_id", "artist_name", "artist_slug", "artist_url",
]


def _validate_timeout(timeout):
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("timeout must be a positive finite number.")
    if not 0 < timeout < float("inf"):
        raise ValueError("timeout must be a positive finite number.")


def _validate_slug(slug):
    if not isinstance(slug, str) or len(slug) > 200:
        raise ValueError("slug must be an edition slug from the festival list.")
    if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) is None:
        raise ValueError("slug must contain lowercase letters, digits, and separating hyphens.")


def get_festival(slug, timeout=10):
    """Get one festival edition, including its published lineup.

    Parameters
    ----------
    slug : str
        Edition slug returned by a list query, such as "parookaville-2026".
    timeout : float
        Positive timeout in seconds per request attempt.

    Returns
    -------
    dict
        Edition fields, including nested artists and FAQs. An empty artist
        list means no lineup entries were returned. Uses shared request controls.

    Raises
    ------
    ValueError
        An argument is invalid.
    FestivalbeatsError
        The request fails or required edition or artist fields are invalid.

    Examples
    --------
    >>> from festivalbeats_zl3785 import get_festival
    >>> edition = get_festival("parookaville-2026")
    >>> edition["name"]  # doctest: +SKIP
    """
    _validate_slug(slug)
    _validate_timeout(timeout)
    payload = _request_json("/festivals/" + slug, {}, timeout)
    edition = payload.get("data")
    if not isinstance(edition, dict):
        raise FestivalbeatsError("Festivalbeats returned an invalid edition response.")
    if type(edition.get("id")) is not int or not isinstance(edition.get("name"), str):
        raise FestivalbeatsError("Festivalbeats returned invalid edition identity fields.")
    if edition.get("slug") != slug:
        raise FestivalbeatsError("Festivalbeats returned a different edition slug.")
    artists = edition.get("artists")
    if not isinstance(artists, list):
        raise FestivalbeatsError("Festivalbeats returned a missing or invalid lineup.")
    for artist in artists:
        if not isinstance(artist, dict):
            raise FestivalbeatsError("Festivalbeats returned an invalid artist record.")
        if type(artist.get("id")) is not int:
            raise FestivalbeatsError("Festivalbeats returned a missing or invalid artist ID.")
        if not isinstance(artist.get("name"), str) or not artist["name"].strip():
            raise FestivalbeatsError("Festivalbeats returned a missing or invalid artist name.")
    return edition


def get_lineups(slugs, max_festivals=10, timeout=10):
    """Build lineup and outcome tables for a small batch of festival editions.

    Parameters
    ----------
    slugs : list or tuple of str
        Edition slugs. Repeated slugs are requested only once, in input order.
    max_festivals : int
        Maximum unique editions accepted, default 10. Larger batches raise
        ValueError before making any requests; the batch is not silently cut.
    timeout : float
        Positive timeout in seconds per request attempt.

    Returns
    -------
    dict
        ``lineup`` is a DataFrame with one row per festival ID and artist ID
        pair. ``editions`` records every unique input slug with an outcome of
        ok, empty_lineup, failed, or not_requested. ``failures`` lists unsuccessful
        slugs, safe error messages, and whether a lookup was attempted.
        A lookup can use the cache, so attempted does not mean a network call.
        ``summary`` reports input, success, failure, and skipped counts.

    Notes
    -----
    Ordinary failures allow the batch to continue. Request or waiting limits
    stop it and mark remaining editions not_requested. Original names and B2B
    acts are preserved. Missing artist IDs fail the edition. Listings do not
    confirm performances; empty or missing lineups add no appearances.

    Examples
    --------
    >>> from festivalbeats_zl3785 import get_lineups
    >>> result = get_lineups(["parookaville-2026"])
    >>> result["lineup"].head()  # doctest: +SKIP
    """
    if not isinstance(slugs, (list, tuple)):
        raise ValueError("slugs must be a list or tuple of edition slugs.")
    if type(max_festivals) is not int or max_festivals < 1:
        raise ValueError("max_festivals must be a positive integer.")
    _validate_timeout(timeout)
    unique_slugs = []
    for slug in slugs:
        _validate_slug(slug)
        if slug not in unique_slugs:
            unique_slugs.append(slug)
    if len(unique_slugs) > max_festivals:
        raise ValueError("Too many unique editions. Reduce the batch or adjust max_festivals.")

    rows = []
    outcomes = []
    failures = []
    stopped = False
    for slug in unique_slugs:
        if stopped:
            message = "Not requested because the batch reached a request or waiting limit."
            failures.append({"slug": slug, "error": message, "attempted": False})
            outcomes.append({"slug": slug, "festival_id": None, "festival_name": None,
                             "status": "not_requested", "artist_count": None})
            continue
        try:
            edition = get_festival(slug, timeout=timeout)
        except FestivalbeatsError as error:
            failures.append({"slug": slug, "error": str(error), "attempted": True})
            outcomes.append({"slug": slug, "festival_id": None, "festival_name": None,
                             "status": "failed", "artist_count": None})
            stopped = error.stop_batch
            continue
        artists = edition["artists"]
        seen = set()
        for artist in artists:
            if artist["id"] in seen:
                continue
            seen.add(artist["id"])
            rows.append({
                "festival_id": edition["id"], "festival_name": edition["name"],
                "festival_slug": slug, "date_start": edition.get("date_start"),
                "date_end": edition.get("date_end"), "country": edition.get("country"),
                "event_status": edition.get("event_status"), "artist_id": artist["id"],
                "artist_name": artist["name"], "artist_slug": artist.get("slug"),
                "artist_url": artist.get("url"),
            })
        outcomes.append({"slug": slug, "festival_id": edition["id"],
                         "festival_name": edition["name"],
                         "status": "ok" if artists else "empty_lineup", "artist_count": len(seen)})
    lineup = pd.DataFrame(rows, columns=LINEUP_COLUMNS)
    lineup = lineup.drop_duplicates(subset=["festival_id", "artist_id"]).reset_index(drop=True)
    for column in ["date_start", "date_end"]:
        lineup[column] = pd.to_datetime(lineup[column], errors="coerce")
    editions = pd.DataFrame(outcomes, columns=["slug", "festival_id", "festival_name", "status", "artist_count"])
    for column in ["festival_id", "artist_count"]:
        editions[column] = editions[column].astype("Int64")
    failure_table = pd.DataFrame(failures, columns=["slug", "error", "attempted"])
    failure_table["attempted"] = failure_table["attempted"].astype(bool)
    return {"lineup": lineup, "editions": editions, "failures": failure_table,
            "summary": {"input_count": len(slugs), "unique_count": len(unique_slugs),
                        "succeeded": sum(item["status"] in ("ok", "empty_lineup") for item in outcomes),
                        "failed": sum(item["status"] == "failed" for item in outcomes),
                        "not_requested": sum(item["status"] == "not_requested" for item in outcomes),
                        "complete": not failures}}
