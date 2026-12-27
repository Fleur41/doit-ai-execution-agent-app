"""A wrong setting stops the server with an error that names it, and never shows a secret."""

import traceback

import pytest
from pydantic import ValidationError

from app.core.config import Settings

SECRETS = {
    "DATABASE_URL": "postgresql+psycopg://doit:hidden-password@db/doit", "JWT_SECRET_KEY": "hidden-jwt-key-" + "x" * 32,
    "SARVAM_API_KEY": "hidden-sarvam-key", "GOOGLE_CLIENT_SECRET": "hidden-google-secret",
}


@pytest.mark.parametrize("setting, value", [
    ("REDIS_URL", None), ("JWT_SECRET_KEY", "hidden-short"), ("SARVAM_TIMEOUT_SECONDS", "hidden-number"),
])
def test_errors_name_the_setting_but_show_no_value(monkeypatch, setting, value):
    for name, secret in SECRETS.items():
        monkeypatch.setenv(name, secret)
    if value is None:
        monkeypatch.delenv(setting)
    else:
        monkeypatch.setenv(setting, value)
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)
    printed = "".join(traceback.format_exception(caught.value))
    assert setting.lower() in printed
    assert "hidden-" not in printed and "input_value" not in printed
