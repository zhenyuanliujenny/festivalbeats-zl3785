import pytest
import responses

from festivalbeats_zl3785 import FestivalbeatsError, get_festival, get_lineups
from festivalbeats_zl3785 import client

BASE = client.BASE_URL + "/festivals/"


def edition(slug="first-2027", festival_id=1, artists=None):
    if artists is None:
        artists = [{"id": 10, "name": "Artist A", "slug": "artist-a", "url": None}]
    return {"data": {"id": festival_id, "name": "Test Festival", "slug": slug,
                     "date_start": "2027-06-01", "date_end": "2027-06-02",
                     "country": "DE", "event_status": "scheduled", "artists": artists}}


@responses.activate
def test_details_preserve_nested_data_and_cache():
    payload = edition()
    responses.get(BASE + "first-2027", json=payload)
    result = get_festival("first-2027")
    assert result["artists"][0]["name"] == "Artist A"
    result["artists"][0]["name"] = "Changed"
    assert get_festival("first-2027")["artists"][0]["name"] == "Artist A"
    assert len(responses.calls) == 1


@responses.activate
def test_batch_deduplicates_inputs_and_artist_ids():
    artists = [{"id": 10, "name": "A B2B B"}, {"id": 10, "name": "A b2b B"},
               {"id": 11, "name": "A B2B B"}]
    responses.get(BASE + "first-2027", json=edition(artists=artists))
    result = get_lineups(["first-2027", "first-2027"])
    assert len(responses.calls) == 1
    assert result["lineup"]["artist_id"].tolist() == [10, 11]
    assert result["lineup"]["artist_name"].tolist() == ["A B2B B", "A B2B B"]
    assert result["editions"].iloc[0]["artist_count"] == 2
    assert result["summary"]["input_count"] == 2 and result["summary"]["unique_count"] == 1


@responses.activate
def test_same_artist_at_two_editions_is_two_rows():
    responses.get(BASE + "first-2027", json=edition())
    responses.get(BASE + "second-2027", json=edition("second-2027", 2))
    result = get_lineups(["first-2027", "second-2027"])
    assert result["lineup"][["festival_id", "artist_id"]].values.tolist() == [[1, 10], [2, 10]]
    assert result["summary"]["complete"]


@responses.activate
def test_empty_lineup_is_success_but_not_an_appearance():
    responses.get(BASE + "first-2027", json=edition(artists=[]))
    result = get_lineups(["first-2027"])
    assert result["lineup"].empty and "artist_id" in result["lineup"].columns
    assert result["editions"].iloc[0]["status"] == "empty_lineup"
    assert result["summary"]["succeeded"] == 1 and result["failures"].empty


@responses.activate
def test_batch_continues_after_404():
    responses.get(BASE + "missing-2027", status=404)
    responses.get(BASE + "first-2027", json=edition())
    result = get_lineups(["missing-2027", "first-2027"])
    assert result["editions"]["status"].tolist() == ["failed", "ok"]
    assert "404" in result["failures"].iloc[0]["error"]
    assert result["summary"]["failed"] == 1 and not result["summary"]["complete"]


@responses.activate
def test_429_can_wait_and_continue(isolated_requests):
    responses.get(BASE + "first-2027", status=429, headers={"Retry-After": "5"})
    responses.get(BASE + "first-2027", json=edition())
    responses.get(BASE + "second-2027", json=edition("second-2027", 2))
    result = get_lineups(["first-2027", "second-2027"])
    assert result["summary"]["succeeded"] == 2
    assert len(responses.calls) == 3 and len(client._REQUEST_TIMES) == 3


@responses.activate
def test_long_429_stops_and_marks_remaining_inputs():
    responses.get(BASE + "first-2027", status=429, headers={"Retry-After": "120"})
    result = get_lineups(["first-2027", "second-2027"])
    assert len(responses.calls) == 1
    assert result["editions"]["status"].tolist() == ["failed", "not_requested"]
    assert result["failures"]["attempted"].tolist() == [True, False]
    assert result["summary"]["not_requested"] == 1


@responses.activate
def test_hour_budget_is_shared_with_batch(isolated_requests):
    client._REQUEST_TIMES.extend([isolated_requests[0] - 20] * 200)
    result = get_lineups(["first-2027", "second-2027"])
    assert not responses.calls
    assert result["editions"]["status"].tolist() == ["failed", "not_requested"]


@responses.activate
def test_missing_lineup_is_failure_not_empty():
    payload = edition()
    del payload["data"]["artists"]
    responses.get(BASE + "first-2027", json=payload)
    result = get_lineups(["first-2027"])
    assert result["editions"].iloc[0]["status"] == "failed"
    assert "lineup" in result["failures"].iloc[0]["error"]


@pytest.mark.parametrize("change", [
    {"id": None}, {"slug": "other-2027"}, {"artists": None},
    {"artists": [1]}, {"artists": [{"name": "A"}]},
    {"artists": [{"id": 1, "name": " "}]},
])
@responses.activate
def test_malformed_details_raise(change):
    payload = edition()
    payload["data"].update(change)
    responses.get(BASE + "first-2027", json=payload)
    with pytest.raises(FestivalbeatsError):
        get_festival("first-2027")


@pytest.mark.parametrize("slug", ["", "../private", "first-2027?x=1", "https://example.com", None])
@responses.activate
def test_invalid_slug_does_not_request(slug):
    with pytest.raises(ValueError):
        get_festival(slug)
    assert not responses.calls


@pytest.mark.parametrize("kwargs", [
    {"slugs": "first-2027"}, {"slugs": ["first-2027", "second-2027"], "max_festivals": 1},
    {"slugs": ["first-2027", "invalid/path"]}, {"slugs": [], "timeout": 0},
])
@responses.activate
def test_invalid_batch_is_checked_before_any_request(kwargs):
    with pytest.raises(ValueError):
        get_lineups(**kwargs)
    assert not responses.calls


@responses.activate
def test_empty_input_returns_consistent_tables():
    result = get_lineups([])
    assert result["lineup"].empty and result["failures"].empty and result["editions"].empty
    assert result["summary"]["complete"] and not responses.calls
