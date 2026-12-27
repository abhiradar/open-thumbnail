from __future__ import annotations

from pathlib import Path

from open_thumbnail import doctor


def test_detect_browser_prefers_chrome_over_edge(monkeypatch):
    def fake_probe(channel: str | None) -> bool:
        return channel in {"chrome", "msedge", None}

    result = doctor.detect_browser_channel(probe_fn=fake_probe)
    assert result["available"] is True
    assert result["channel"] == "chrome"
    assert result["source"] == "system-chrome"


def test_detect_browser_falls_back_to_edge_then_chromium():
    edge_result = doctor.detect_browser_channel(probe_fn=lambda ch: ch in {"msedge", None})
    assert edge_result["available"] is True
    assert edge_result["channel"] == "msedge"
    assert edge_result["source"] == "system-edge"

    bundled_result = doctor.detect_browser_channel(probe_fn=lambda ch: ch is None)
    assert bundled_result["available"] is True
    assert bundled_result["channel"] is None
    assert bundled_result["source"] == "playwright-chromium"


def test_detect_browser_reports_missing_when_none_available():
    result = doctor.detect_browser_channel(probe_fn=lambda _ch: False)
    assert result["available"] is False
    assert result["channel"] is None
    assert "playwright install chromium" in str(result["install_hint"])


def test_run_doctor_schema_and_no_secret_leak(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-value-12345")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    report = doctor.run_doctor(probe_browser=False)
    for key in (
        "python",
        "core_packages",
        "browser",
        "fonts",
        "optional_tools",
        "api_keys_present",
    ):
        assert key in report

    assert report["api_keys_present"]["GEMINI_API_KEY"] is True
    assert report["api_keys_present"]["OPENAI_API_KEY"] is False
    rendered = doctor.format_doctor_report(report)
    assert "super-secret-value-12345" not in rendered
    assert "GEMINI_API_KEY" in rendered


def test_format_doctor_report_shows_install_hint_when_browser_missing():
    report = {
        "python": {"version": "3.14.7", "ok": True},
        "core_packages": {"pillow": {"installed": True, "version": "11.0.0"}},
        "browser": {
            "available": False,
            "channel": None,
            "source": "none",
            "install_hint": "Install Chrome/Edge or run: playwright install chromium",
            "checked": ["chrome", "msedge", "chromium"],
        },
        "fonts": {"bundled_dir": str(Path("fonts")), "files": [], "ok": False},
        "optional_tools": {"ffmpeg": {"installed": True, "path": "ffmpeg"}},
        "api_keys_present": {"GEMINI_API_KEY": False, "OPENAI_API_KEY": False},
    }
    output = doctor.format_doctor_report(report)
    assert "playwright install chromium" in output
    assert "MISSING" in output or "missing" in output.lower()
