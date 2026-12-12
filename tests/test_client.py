import pandas as pd
import pytest
import requests
import responses

from festivalbeats_zl3785 import FestivalbeatsError, get_festivals_page

URL = "https://festivalbeats.de/api/v1/public/festivals"


@responses.activate
def test_page_parameters_and_table():
    responses.get(URL, json={
        "data": [{"id": 1, "name": "Example Festival", "slug": "example-2027",
                  "date_start": "2027-06-01", "date_end": "2027-06-02",
                  "price_min": None, "latitude": "51.5"}],
        "meta": {"current_page": 2, "last_page": 3, "total": 25},
        "links": {},
    })
    result = get_festivals_page(country=" de ", category="electronic", page=2)
    request = responses.calls[0].request
    assert "land=DE" in request.url and "page=2" in request.url
    assert result.loc[0, "date_start"] == pd.Timestamp("2027-06-01")
    assert pd.isna(result.loc[0, "price_min"])
    assert result.loc[0, "latitude"] == 51.5
    assert result.attrs["pagination"]["total"] == 25
    assert "artists" not in result.columns


@responses.activate
def test_empty_page_keeps_columns():
    responses.get(URL, json={"data": [], "meta": {"total": 0}, "links": {}})
    result = get_festivals_page()
    assert result.empty and "date_start" in result.columns


@pytest.mark.parametrize("kwargs", [
    {"page": 0}, {"page": True}, {"per_page": 101},
    {"country": "Germany"}, {"category": "unknown"},
    {"timeout": 0}, {"timeout": float("nan")}, {"include_past": "false"},
])
@responses.activate
def test_invalid_arguments_do_not_request(kwargs):
    with pytest.raises(ValueError):
        get_festivals_page(**kwargs)
    assert len(responses.calls) == 0


@pytest.mark.parametrize("status, message", [(422, "parameters"), (429, "Retry after 12"), (503, "HTTP 503")])
@responses.activate
def test_http_errors(status, message):
    responses.get(URL, status=status, headers={"Retry-After": "12"})
    with pytest.raises(FestivalbeatsError, match=message):
        get_festivals_page()


@responses.activate
def test_timeout():
    responses.get(URL, body=requests.exceptions.Timeout("test timeout"))
    with pytest.raises(FestivalbeatsError, match="Could not reach"):
        get_festivals_page()


@pytest.mark.parametrize("body", ["not json", '{"data": null}', '{"data": [1]}'])
@responses.activate
def test_invalid_response(body):
    responses.get(URL, body=body, status=200)
    with pytest.raises(FestivalbeatsError):
        get_festivals_page()
