"""All providers are isolated in tests. Never contact a real service."""

import pytest
from cryptography.fernet import Fernet

from tablecall.store import Store


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for name in [
        "IG_USER_ID",
        "IG_ACCESS_TOKEN",
        "IG_USERNAME",
        "IG_VERSION",
        "IG_PUBLISH_EDGE",
        "RENDER_EXTERNAL_URL",
        "CALLS_ENABLED",
        "TWILIO_ACCOUNT_SID",
        "TWILIO_AUTH_TOKEN",
        "PUBLIC_ORIGIN",
        "PUBLISH_ENABLED",
        "BIO_LINK_CONFIRMED",
        "STUDIO_PASSWORD",
    ]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TABLECALL_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


@pytest.fixture
def store():
    return Store()
