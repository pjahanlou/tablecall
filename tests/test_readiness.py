import json

import httpx

from ops import readiness
from tablecall.store import PLACES


def test_redacted_checks_do_not_guess_outcomes(store, monkeypatch):
    def forbidden(*a, **kw):
        raise AssertionError("Unexpected HTTP request")

    monkeypatch.setattr(httpx, "get", forbidden)
    monkeypatch.setattr(httpx.Client, "get", forbidden)
    result = readiness.readiness(store, remote=True)
    assert sum(result["deployment"]["historical_listings"].values()) == 100
    assert result["deployment"]["https_worker_directory_and_bio_page"] is None
    assert result["calling"]["owned_voice_number_found"] is None
    assert result["calling"]["attempts"] == 0 and not result["calling"]["enabled_and_configured"]
    assert result["studio"]["signed_out_playback_verified"] is None
    assert result["studio"]["clips_with_insights"] == 0


def test_optional_live_lookups_are_get_only_and_redacted(store, monkeypatch):
    origin = "https://fixture.invalid"
    acct = "AC" + "0" * 32
    number = "+14155550102"
    for k, v in {
        "PUBLIC_ORIGIN": origin,
        "TWILIO_FROM": number,
        "TWILIO_ACCOUNT_SID": acct,
        "TWILIO_AUTH_TOKEN": "test-boundary-only",
    }.items():
        monkeypatch.setenv(k, v)

    def service(client, url, **kw):
        if url.endswith("/ig"):
            return httpx.Response(200, text="Tablecall")
        if url.endswith("/api/bootstrap"):
            return httpx.Response(200, json={"places": [{"id": key} for key in PLACES]})
        assert url == origin + "/health"
        return httpx.Response(200, json={"worker": True})

    def provider(url, **kw):
        assert url.endswith("/IncomingPhoneNumbers.json")
        assert kw["params"] == {"PhoneNumber": number}
        return httpx.Response(
            200,
            json={
                "incoming_phone_numbers": [
                    {"phone_number": number, "account_sid": acct, "capabilities": {"voice": True}}
                ]
            },
        )

    monkeypatch.setattr(httpx.Client, "get", service)
    monkeypatch.setattr(httpx, "get", provider)
    report = readiness.readiness(store, remote=True)
    assert report["deployment"]["https_worker_directory_and_bio_page"]
    assert report["calling"]["owned_voice_number_found"]
    assert not report["calling"]["enabled_and_configured"]
    assert not any(s in json.dumps(report) for s in (number, acct, "test-boundary-only", origin))
