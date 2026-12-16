from datetime import datetime, timedelta

import pytest

from tablecall.ops import approve
from tablecall.questions import window
from tablecall.store import DAY, PLACES, SF


def test_business_onboarding_rejects_invalid_data(store):
    place = next(iter(PLACES))
    for num in ("+18005550199", "not a number", "+14155550101", "911"):
        with pytest.raises(ValueError):
            approve(
                store,
                place,
                num,
                "https://restaurant.invalid",
                "local fixture reference",
                [],
                "15:00",
                "16:00",
                "12345",
            )
    assert not store.path.joinpath("media").exists()


def test_scheduling_across_dst():
    # Noon local is 23, not 24, hours away on spring-forward night.
    now = datetime(2026, 3, 7, 12, tzinfo=SF)
    r = dict(expires=now.timestamp() + DAY * 3, opens=720, closes=780, days="6", optout=0)
    assert window(r, int(now.timestamp())) == int((now + timedelta(days=1)).timestamp())
    r["expires"] = now.timestamp() + 3600
    assert not window(r, int(now.timestamp()))


def test_production_key_guard(monkeypatch):
    import secrets

    from tablecall.calls import origin
    from tablecall.store import Store

    monkeypatch.delenv("TABLECALL_KEY")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://example.invalid")
    assert origin() == "https://example.invalid"
    with pytest.raises(RuntimeError):
        Store()
    monkeypatch.setenv("TABLECALL_SECRET", secrets.token_hex(32))
    s = Store()
    assert Store().unpack({"payload": s.pack("ok")}) == "ok"
    monkeypatch.setenv("TABLECALL_SECRET", secrets.token_hex(32))
    with pytest.raises(RuntimeError):
        Store()
