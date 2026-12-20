"""app/config.js is generated from .env values and must never carry anything but the public anon key."""
from __future__ import annotations

import base64
import json

import pytest

from worker import write_config as wc

URL = "https://dabtuegtunxzbuwxmuyf.supabase.co"


def fake_jwt(role: str) -> str:
    def part(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")

    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'role': role, 'ref': 'x'})}.c2lnbmF0dXJl"


def test_renders_a_config_with_only_url_and_anon_key() -> None:
    text = wc.render(URL, fake_jwt("anon"))

    assert text.startswith("window.KIRANA_CONFIG = ")
    assert URL in text
    assert set(json.loads(text.split("=", 1)[1].strip().rstrip(";")).keys()) == {"SUPABASE_URL", "SUPABASE_ANON_KEY"}


def test_a_service_role_key_is_refused() -> None:
    with pytest.raises(wc.ConfigWriteError, match="anon"):
        wc.render(URL, fake_jwt("service_role"))


def test_a_value_that_is_not_a_jwt_is_refused() -> None:
    with pytest.raises(wc.ConfigWriteError, match="JWT"):
        wc.render(URL, "not-a-token")


def test_a_url_that_is_not_https_supabase_is_refused() -> None:
    with pytest.raises(wc.ConfigWriteError, match="SUPABASE_URL"):
        wc.render("http://dabtuegtunxzbuwxmuyf.supabase.co", fake_jwt("anon"))
    with pytest.raises(wc.ConfigWriteError, match="SUPABASE_URL"):
        wc.render("https://example.com", fake_jwt("anon"))


def test_main_writes_the_file_from_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", fake_jwt("anon"))
    target = tmp_path / "config.js"

    code = wc.main(["--out", str(target)])

    assert code == 0
    assert URL in target.read_text()


def test_main_leaves_the_file_alone_when_the_key_is_unusable(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_ANON_KEY", fake_jwt("service_role"))
    target = tmp_path / "config.js"
    target.write_text("keep me")

    code = wc.main(["--out", str(target)])

    assert code == 1
    assert target.read_text() == "keep me"


def test_a_publishable_key_in_the_new_format_is_accepted() -> None:
    key = "sb_publishable_" + "A" * 30
    assert key in wc.render("https://abc.supabase.co", key)


@pytest.mark.parametrize("key", ["sb_secret_" + "A" * 30, "sb_publishable_", "sb_publishable_has space"])
def test_secret_or_malformed_new_style_keys_are_refused(key: str) -> None:
    with pytest.raises(wc.ConfigWriteError):
        wc.render("https://abc.supabase.co", key)
