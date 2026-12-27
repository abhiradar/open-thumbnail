"""Optional openly licensed stock image fetcher with SSRF, MIME, size, and attribution safeguards.

Core rendering remains 100% offline/zero-key: fetched images are verified and saved locally
into ``assets/`` (with provenance logged in ``credits.json``) before Playwright ever runs.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import http.client
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import tempfile
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

DEFAULT_TIMEOUT_S = 20.0
DEFAULT_MAX_BYTES = 10_000_000  # 10 MB
DEFAULT_MIN_WIDTH = 300
DEFAULT_MIN_HEIGHT = 200
DEFAULT_MAX_DIM = 8000
MAX_REDIRECTS = 5

USER_AGENT = "open-thumbnail/0.1 (+https://github.com/abhiradar/open-thumbnail)"

ALLOWED_SOURCES = ("auto", "wikimedia", "openverse", "pexels")
ALLOWED_IMAGE_FORMATS: dict[str, str] = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "GIF": ".gif",
}
ALLOWED_MIME_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"})

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")
_TAG_RE = re.compile(r"<[^>]+>")

JsonFetcher = Callable[[str, dict[str, str]], dict[str, Any]]
BytesFetcher = Callable[[str, dict[str, str]], tuple[bytes, str]]
HostResolver = Callable[[str], list[str]]


@dataclass
class StockCandidate:
    source: str
    title: str
    url: str
    page_url: str
    author: str
    license: str
    license_url: str
    attribution_required: bool
    attribution: str
    width: int = 0
    height: int = 0
    mime_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _strip_html(raw: str) -> str:
    plain = _TAG_RE.sub(" ", html_lib.unescape(raw or ""))
    return re.sub(r"[\s\x00-\x1f\x7f-\x9f]+", " ", plain).strip()


def _author(value: Any) -> str:
    raw = str(value or "")
    try:
        decoded = urllib.parse.unquote(raw, errors="strict")
    except UnicodeDecodeError:
        # Some providers percent-encode legacy Latin-1 bytes.
        decoded = urllib.parse.unquote(raw, encoding="latin-1")
    return _strip_html(decoded)


def normalize_license_code(raw: str) -> str:
    """Only accept complete labels. Unknown or mixed terms must fail closed."""
    val = re.sub(r"[\s_-]+", "-", (raw or "").strip().lower())
    if val in {"pd", "pdm", "pd-mark", "public-domain", "public-domain-mark", "public-domain-mark-1.0"}:
        return "pd"
    if re.fullmatch(r"(?:cc0|cc-zero|creative-commons-zero)(?:-1\.0)?", val):
        return "cc0"
    match = re.fullmatch(
        r"(?:(?:creative-commons|cc)-)?(by(?:-nc)?(?:-sa|-nd)?)(?:-(?:1\.0|2\.[05]|3\.0|4\.0))?",
        val,
    )
    if match:
        return "cc-" + match[1]
    return val or "unknown"


def _license_matches_url(code: str, url: str) -> bool:
    if not url:
        return True
    match = re.fullmatch(
        r"(?:https?:)?//(?:www\.)?creativecommons\.org/(?:licenses/([^/]+)|publicdomain/(zero|mark))"
        r"/(?:1\.0|2\.[05]|3\.0|4\.0)(?:/[^?#]*)?", url, re.I,
    )
    if not match:
        return False
    expected = normalize_license_code(match[1]) if match[1] else ("cc0" if match[2].lower() == "zero" else "pd")
    return code == expected


def is_license_allowed(raw_license: str, *, allow_nc: bool = False) -> tuple[bool, str, bool]:
    """Return (allowed, normalized_code, attribution_required)."""
    code = normalize_license_code(raw_license)
    if code in {"cc0", "pd"}:
        return (True, code, False)
    if code == "pexels":
        return (True, code, False)
    if code in {"cc-by", "cc-by-sa"}:
        return (True, code, True)
    if allow_nc and code in {"cc-by-nc", "cc-by-nc-sa"}:
        return (True, code, True)
    return (False, code, True)


def _format_attribution(title: str, author: str, license_code: str, source: str, page_url: str) -> str:
    parts = [title or "Untitled image"]
    if author:
        parts.append(f"by {author}")
    parts.append(f"({license_code.upper()}, via {source})")
    if page_url:
        parts.append(f"- {page_url}")
    return " ".join(parts)


def _default_host_resolver(hostname: str) -> list[str]:
    infos = socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ips.append(str(sockaddr[0]))
    return ips


def _resolve_target(url: str, resolver: HostResolver | None) -> tuple[str, list[str]]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ValueError("Only HTTPS URLs are permitted.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing embedded credentials are not permitted.")
    hostname = parsed.hostname
    if not hostname or parsed.port not in (None, 443) or "%" in hostname or "\\" in url:
        raise ValueError("Expected an HTTPS hostname on port 443.")
    if re.search(r"[\x00-\x20\x7f]", url):
        raise ValueError("Invalid URL whitespace or control character.")
    lower_host = hostname.rstrip(".")
    if lower_host in {"localhost", "localhost.localdomain"} or lower_host.endswith((".localhost", ".local")):
        raise ValueError(f"Blocked local hostname: {hostname}")

    try:
        ips = [str(ipaddress.ip_address(hostname))]
    except ValueError:
        try:
            ips = (resolver or _default_host_resolver)(hostname)
        except OSError as exc:
            raise ValueError(f"Could not resolve host '{hostname}'") from exc
    if not ips:
        raise ValueError(f"Host '{hostname}' did not resolve to any IP address.")
    validated = []
    for ip in ips:
        addr = ipaddress.ip_address(ip)
        special_v6 = isinstance(addr, ipaddress.IPv6Address) and (
            addr.scope_id or addr.ipv4_mapped or addr.sixtofour or addr.teredo or addr.is_site_local
        )
        if not addr.is_global or addr.is_multicast or addr.is_reserved or special_v6:
            raise ValueError(f"Blocked non-public IP address ({ip}) for host {hostname}")
        validated.append(str(addr))
    return hostname, list(dict.fromkeys(validated))


def validate_remote_url(url: str, *, resolver: HostResolver | None = None) -> str:
    """Validate all addresses. The transport independently pins its own validated answers."""
    cleaned = (url or "").strip()
    _resolve_target(cleaned, resolver)
    return cleaned


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to a checked numeric address while retaining the original TLS and HTTP identity."""

    def __init__(self, hostname: str, addresses: list[str], timeout: float):
        super().__init__(hostname, port=443, timeout=timeout, context=ssl.create_default_context())
        self.addresses = addresses

    def connect(self) -> None:
        for address in self.addresses:
            family = socket.AF_INET6 if ":" in address else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            try:
                sock.settimeout(self.timeout)
                sock.connect((address, 443))
            except OSError:
                sock.close()
                if address == self.addresses[-1]:
                    raise
                continue
            try:
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            except BaseException:
                sock.close()
                raise
            return


def _http_get_bytes(
    url: str,
    headers: dict[str, str],
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout: float = DEFAULT_TIMEOUT_S,
    require_image_mime: bool = False,
    resolver: HostResolver | None = None,
) -> tuple[bytes, str]:
    if max_bytes <= 0:
        raise ValueError("Byte cap must be positive.")
    req_headers = {"User-Agent": USER_AGENT, **headers}
    for _ in range(MAX_REDIRECTS + 1):
        hostname, addresses = _resolve_target(url, resolver)
        parsed = urllib.parse.urlsplit(url)
        path = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        conn = _PinnedHTTPSConnection(hostname, addresses, timeout)
        try:
            conn.request("GET", path, headers=req_headers)
            with conn.getresponse() as resp:
                if resp.status in {301, 302, 303, 307, 308} and resp.headers.get("Location"):
                    url = urllib.parse.urljoin(url, resp.headers["Location"])
                    # Never forward API credentials, even on a chain of redirects.
                    req_headers = {"User-Agent": USER_AGENT}
                    continue
                if resp.status != 200:
                    raise RuntimeError(f"HTTP {resp.status} fetching from {hostname}")
                mime = resp.headers.get("Content-Type", "").partition(";")[0].strip().lower()
                if require_image_mime and mime not in ALLOWED_MIME_TYPES:
                    raise ValueError("Missing or unsupported raster MIME type.")
                if resp.length is not None and resp.length > max_bytes:
                    raise ValueError("Remote asset exceeds size limit.")
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise ValueError("Remote asset stream exceeded size limit.")
                if resp.length:
                    raise ValueError("Incomplete response body.")
                return data, mime
        except (OSError, http.client.HTTPException) as exc:
            raise RuntimeError(f"Network error fetching from {hostname}") from exc
        finally:
            conn.close()
    raise ValueError(f"Exceeded maximum redirect limit ({MAX_REDIRECTS}).")


def _default_json_fetcher(url: str, headers: dict[str, str]) -> dict[str, Any]:
    raw, _ = _http_get_bytes(url, {"Accept": "application/json", **headers}, max_bytes=4_000_000)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return data


def _default_image_fetcher(url: str, headers: dict[str, str], *, max_bytes: int = DEFAULT_MAX_BYTES) -> tuple[bytes, str]:
    return _http_get_bytes(url, headers, max_bytes=max_bytes, require_image_mime=True)


def search_wikimedia(
    query: str,
    *,
    limit: int = 5,
    allow_nc: bool = False,
    fetcher: JsonFetcher | None = None,
) -> list[StockCandidate]:
    """Search Wikimedia Commons API (zero-key) for openly licensed bitmap photography."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query must not be empty.")
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": " ".join(cleaned.split()),
            "gsrlimit": str(max(1, min(25, limit * 3))),
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": "1600",
            "format": "json",
        }
    )
    api_url = f"https://commons.wikimedia.org/w/api.php?{params}"
    get_json = fetcher or _default_json_fetcher
    payload = get_json(api_url, {})

    if payload.get("error"):
        raise RuntimeError("Wikimedia rejected the search query.")
    pages = ((payload.get("query") or {}).get("pages")) or {}
    items = sorted(pages.values() if isinstance(pages, dict) else pages, key=lambda p: int(p.get("index") or 999))
    results: list[StockCandidate] = []
    for page in items:
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        if mime not in ALLOWED_MIME_TYPES:
            continue

        meta = info.get("extmetadata") or {}
        lic_short = _strip_html(str((meta.get("LicenseShortName") or {}).get("value") or ""))
        allowed, lic_code, attr_req = is_license_allowed(lic_short, allow_nc=allow_nc)
        if not allowed:
            continue

        width = int(info.get("thumbwidth") or info.get("width") or 0)
        height = int(info.get("thumbheight") or info.get("height") or 0)
        if width < DEFAULT_MIN_WIDTH or height < DEFAULT_MIN_HEIGHT:
            continue

        download_url = str(info.get("thumburl") or info.get("url") or "").strip()
        if not download_url.lower().startswith("https://"):
            continue

        raw_title = str(page.get("title") or "").removeprefix("File:")
        title = _strip_html(raw_title.rsplit(".", 1)[0].replace("_", " "))
        author = _author((meta.get("Artist") or {}).get("value"))
        page_url = _public_url(str(info.get("descriptionurl") or "").strip())
        lic_url = str((meta.get("LicenseUrl") or {}).get("value") or "").strip()
        if lic_code == "pexels" or not _license_matches_url(lic_code, lic_url):
            continue
        results.append(
            StockCandidate(
                source="wikimedia",
                title=title,
                url=download_url,
                page_url=page_url,
                author=author,
                license=lic_code,
                license_url=lic_url,
                attribution_required=attr_req,
                attribution=_format_attribution(title, author, lic_short, "Wikimedia Commons", page_url),
                width=width,
                height=height,
                mime_type=mime,
            )
        )
        if len(results) >= limit:
            break
    return results


def search_openverse(
    query: str,
    *,
    limit: int = 5,
    allow_nc: bool = False,
    fetcher: JsonFetcher | None = None,
) -> list[StockCandidate]:
    """Search Openverse public API (zero-key) for CC0/PD/CC-BY imagery with license metadata."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query must not be empty.")
    query_params: dict[str, str] = {
        "q": cleaned,
        "page_size": str(max(1, min(20, limit * 3))),
    }
    if not allow_nc:
        query_params["license_type"] = "commercial,modification"
    api_url = f"https://api.openverse.org/v1/images/?{urllib.parse.urlencode(query_params)}"
    get_json = fetcher or _default_json_fetcher
    payload = get_json(api_url, {})

    results: list[StockCandidate] = []
    for item in payload.get("results") or []:
        if not isinstance(item, dict):
            continue
        raw_lic = str(item.get("license") or "")
        lic_ver = str(item.get("license_version") or "").strip()
        if lic_ver and lic_ver not in {"1.0", "2.0", "2.5", "3.0", "4.0"}:
            continue
        allowed, lic_code, attr_req = is_license_allowed(raw_lic, allow_nc=allow_nc)
        if not allowed:
            continue

        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        if width and width < DEFAULT_MIN_WIDTH:
            continue
        if height and height < DEFAULT_MIN_HEIGHT:
            continue

        filetype = str(item.get("filetype") or "").lower()
        if filetype and filetype not in {"jpg", "jpeg", "webp", "gif", "png"}:
            continue

        download_url = str(item.get("url") or "").strip()
        if not download_url.lower().startswith("https://"):
            continue

        title = _strip_html(str(item.get("title") or "")) or "Untitled"
        author = _author(item.get("creator"))
        page_url = _public_url(str(item.get("foreign_landing_url") or "").strip())
        lic_url = str(item.get("license_url") or "").strip()
        if lic_code == "pexels" or not _license_matches_url(lic_code, lic_url):
            continue
        disp_lic = f"{lic_code} {lic_ver}".strip() if lic_ver and lic_code.startswith("cc-") else lic_code
        attribution = _format_attribution(
            title, author, disp_lic, "Openverse", page_url
        )
        mime = f"image/{filetype}" if filetype else ""
        results.append(
            StockCandidate(
                source="openverse",
                title=title,
                url=download_url,
                page_url=page_url,
                author=author,
                license=lic_code,
                license_url=lic_url,
                attribution_required=attr_req,
                attribution=attribution,
                width=width,
                height=height,
                mime_type=mime,
            )
        )
        if len(results) >= limit:
            break
    return results


def search_pexels(
    query: str,
    *,
    limit: int = 5,
    api_key: str | None = None,
    fetcher: JsonFetcher | None = None,
) -> list[StockCandidate]:
    """Search Pexels API (optional BYO-key via PEXELS_API_KEY) for high-polish stock photography."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Search query must not be empty.")
    key = (api_key if api_key is not None else os.environ.get("PEXELS_API_KEY", "")).strip()
    if key and not all("!" <= ch <= "~" for ch in key):
        raise ValueError("Invalid characters in PEXELS_API_KEY.")
    if not key:
        raise RuntimeError(
            "PEXELS_API_KEY is not set (optional BYO-key source). "
            "Use --source auto, --source wikimedia, or --source openverse for zero-key search."
        )

    params = urllib.parse.urlencode(
        {
            "query": cleaned,
            "per_page": str(max(1, min(30, limit))),
            "orientation": "landscape",
        }
    )
    api_url = f"https://api.pexels.com/v1/search?{params}"
    get_json = fetcher or _default_json_fetcher
    payload = get_json(api_url, {"Authorization": key})

    results: list[StockCandidate] = []
    for photo in payload.get("photos") or []:
        src = photo.get("src") or {}
        download_url = str(src.get("large2x") or src.get("large") or src.get("original") or "").strip()
        if not download_url.lower().startswith("https://"):
            continue
        title = _strip_html(str(photo.get("alt") or "")) or f"Pexels photo {photo.get('id', '')}".strip()
        author = _author(photo.get("photographer"))
        page_url = _public_url(str(photo.get("url") or "").strip())
        width = int(photo.get("width") or 0)
        height = int(photo.get("height") or 0)
        results.append(
            StockCandidate(
                source="pexels",
                title=title,
                url=download_url,
                page_url=page_url,
                author=author,
                license="pexels",
                license_url="https://www.pexels.com/license/",
                attribution_required=False,
                attribution=_format_attribution(title, author, "pexels", "Pexels", page_url),
                width=width,
                height=height,
                mime_type="image/jpeg",
            )
        )
        if len(results) >= limit:
            break
    return results


def search_stock_images(
    query: str,
    *,
    source: str = "auto",
    limit: int = 5,
    allow_nc: bool = False,
    api_key: str | None = None,
    fetcher: JsonFetcher | None = None,
) -> list[StockCandidate]:
    """Search openly licensed images across Wikimedia Commons, Openverse, and optional BYO-key Pexels."""
    if not query.strip():
        raise ValueError("Search query must not be empty.")
    src = source.strip().lower()
    if src not in ALLOWED_SOURCES:
        raise ValueError(f"Unknown source '{source}'. Choose one of: {', '.join(ALLOWED_SOURCES)}")
    if limit < 1:
        raise ValueError("limit must be >= 1.")

    if src == "wikimedia":
        return search_wikimedia(query, limit=limit, allow_nc=allow_nc, fetcher=fetcher)
    if src == "openverse":
        return search_openverse(query, limit=limit, allow_nc=allow_nc, fetcher=fetcher)
    if src == "pexels":
        return search_pexels(query, limit=limit, api_key=api_key, fetcher=fetcher)

    # auto: optional Pexels when key present -> Openverse -> Wikimedia Commons
    providers: list[tuple[str, Callable[[], list[StockCandidate]]]] = []
    effective_pexels_key = (api_key if api_key is not None else os.environ.get("PEXELS_API_KEY", "")).strip()
    if effective_pexels_key:
        providers.append(("pexels", lambda: search_pexels(query, limit=limit, api_key=effective_pexels_key, fetcher=fetcher)))
    providers.append(("openverse", lambda: search_openverse(query, limit=limit, allow_nc=allow_nc, fetcher=fetcher)))
    providers.append(("wikimedia", lambda: search_wikimedia(query, limit=limit, allow_nc=allow_nc, fetcher=fetcher)))

    combined: list[StockCandidate] = []
    seen_urls: set[str] = set()
    errors: list[str] = []
    for name, fn in providers:
        try:
            for cand in fn():
                if cand.url not in seen_urls:
                    seen_urls.add(cand.url)
                    combined.append(cand)
                if len(combined) >= limit:
                    return combined
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    if not combined and len(errors) == len(providers):
        raise RuntimeError("All stock image sources failed: " + "; ".join(errors))
    return combined


def safe_output_filename(stem_hint: str, ext: str, sha256_hex: str) -> str:
    """Build a traversal-free filename inside the destination assets directory."""
    safe_ext = ext.lower() if ext.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"} else ".jpg"
    raw = Path(stem_hint or "image").name
    cleaned = _SAFE_NAME_RE.sub("_", raw).strip("_-").lower()[:48] or "image"
    if not re.fullmatch(r"[0-9a-fA-F]{8,}", sha256_hex):
        raise ValueError("Invalid image digest.")
    return f"{cleaned}_{sha256_hex[:8]}{safe_ext}"


def _verify_raster_image(
    raw_bytes: bytes,
    *,
    min_width: int = DEFAULT_MIN_WIDTH,
    min_height: int = DEFAULT_MIN_HEIGHT,
    max_dim: int = DEFAULT_MAX_DIM,
) -> tuple[str, int, int, str]:
    """Validate image magic bytes and dimensions via Pillow; returns (format, width, height, ext)."""
    if not raw_bytes:
        raise ValueError("Downloaded image payload is empty.")
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            if max(probe.size) > max_dim:
                raise ValueError("Image dimensions exceed safety cap.")
            if probe.format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Unsupported raster format.")
            probe.verify()
        with Image.open(io.BytesIO(raw_bytes)) as im:
            fmt = (im.format or "").upper()
            width, height = im.size
            im.load()
    except Exception as exc:
        raise ValueError(f"Downloaded payload is not a valid raster image: {exc}") from exc

    if width < min_width or height < min_height:
        raise ValueError(
            f"Image dimensions too small ({width}×{height}; minimum {min_width}×{min_height})."
        )
    return (fmt, width, height, ALLOWED_IMAGE_FORMATS[fmt])


def _save_with_credit(dest: Path, data: bytes, credits: Path, record: dict[str, Any]) -> None:
    """Serialize local writers and atomically publish a validated ledger, preserving wrapper metadata."""
    if credits.suffix.lower() != ".json" or credits.is_symlink() or dest.is_symlink():
        raise ValueError("Use a regular JSON credits file and a non-symlink image destination.")
    credits.parent.mkdir(parents=True, exist_ok=True)
    lock = credits.with_name(credits.name + ".lock")
    deadline = time.monotonic() + 5
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Credits file busy. Check for a stale lock at {lock}") from None
            time.sleep(0.025)
    temp = None
    created = False
    try:
        payload = json.loads(credits.read_text(encoding="utf-8")) if credits.exists() else []
        rows = payload.get("credits") if isinstance(payload, dict) else payload
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("Invalid credits JSON. Expected a list of records or a credits array.")
        rows[:] = [row for row in rows if row.get("path", row.get("file")) != record["path"]]
        rows.append(record)
        with tempfile.NamedTemporaryFile(dir=credits.parent, suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
            f.write((json.dumps(payload, indent=2, allow_nan=False) + "\n").encode())
        if dest.exists():
            if dest.stat().st_size != len(data) or dest.read_bytes() != data:
                raise FileExistsError("Refusing to overwrite a different image.")
        else:
            with dest.open("xb") as f:
                created = True
                f.write(data)
        temp.replace(credits)
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
        lock.rmdir()


def _public_url(url: str) -> str:
    """Keep API signatures, userinfo and fragments out of the saved provenance."""
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username is not None:
            return ""
        return parts._replace(query="", fragment="").geturl()
    except ValueError:
        return ""


def fetch_stock_image(
    query: str,
    out_dir: Path,
    *,
    source: str = "auto",
    limit: int = 5,
    pick: int = 1,
    allow_nc: bool = False,
    credits_file: Path | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
    min_width: int = DEFAULT_MIN_WIDTH,
    min_height: int = DEFAULT_MIN_HEIGHT,
    max_dim: int = DEFAULT_MAX_DIM,
    api_key: str | None = None,
    fetcher: JsonFetcher | None = None,
    image_fetcher: BytesFetcher | None = None,
) -> dict[str, Any]:
    """Search, download, verify, save locally, and log license/attribution metadata for one stock image."""
    candidates = search_stock_images(
        query,
        source=source,
        limit=limit,
        allow_nc=allow_nc,
        api_key=api_key,
        fetcher=fetcher,
    )
    if not candidates:
        raise RuntimeError(f"No images matching the license filter found for query '{query}' (source={source}).")
    if pick < 1 or pick > len(candidates):
        raise ValueError(f"--pick must be between 1 and {len(candidates)} (got {pick}).")

    failures = []
    for candidate_index, chosen in enumerate(candidates[pick - 1:], start=pick):
        try:
            if image_fetcher is None:
                raw_bytes, mime_type = _default_image_fetcher(chosen.url, {}, max_bytes=max_bytes)
            else:
                raw_bytes, mime_type = image_fetcher(chosen.url, {})
            if len(raw_bytes) > max_bytes:
                raise ValueError("Downloaded image exceeds max byte cap.")
            mime = mime_type.partition(";")[0].strip().lower()
            if mime not in ALLOWED_MIME_TYPES:
                raise ValueError("Missing or unsupported image MIME type.")
            fmt, width, height, ext = _verify_raster_image(
                raw_bytes, min_width=min_width, min_height=min_height, max_dim=max_dim,
            )
            if mime.replace("image/jpg", "image/jpeg") != f"image/{fmt.lower()}":
                raise ValueError("Image MIME type does not match decoded format.")
            break
        except (RuntimeError, ValueError, OSError) as exc:
            failures.append(f"#{candidate_index} {chosen.source}: {exc}")
            if candidate_index == len(candidates):
                message = "No usable download. Try a different source or query. " + "; ".join(failures)
                if isinstance(exc, ValueError):
                    raise ValueError(message) from exc
                raise RuntimeError(message) from exc

    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    target_dir = Path(out_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = safe_output_filename(chosen.title or query, ext, sha256_hex)
    dest_path = target_dir / filename
    resolved_credits = Path(credits_file).absolute() if credits_file is not None else target_dir / "credits.json"
    relative_path = Path(os.path.relpath(dest_path, resolved_credits.parent)).as_posix()
    credit_record: dict[str, Any] = {
        "file": dest_path.name,
        "path": relative_path,
        "source": chosen.source,
        "query": query,
        "title": chosen.title,
        "author": chosen.author,
        "license": chosen.license,
        "license_url": chosen.license_url,
        "attribution_required": chosen.attribution_required,
        "attribution": chosen.attribution,
        "page_url": chosen.page_url,
        "download_url": _public_url(chosen.url),
        "format": fmt,
        "width": width,
        "height": height,
        "bytes": len(raw_bytes),
        "sha256": sha256_hex,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    _save_with_credit(dest_path, raw_bytes, resolved_credits, credit_record)

    return {
        "output_path": dest_path.as_posix(),
        "credits_file": resolved_credits.as_posix(),
        "format": fmt,
        "width": width,
        "height": height,
        "bytes": len(raw_bytes),
        "candidates_count": len(candidates),
        "candidate_index": candidate_index,
        "candidate": chosen.to_dict(),
        "credit": credit_record,
    }
