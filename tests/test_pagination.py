import pytest
import responses

import festivalbeats_zl3785.client as client
from festivalbeats_zl3785 import FestivalbeatsError, clear_cache, get_festivals_page, list_festivals

URL = client.BASE_URL + "/festivals"


def page_payload(ids, page, last_page, total):
    return {"data": [{"id": i, "name": f"Festival {i}"} for i in ids],
            "meta": {"current_page": page, "last_page": last_page, "total": total}}


@responses.activate
def test_complete_pages_and_date_filters():
    responses.get(URL, json=page_payload([1, 2], 1, 2, 3))
    responses.get(URL, json=page_payload([3], 2, 2, 3))
    result = list_festivals(per_page=2, start_date="2027-06-01", end_date="2027-06-30")
    assert result["id"].tolist() == [1, 2, 3]
    assert result.attrs["collection"]["complete"] is True
    assert len(responses.calls) == 2
    assert result.attrs["collection"]["stop_reason"] == "last_page"
    assert "von=2027-06-01" in responses.calls[0].request.url
    assert "bis=2027-06-30" in responses.calls[1].request.url
    assert "page=2" in responses.calls[1].request.url


@responses.activate
def test_truncation_is_visible():
    responses.get(URL, json=page_payload([1], 1, 3, 3))
    result = list_festivals(max_pages=1)
    info = result.attrs["collection"]
    assert info["truncated"] and not info["complete"]
    assert info["api_total"] == 3 and info["pages_processed"] == 1
    assert info["stop_reason"] == "max_pages" and len(responses.calls) == 1


@responses.activate
def test_empty_first_page():
    responses.get(URL, json=page_payload([], 1, 1, 0))
    result = list_festivals()
    assert result.empty and result.attrs["collection"]["complete"]
    assert len(responses.calls) == 1


@responses.activate
def test_early_empty_page_is_incomplete():
    responses.get(URL, json=page_payload([1], 1, 3, 3))
    responses.get(URL, json=page_payload([], 2, 3, 3))
    result = list_festivals()
    assert not result.attrs["collection"]["complete"]
    assert result.attrs["collection"]["stop_reason"] == "empty_page"


@responses.activate
def test_overlapping_pages_do_not_duplicate_editions():
    responses.get(URL, json=page_payload([1, 2], 1, 2, 3))
    responses.get(URL, json=page_payload([2, 3], 2, 2, 3))
    result = list_festivals()
    assert result["id"].tolist() == [1, 2, 3]


@responses.activate
def test_later_page_failure_is_not_hidden():
    responses.get(URL, json=page_payload([1], 1, 2, 2))
    responses.get(URL, status=422)
    with pytest.raises(FestivalbeatsError, match="422"):
        list_festivals()


@responses.activate
def test_cached_response_is_independent_and_expires(isolated_requests):
    responses.get(URL, json=page_payload([1], 1, 1, 1))
    first = get_festivals_page()
    first.loc[0, "name"] = "Changed"
    first.attrs["pagination"]["total"] = 999
    second = get_festivals_page()
    assert second.loc[0, "name"] == "Festival 1"
    assert second.attrs["pagination"]["total"] == 1
    assert len(responses.calls) == 1
    isolated_requests[0] += 301
    get_festivals_page()
    assert len(responses.calls) == 2


@responses.activate
def test_cache_clear_keeps_request_budget():
    responses.get(URL, json=page_payload([1], 1, 1, 1))
    get_festivals_page()
    clear_cache()
    get_festivals_page()
    assert len(responses.calls) == 2 and len(client._REQUEST_TIMES) == 2


@responses.activate
def test_request_spacing(isolated_requests, monkeypatch):
    monkeypatch.setattr(client, "MIN_INTERVAL", 3.1)
    responses.get(URL, json=page_payload([1], 1, 2, 2))
    responses.get(URL, json=page_payload([2], 2, 2, 2))
    list_festivals()
    times = list(client._REQUEST_TIMES)
    assert times[1] - times[0] >= 3.1 - 1e-8


@responses.activate
def test_hour_budget_stops_before_request(isolated_requests):
    client._REQUEST_TIMES.extend([isolated_requests[0] - 10] * 200)
    with pytest.raises(FestivalbeatsError, match="hourly"):
        get_festivals_page()
    assert not responses.calls
    isolated_requests[0] += 3600
    responses.get(URL, json=page_payload([], 1, 1, 0))
    assert get_festivals_page().empty


@responses.activate
def test_429_wait_then_success(isolated_requests):
    responses.get(URL, status=429, headers={"Retry-After": "7"})
    responses.get(URL, json=page_payload([], 1, 1, 0))
    start = isolated_requests[0]
    get_festivals_page()
    assert isolated_requests[0] - start == 7
    assert len(client._REQUEST_TIMES) == 2 and len(responses.calls) == 2


@responses.activate
def test_long_retry_after_does_not_sleep_or_request_early(isolated_requests):
    responses.get(URL, status=429, headers={"Retry-After": "120"})
    start = isolated_requests[0]
    with pytest.raises(FestivalbeatsError, match="120"):
        get_festivals_page()
    with pytest.raises(FestivalbeatsError, match="waiting limit"):
        get_festivals_page()
    assert isolated_requests[0] == start and len(responses.calls) == 1


@responses.activate
def test_retries_are_bounded():
    responses.get(URL, status=503)
    with pytest.raises(FestivalbeatsError, match="503"):
        get_festivals_page()
    assert len(responses.calls) == 3


@pytest.mark.parametrize("kwargs", [
    {"max_pages": 0}, {"max_pages": True}, {"start_date": "2027-02-30"},
    {"end_date": "20270601"}, {"start_date": "2027-07-01", "end_date": "2027-06-01"},
])
@responses.activate
def test_bad_filters_do_not_request(kwargs):
    with pytest.raises(ValueError):
        list_festivals(**kwargs)
    assert not responses.calls


@responses.activate
def test_bad_page_metadata_raises():
    responses.get(URL, json=page_payload([1], 2, 2, 2))
    with pytest.raises(FestivalbeatsError, match="wrong page"):
        list_festivals()


@responses.activate
def test_cache_hit_makes_only_one_request():
    responses.get(URL, json=page_payload([1], 1, 1, 1))
    first = get_festivals_page()
    second = get_festivals_page()
    assert first.equals(second)
    assert len(responses.calls) == 1
