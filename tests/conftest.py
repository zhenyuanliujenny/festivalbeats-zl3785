import pytest
import requests

import festivalbeats_zl3785.client as client


@pytest.fixture(autouse=True)
def isolated_requests(monkeypatch):
    client._CACHE.clear()
    client._REQUEST_TIMES.clear()
    monkeypatch.setattr(client, "_BLOCKED_UNTIL", 0.0)
    monkeypatch.setattr(client, "MIN_INTERVAL", 0)

    # Advance a fake clock so Retry-After and cache expiry need no real sleep.
    clock = [10000.0]
    monkeypatch.setattr(client.time, "monotonic", lambda: clock[0])

    def fake_sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr(client.time, "sleep", fake_sleep)

    # responses replaces this method inside mocked tests; real requests fail.
    def block_http(*args, **kwargs):
        raise AssertionError("Real HTTP requests are not allowed in tests.")

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", block_http)
    yield clock
    client._CACHE.clear()
    client._REQUEST_TIMES.clear()
