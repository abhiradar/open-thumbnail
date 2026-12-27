"""Environment diagnostics and Playwright browser channel detection."""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parent / "templates" / "fonts"
CORE_PACKAGES = ("typer", "pillow", "numpy", "playwright")
OPTIONAL_PACKAGES = ("cv2", "rembg", "google.genai", "openai")
API_KEY_VARS = ("GEMINI_API_KEY", "OPENAI_API_KEY", "PEXELS_API_KEY")

BROWSER_INSTALL_HINT = (
    "Install Google Chrome or Microsoft Edge, OR run: playwright install chromium"
)


def detect_browser_channel(
    probe_fn: Callable[[str | None], bool] | None = None,
) -> dict[str, object]:
    """Detect the best available browser channel in order: chrome -> msedge -> chromium (single Playwright session)."""
    candidates: list[tuple[str | None, str]] = [
        ("chrome", "system-chrome"),
        ("msedge", "system-edge"),
        (None, "playwright-chromium"),
    ]
    checked: list[str] = []

    if probe_fn is not None:
        for channel, source in candidates:
            label = channel if channel is not None else "chromium"
            checked.append(label)
            if probe_fn(channel):
                return {
                    "available": True,
                    "channel": channel,
                    "source": source,
                    "checked": checked,
                    "install_hint": None,
                }
    else:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                for channel, source in candidates:
                    label = channel if channel is not None else "chromium"
                    checked.append(label)
                    kwargs: dict[str, object] = {"headless": True}
                    if channel is not None:
                        kwargs["channel"] = channel
                    try:
                        browser = p.chromium.launch(**kwargs)
                        browser.close()
                        return {
                            "available": True,
                            "channel": channel,
                            "source": source,
                            "checked": checked,
                            "install_hint": None,
                        }
                    except Exception:
                        continue
        except Exception:
            checked = [ch if ch is not None else "chromium" for ch, _ in candidates]

    return {
        "available": False,
        "channel": None,
        "source": "none",
        "checked": checked,
        "install_hint": BROWSER_INSTALL_HINT,
    }


def _check_package(dist_name: str, import_name: str | None = None) -> dict[str, object]:
    target = import_name or dist_name
    try:
        importlib.import_module(target)
        installed = True
    except Exception:
        installed = False

    version: str | None = None
    if installed:
        for candidate in (dist_name, target):
            try:
                version = importlib.metadata.version(candidate)
                break
            except importlib.metadata.PackageNotFoundError:
                continue

    return {"installed": installed, "version": version}


def run_doctor(*, probe_browser: bool = True) -> dict[str, object]:
    """Inspect runtime dependencies, browsers, bundled fonts, optional tools, and API key flags."""
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    core_map = {
        "typer": "typer",
        "pillow": "PIL",
        "numpy": "numpy",
        "playwright": "playwright",
    }
    core_packages = {dist: _check_package(dist, mod) for dist, mod in core_map.items()}

    if probe_browser:
        browser = detect_browser_channel()
    else:
        browser = {
            "available": None,
            "channel": None,
            "source": "skipped",
            "checked": [],
            "install_hint": BROWSER_INSTALL_HINT,
        }

    woff2_files = sorted(p.name for p in FONTS_DIR.glob("*.woff2")) if FONTS_DIR.exists() else []
    ofl_files = sorted(p.name for p in FONTS_DIR.glob("OFL-*.txt")) if FONTS_DIR.exists() else []

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    optional_tools: dict[str, object] = {
        "ffmpeg": {"installed": ffmpeg_path is not None, "path": ffmpeg_path},
        "ffprobe": {"installed": ffprobe_path is not None, "path": ffprobe_path},
        "opencv": _check_package("opencv-python-headless", "cv2"),
        "rembg": _check_package("rembg", "rembg"),
        "google-genai": _check_package("google-genai", "google.genai"),
        "openai": _check_package("openai", "openai"),
    }

    api_keys_present = {name: bool(os.environ.get(name, "").strip()) for name in API_KEY_VARS}

    return {
        "python": {
            "version": py_ver,
            "ok": sys.version_info >= (3, 10),
        },
        "core_packages": core_packages,
        "browser": browser,
        "fonts": {
            "bundled_dir": str(FONTS_DIR),
            "files": woff2_files,
            "licenses": ofl_files,
            "ok": len(woff2_files) >= 3,
        },
        "optional_tools": optional_tools,
        "api_keys_present": api_keys_present,
    }


def format_doctor_report(report: dict[str, object]) -> str:
    """Format doctor diagnostic dict into a concise human-readable report."""
    lines: list[str] = ["open-thumbnail doctor", "=" * 40]
    py = report["python"]
    assert isinstance(py, dict)
    py_status = "OK" if py.get("ok") else "FAIL (requires >=3.10)"
    lines.append(f"Python: {py.get('version')} [{py_status}]")

    lines.append("\nCore packages:")
    core = report["core_packages"]
    assert isinstance(core, dict)
    for name, info in core.items():
        if isinstance(info, dict) and info.get("installed"):
            lines.append(f"  [OK] {name} ({info.get('version') or 'installed'})")
        else:
            lines.append(f"  [MISSING] {name}")

    lines.append("\nBrowser engine (Playwright):")
    browser = report["browser"]
    assert isinstance(browser, dict)
    avail = browser.get("available")
    if avail is True:
        ch = browser.get("channel") or "bundled chromium"
        lines.append(f"  [OK] {browser.get('source')} (channel={ch})")
    elif avail is False:
        lines.append("  [MISSING] No Chromium-family browser detected.")
        lines.append(f"  Fix: {browser.get('install_hint') or BROWSER_INSTALL_HINT}")
    else:
        lines.append("  [SKIPPED] Browser launch probe skipped.")

    lines.append("\nBundled SIL OFL fonts:")
    fonts = report["fonts"]
    assert isinstance(fonts, dict)
    files = fonts.get("files") or []
    status = "OK" if fonts.get("ok") else "MISSING"
    lines.append(f"  [{status}] {len(files)} .woff2 files in {fonts.get('bundled_dir')}")

    lines.append("\nOptional tools:")
    opt = report["optional_tools"]
    assert isinstance(opt, dict)
    for name, info in opt.items():
        if isinstance(info, dict):
            tag = "OK" if info.get("installed") else "optional / not installed"
            lines.append(f"  [{tag}] {name}")

    lines.append("\nBYO API keys (presence only, values never displayed):")
    keys = report["api_keys_present"]
    assert isinstance(keys, dict)
    for key_name, present in keys.items():
        lines.append(f"  [{'SET' if present else 'not set'}] {key_name}")

    return "\n".join(lines)
