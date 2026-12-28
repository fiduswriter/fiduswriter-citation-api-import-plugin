import base64
import json
import logging
import re
import time
from urllib.parse import unquote, urljoin, urlsplit

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.http import require_GET
from httpx import AsyncClient, HTTPError

logger = logging.getLogger(__name__)

ALLOWED_DOMAINS = {
    "search.gesis.org": True,
    "api.datacite.org": True,
    "api.crossref.org": True,
    "zenon.dainst.org": True,
    "www.ebi.ac.uk": True,
}

COOKIE_NAME_RE = re.compile(r"^[A-Za-z0-9_!#$%&'*+\-.^`|~]+$")
MAX_COOKIE_HEADER = 16384
MAX_COOKIE_JAR_ITEMS = 64
MAX_COOKIE_VALUE_LEN = 4096
REDIRECT_CODES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 5
TIMEOUT_BUDGET_SEC = 80


def _is_allowed_target(url):
    """Only allow https URLs without credentials on allowlisted hostnames."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https":
        return False
    if not parts.hostname or parts.hostname not in ALLOWED_DOMAINS:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if "\r" in url or "\n" in url:
        return False
    return True


def _parse_cookie_jar(raw):
    """Parse and validate the browser-supplied cookie jar header."""
    if not raw or len(raw) > MAX_COOKIE_HEADER:
        return {}
    try:
        data = json.loads(unquote(raw))
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    jar = {}
    for key, value in data.items():
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if not COOKIE_NAME_RE.match(key):
            continue
        if len(value) > MAX_COOKIE_VALUE_LEN:
            continue
        if "\r" in value or "\n" in value:
            continue
        jar[key] = value
        if len(jar) >= MAX_COOKIE_JAR_ITEMS:
            break
    return jar


def _update_jar(jar, response):
    """Merge Set-Cookie headers from an upstream response into the jar."""
    for set_cookie in response.headers.get_list("set-cookie"):
        first_part = set_cookie.split(";", 1)[0].strip()
        if "=" not in first_part:
            continue
        name, value = first_part.split("=", 1)
        name = name.strip()
        if not COOKIE_NAME_RE.match(name):
            continue
        if re.search(r"max-age\s*=\s*0\b", set_cookie, re.I) or not value:
            jar.pop(name, None)
        else:
            jar[name] = value


def _cookie_header_value(jar):
    return "; ".join(f"{key}={value}" for key, value in jar.items())


def _jar_response_header(jar):
    encoded = base64.b64encode(json.dumps(jar).encode("utf-8")).decode("ascii")
    return encoded


@login_required
@require_GET
async def proxy(request, url):
    """Proxy allowlisted citation API requests, carrying cookies per call.

    Cookies for the external provider are kept by the caller (browser-side
    sessionStorage) and exchanged via X-Citation-Proxy-Cookies and
    X-Citation-Proxy-Jar so upstream cookie challenges (e.g. Anubis on Zenon)
    work even though several Aethonan workers serve requests.
    """
    if not _is_allowed_target(url):
        return HttpResponseForbidden()

    domain = urlsplit(url).hostname
    query_string = request.META.get("QUERY_STRING", "")
    if "\r" in query_string or "\n" in query_string:
        return HttpResponseForbidden()

    if domain == "api.crossref.org":
        mailto = f"mailto={settings.CONTACT_EMAIL}"
        query_string = f"{query_string}&{mailto}" if query_string else mailto
    if query_string:
        url = f"{url}?{query_string}"

    if not _is_allowed_target(url):
        return HttpResponseForbidden()

    jar = _parse_cookie_jar(
        request.headers.get("X-Citation-Proxy-Cookies", "")
    )

    out_headers = {
        "User-Agent": request.META.get("HTTP_USER_AGENT") or "Fidus Writer",
        "Accept": request.META.get("HTTP_ACCEPT") or "application/json",
    }
    if request.META.get("HTTP_ACCEPT_LANGUAGE"):
        out_headers["Accept-Language"] = request.META["HTTP_ACCEPT_LANGUAGE"]

    start_time = time.monotonic()
    response = None
    current_url = url

    try:
        async with AsyncClient(follow_redirects=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                headers = dict(out_headers)
                if jar:
                    headers["Cookie"] = _cookie_header_value(jar)
                remaining = TIMEOUT_BUDGET_SEC - (
                    time.monotonic() - start_time
                )
                if remaining <= 1:
                    break
                response = await client.get(
                    current_url,
                    headers=headers,
                    timeout=remaining,
                )
                _update_jar(jar, response)

                if (
                    response.status_code not in REDIRECT_CODES
                    or not response.headers.get("location")
                ):
                    break

                next_url = urljoin(current_url, response.headers["location"])
                if not _is_allowed_target(next_url):
                    break
                current_url = next_url
    except (HTTPError, ValueError, OSError) as exc:
        logger.warning("Citation proxy upstream request failed: %s", exc)
        return HttpResponse("Upstream request failed", status=502)

    if response is None:
        return HttpResponse("Upstream request timed out", status=504)

    content_type = response.headers.get("content-type") or "text/plain"
    resp = HttpResponse(
        response.content,
        status=response.status_code,
        content_type=content_type,
    )
    resp["X-Citation-Proxy-Jar"] = _jar_response_header(jar)
    resp["Cache-Control"] = "no-store"
    return resp
