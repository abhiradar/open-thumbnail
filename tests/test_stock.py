from __future__ import annotations

import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image

from open_thumbnail import stock


def _make_png_bytes(width: int = 640, height: int = 360, color: tuple[int, int, int] = (30, 60, 120)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_license_filtering_allows_commercial_safe_and_blocks_nc_nd_by_default():
    assert stock.is_license_allowed("CC0 1.0") == (True, "cc0", False)
    assert stock.is_license_allowed("Public domain") == (True, "pd", False)
    assert stock.is_license_allowed("CC BY 4.0") == (True, "cc-by", True)
    assert stock.is_license_allowed("CC BY-SA 3.0") == (True, "cc-by-sa", True)
    assert stock.is_license_allowed("pexels") == (True, "pexels", False)

    assert stock.is_license_allowed("CC BY-NC 4.0")[0] is False
    assert stock.is_license_allowed("CC BY-NC-ND 4.0")[0] is False
    assert stock.is_license_allowed("CC BY-ND 4.0")[0] is False
    assert stock.is_license_allowed("CC BY-NC 4.0", allow_nc=True) == (True, "cc-by-nc", True)
    assert stock.is_license_allowed("CC BY-NC-ND 4.0", allow_nc=True)[0] is False


def test_validate_remote_url_blocks_http_localhost_and_private_ips():
    with pytest.raises(ValueError, match="HTTPS"):
        stock.validate_remote_url("http://commons.wikimedia.org/img.jpg")

    with pytest.raises(ValueError, match="credentials"):
        stock.validate_remote_url("https://user:pass@commons.wikimedia.org/img.jpg")

    with pytest.raises(ValueError, match="local hostname"):
        stock.validate_remote_url("https://localhost/secret.png")

    with pytest.raises(ValueError, match="non-public IP"):
        stock.validate_remote_url("https://169.254.169.254/latest/meta-data/")

    with pytest.raises(ValueError, match="non-public IP"):
        stock.validate_remote_url(
            "https://evil.example/photo.jpg",
            resolver=lambda _host: ["10.0.0.5"],
        )

    assert (
        stock.validate_remote_url(
            "https://upload.wikimedia.org/photo.jpg",
            resolver=lambda _host: ["91.198.174.192"],
        )
        == "https://upload.wikimedia.org/photo.jpg"
    )


def test_safe_output_filename_prevents_path_traversal():
    name = stock.safe_output_filename("../../etc/passwd\\evil name.svg", ".svg", "abcdef123456")
    assert ".." not in name
    assert "/" not in name
    assert "\\" not in name
    assert name.endswith("_abcdef12.jpg")


def test_search_wikimedia_parses_and_filters_licenses():
    sample_payload = {
        "query": {
            "pages": {
                "1": {
                    "index": 1,
                    "title": "File:Blocked_NC.jpg",
                    "imageinfo": [
                        {
                            "url": "https://upload.wikimedia.org/nc.jpg",
                            "mime": "image/jpeg",
                            "width": 1200,
                            "height": 800,
                            "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
                        }
                    ],
                },
                "2": {
                    "index": 2,
                    "title": "File:Developer_Laptop_Desk.jpg",
                    "imageinfo": [
                        {
                            "thumburl": "https://upload.wikimedia.org/thumb_desk.jpg",
                            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Developer_Laptop_Desk.jpg",
                            "mime": "image/jpeg",
                            "thumbwidth": 1600,
                            "thumbheight": 1067,
                            "extmetadata": {
                                "LicenseShortName": {"value": "CC BY 4.0"},
                                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                                "Artist": {"value": '<a href="https://example.org">Jane Doe</a>'},
                            },
                        }
                    ],
                },
                "3": {
                    "index": 3,
                    "title": "File:Tiny_Icon.png",
                    "imageinfo": [
                        {
                            "url": "https://upload.wikimedia.org/tiny.png",
                            "mime": "image/png",
                            "width": 120,
                            "height": 120,
                            "extmetadata": {"LicenseShortName": {"value": "CC0"}},
                        }
                    ],
                },
            }
        }
    }
    cands = stock.search_wikimedia("developer desk", limit=5, fetcher=lambda _u, _h: sample_payload)
    assert len(cands) == 1
    assert cands[0].source == "wikimedia"
    assert cands[0].title == "Developer Laptop Desk"
    assert cands[0].author == "Jane Doe"
    assert cands[0].license == "cc-by"
    assert cands[0].attribution_required is True


def test_search_openverse_filters_svg_and_nc():
    payload = {
        "results": [
            {
                "title": "Vector Icon",
                "url": "https://example.org/icon.svg",
                "license": "cc0",
                "filetype": "svg",
                "width": 1000,
                "height": 1000,
            },
            {
                "title": "Studio Monitor Workspace",
                "url": "https://images.example.org/workspace.jpg",
                "foreign_landing_url": "https://openverse.org/image/abc",
                "creator": "Sam",
                "license": "by",
                "license_version": "4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "filetype": "jpg",
                "width": 1600,
                "height": 900,
            },
        ]
    }
    cands = stock.search_openverse("workspace", limit=5, fetcher=lambda _u, _h: payload)
    assert len(cands) == 1
    assert cands[0].source == "openverse"
    assert cands[0].license == "cc-by"
    assert cands[0].attribution_required is True


def test_search_pexels_requires_key_and_parses_photos(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="PEXELS_API_KEY"):
        stock.search_pexels("coding desk")

    seen_headers: dict[str, str] = {}

    def fake_get(_url: str, headers: dict[str, str]) -> dict[str, object]:
        seen_headers.update(headers)
        return {
            "photos": [
                {
                    "id": 99,
                    "alt": "Minimal dark desk setup",
                    "photographer": "Alex",
                    "url": "https://www.pexels.com/photo/99/",
                    "width": 2400,
                    "height": 1600,
                    "src": {"large2x": "https://images.pexels.com/photos/99/desk.jpg"},
                }
            ]
        }

    cands = stock.search_pexels("coding desk", api_key="fixture", fetcher=fake_get)
    assert seen_headers["Authorization"] == "fixture"
    assert len(cands) == 1
    assert cands[0].source == "pexels"
    assert cands[0].license == "pexels"
    assert cands[0].attribution_required is False


def test_search_stock_images_auto_falls_back_when_one_source_fails(monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)

    def fake_fetcher(url: str, _headers: dict[str, str]) -> dict[str, object]:
        if "api.openverse.org" in url:
            raise RuntimeError("HTTP 429 rate limited")
        return {
            "query": {
                "pages": {
                    "1": {
                        "index": 1,
                        "title": "File:Terminal_Screen.png",
                        "imageinfo": [
                            {
                                "url": "https://upload.wikimedia.org/term.png",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Terminal_Screen.png",
                                "mime": "image/png",
                                "width": 1280,
                                "height": 720,
                                "extmetadata": {"LicenseShortName": {"value": "CC0"}},
                            }
                        ],
                    }
                }
            }
        }

    cands = stock.search_stock_images("terminal screen", source="auto", limit=3, fetcher=fake_fetcher)
    assert len(cands) == 1
    assert cands[0].source == "wikimedia"


def test_fetch_stock_image_saves_verified_image_and_logs_credits(tmp_path: Path):
    png_bytes = _make_png_bytes(800, 450, (20, 80, 140))

    def fake_json(_url: str, _headers: dict[str, str]) -> dict[str, object]:
        return {
            "results": [
                {
                    "title": "Developer Night Desk",
                    "url": "https://images.example.org/desk.png",
                    "foreign_landing_url": "https://openverse.org/image/1",
                    "creator": "Jordan",
                    "license": "by",
                    "license_version": "4.0",
                    "license_url": "https://creativecommons.org/licenses/by/4.0/",
                    "filetype": "png",
                    "width": 800,
                    "height": 450,
                }
            ]
        }

    res = stock.fetch_stock_image(
        "developer desk",
        tmp_path / "assets",
        source="openverse",
        fetcher=fake_json,
        image_fetcher=lambda _u, _h: (png_bytes, "image/png"),
    )
    saved = Path(res["output_path"])
    assert saved.exists()
    assert saved.parent == (tmp_path / "assets").resolve()
    assert res["width"] == 800
    assert res["height"] == 450

    credits_path = Path(res["credits_file"])
    credits_data = json.loads(credits_path.read_text(encoding="utf-8"))
    assert len(credits_data) == 1
    assert credits_data[0]["file"] == saved.name
    assert credits_data[0]["license"] == "cc-by"
    assert credits_data[0]["attribution_required"] is True
    assert "Jordan" in credits_data[0]["attribution"]


def test_fetch_stock_image_rejects_bad_mime_tiny_and_corrupt_payloads(tmp_path: Path):
    def fake_json(_url: str, _headers: dict[str, str]) -> dict[str, object]:
        return {
            "results": [
                {
                    "title": "Test Photo",
                    "url": "https://images.example.org/photo.png",
                    "license": "cc0",
                    "width": 1200,
                    "height": 800,
                }
            ]
        }

    with pytest.raises(ValueError, match="MIME"):
        stock.fetch_stock_image(
            "test",
            tmp_path / "assets",
            source="openverse",
            fetcher=fake_json,
            image_fetcher=lambda _u, _h: (b"<svg/>", "image/svg+xml"),
        )

    with pytest.raises(ValueError, match="not a valid raster image"):
        stock.fetch_stock_image(
            "test",
            tmp_path / "assets",
            source="openverse",
            fetcher=fake_json,
            image_fetcher=lambda _u, _h: (b"not-an-image", "image/png"),
        )

    with pytest.raises(ValueError, match="too small"):
        stock.fetch_stock_image(
            "test",
            tmp_path / "assets",
            source="openverse",
            fetcher=fake_json,
            image_fetcher=lambda _u, _h: (_make_png_bytes(100, 100), "image/png"),
        )


@pytest.mark.parametrize("label", [
    "not public domain", "cc0 or NC", "CC BY-ND 4.0", "by_nc_nd", "CC BY NC ND 4.0",
    "CC BY-SA-ND", "cc-by-nc-nd-4.0", "CC BY + extra terms", "us-gov", "unknown",
])
def test_license_filter_fails_closed(label):
    assert not stock.is_license_allowed(label, allow_nc=True)[0]


def test_provider_metadata_and_conflicting_license():
    item = {"license": "by", "creator": "Ren%C3%A9%20A+B", "url": "https://example.org/a.jpg"}
    items = [
        dict(item, license_url="https://creativecommons.org/licenses/by-nd/4.0/"),
        dict(item, license="pexels"), dict(item, license="by-nd"), item,
    ]
    result, = stock.search_openverse("desk", fetcher=lambda *_: {"results": items})
    assert result.author == "René A+B"
    assert result.author in result.attribution

    def wikimedia(url, headers):
        assert parse_qs(urlsplit(url).query)["gsrsearch"] == ["desk & chair"]
        info = {"url": item["url"], "mime": "image/jpeg", "width": 900, "height": 600,
                "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "Artist": {"value": "%C9mile%20Example"}}}
        return {"query": {"pages": [{"imageinfo": [info]}]}}

    wiki, = stock.search_wikimedia(" desk  & chair ", fetcher=wikimedia)
    assert wiki.author == "Émile Example"
    assert "4.0" in wiki.attribution


def test_pinned_connection_retains_tls_name(monkeypatch):
    tls = MagicMock()
    sock = MagicMock()
    monkeypatch.setattr(stock.ssl, "create_default_context", lambda: tls)
    monkeypatch.setattr(stock.socket, "socket", lambda *_: sock)
    monkeypatch.setattr(stock.socket, "getaddrinfo", lambda *_: pytest.fail("Second DNS lookup"))
    conn = stock._PinnedHTTPSConnection("images.example.org", ["91.198.174.192"], 5)
    conn.connect()
    sock.connect.assert_called_once_with(("91.198.174.192", 443))
    tls.wrap_socket.assert_called_once_with(sock, server_hostname="images.example.org")


def test_redirect_pins_each_hop_and_strips_credentials(monkeypatch):
    conns = []
    def fake_connection(host, ips, timeout):
        conn = MagicMock()
        conns.append(conn)
        resp = conn.getresponse.return_value.__enter__.return_value
        resp.status = 302
        resp.headers = {"Location": "https://cdn.example.org/a"}
        return conn

    monkeypatch.setattr(stock, "_PinnedHTTPSConnection", fake_connection)
    answers = iter([["91.198.174.192"], ["91.198.174.192"], ["91.198.174.192", "127.0.0.1"]])
    with pytest.raises(ValueError, match="non-public"):
        stock._http_get_bytes("https://example.org/", {"Authorization": "fixture"}, resolver=lambda _: next(answers))
    assert len(conns) == 2
    assert "Authorization" not in conns[1].request.call_args.kwargs["headers"]
    assert all(c.close.called for c in conns)


@pytest.mark.parametrize("host", ["224.0.0.1", "[::ffff:127.0.0.1]", "[ff02::1]", "example.org:8080"])
def test_invalid_hosts(host):
    with pytest.raises(ValueError):
        stock.validate_remote_url(f"https://{host}/", resolver=lambda _: ["91.198.174.192"])


def test_download_fallback_keeps_only_verified_asset(tmp_path):
    items = [{"license": "cc0", "url": f"https://example.org/{i}?signed=secret"} for i in range(4)]
    def download(url, _headers):
        if "/1?" in url:
            raise RuntimeError("HTTP 403")
        return _make_png_bytes(), "image/jpeg" if "/2?" in url else "image/png"

    result = stock.fetch_stock_image("desk", tmp_path, source="openverse", pick=2,
        fetcher=lambda *_: {"results": items}, image_fetcher=download)
    assert result["candidate_index"] == 4
    assert result["credit"]["download_url"] == "https://example.org/3"
    assert result["credit"]["path"] == result["credit"]["file"]
    assert len(list(tmp_path.glob("*.png"))) == 1


@pytest.mark.parametrize("invalid", ["{", "{}", "[null]", '{"credits": 2}'])
def test_corrupt_credits_preserved(tmp_path, invalid):
    path = tmp_path / "credits.json"
    path.write_text(invalid)
    dest = tmp_path / "photo.jpg"
    with pytest.raises(ValueError):
        stock._save_with_credit(dest, b"image", path, {"path": dest.name})
    assert path.read_text() == invalid
    assert list(tmp_path.iterdir()) == [path]


def test_concurrent_credits_preserve_metadata_and_deduplicate(tmp_path):
    path = tmp_path / "credits.json"
    path.write_text('{"credits": [], "owner": "fixture"}')
    def write(i):
        dest = tmp_path / f"{i}.png"
        stock._save_with_credit(dest, b"image", path, {"path": dest.name})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(write, [0, 1, 2, 3, 1, 2]))
    result = json.loads(path.read_text())
    assert result["owner"] == "fixture"
    assert len(result["credits"]) == 4


def test_http_body_cap_and_success(monkeypatch):
    conn = MagicMock()
    response = conn.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.headers = {"Content-Type": "IMAGE/PNG; charset=binary"}
    response.length = None
    monkeypatch.setattr(stock, "_PinnedHTTPSConnection", lambda *_: conn)
    response.read.return_value = b"abcd"
    with pytest.raises(ValueError, match="size limit"):
        stock._http_get_bytes("https://91.198.174.192/x", {}, max_bytes=3)
    response.read.assert_called_once_with(4)
    response.read.return_value = b"abc"
    assert stock._http_get_bytes("https://91.198.174.192/x", {}, max_bytes=3) == (b"abc", "image/png")


def test_failed_ledger_commit_rolls_back_new_image(tmp_path, monkeypatch):
    path = tmp_path / "credits.json"
    path.write_text("[]")
    dest = tmp_path / "photo.png"
    monkeypatch.setattr(Path, "replace", MagicMock(side_effect=PermissionError))
    with pytest.raises(PermissionError):
        stock._save_with_credit(dest, b"image", path, {"path": dest.name})
    assert path.read_text() == "[]"
    assert list(tmp_path.iterdir()) == [path]
