"""Offline adapter tests plus SDK-level request checks when extras are installed."""

from __future__ import annotations

import base64
import importlib
import importlib.util
import io
import json
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PIL import Image

from open_thumbnail import providers


@pytest.fixture
def png() -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (32, 18), "blue").save(stream, format="PNG")
    return stream.getvalue()


@pytest.fixture
def clients(monkeypatch):
    gemini, openai = MagicMock(), MagicMock()
    monkeypatch.setitem(sys.modules, "google", SimpleNamespace(genai=gemini))
    monkeypatch.setitem(sys.modules, "openai", openai)
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    return (
        gemini.Client.return_value.__enter__.return_value.models.generate_content,
        openai.OpenAI.return_value.__enter__.return_value.images.generate,
    )


def test_gemini_skips_text_and_reads_inline_bytes(clients, tmp_path, png):
    generate, _ = clients
    parts = [SimpleNamespace(inline_data=None),
             SimpleNamespace(inline_data=SimpleNamespace(data=png, mime_type="image/png"))]
    generate.return_value.candidates = [SimpleNamespace(content=SimpleNamespace(parts=parts))]
    out = providers.generate_background("background", tmp_path / "photo.png")
    assert out.read_bytes() == png
    assert generate.call_args.kwargs["model"] == "gemini-nano-banana-2.1"
    assert generate.call_args.kwargs["config"]["image_config"]["aspect_ratio"] == "16:9"


def test_openai_decodes_and_honors_model_and_format(clients, tmp_path, png):
    _, generate = clients
    generate.return_value.data = [SimpleNamespace(b64_json=base64.b64encode(png).decode())]
    out = providers.generate_background("sky", tmp_path / "sky.jpg", provider="openai", model="custom")
    assert generate.call_args.kwargs["model"] == "custom"
    with Image.open(out) as image:
        assert image.format == "JPEG"
        assert image.size == (32, 18)


@pytest.mark.parametrize("provider", ["gemini", "openai"])
def test_failures_do_not_leak_or_overwrite(clients, tmp_path, provider):
    gemini, openai = clients
    dest = tmp_path / "existing.png"
    dest.write_bytes(b"keep")
    gemini.return_value.candidates = []
    openai.return_value.data = []
    with pytest.raises(RuntimeError, match="no image"):
        providers.generate_background("sky", dest, provider=provider)
    gemini.side_effect = openai.side_effect = RuntimeError("private request details")
    with pytest.raises(RuntimeError, match="request failed") as error:
        providers.generate_background("sky", dest, provider=provider)
    assert "private" not in str(error.value)
    assert dest.read_bytes() == b"keep"


def test_invalid_image_payloads(clients, tmp_path):
    _, generate = clients
    for data, error in [("!@#", RuntimeError), ("aGVsbG8=", ValueError)]:
        generate.return_value.data = [SimpleNamespace(b64_json=data)]
        with pytest.raises(error):
            providers.generate_background("sky", tmp_path / "image.png", provider="openai")
    assert not (tmp_path / "image.png").exists()


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_missing_key_and_local_bypass(monkeypatch, tmp_path, png, provider):
    monkeypatch.delenv(f"{provider.upper()}_API_KEY", raising=False)
    out = tmp_path / "out.png"
    with pytest.raises(RuntimeError, match="API_KEY"):
        providers.generate_background("test", out, provider=provider)
    source = tmp_path / "source.png"
    source.write_bytes(png)
    providers.generate_background("", out, input_image=source, provider=provider)
    assert out.read_bytes() == png


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_installed_sdk_request_and_decoding(monkeypatch, tmp_path: Path, png, provider):
    """Use the real serializers in the extras CI job, intercept HTTP before any connection."""
    pytest.importorskip("google.genai" if provider == "gemini" else "openai")
    # SDK versions can use different HTTP clients in the same environment.
    transports = [
        importlib.import_module(name)
        for name in ("httpx", "httpx2")
        if importlib.util.find_spec(name) is not None
    ]
    assert transports, "No supported SDK HTTP transport installed"

    def block_network(*args, **kwargs):
        pytest.fail("SDK attempted a network connection during an offline test")

    monkeypatch.setattr(socket.socket, "connect", block_network)

    monkeypatch.setenv(f"{provider.upper()}_API_KEY", "offline-fixture")
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)
    calls = []
    encoded = base64.b64encode(png).decode()

    def respond(client, request, **kwargs):
        calls.append((request.url.path, json.loads(request.read())))
        if provider == "gemini":
            part = {"inlineData": {"mimeType": "image/png", "data": encoded}}
            payload = {"candidates": [{"content": {"role": "model", "parts": [part]}}]}
        else:
            payload = {"created": 1, "data": [{"b64_json": encoded}]}
        transport = next(t for t in transports if isinstance(request, t.Request))
        return transport.Response(200, request=request, json=payload)

    for transport in transports:
        monkeypatch.setattr(transport.Client, "send", respond)
    out = providers.generate_background("sky", tmp_path / "sky.png", provider=provider)
    assert out.read_bytes() == png
    (path, body), = calls
    if provider == "gemini":
        assert path.endswith("gemini-nano-banana-2.1:generateContent")
        assert body["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9"
    else:
        assert path.endswith("/images/generations")
        assert body["model"] == providers.DEFAULT_MODELS["openai"]
