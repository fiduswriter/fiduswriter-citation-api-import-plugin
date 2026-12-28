import base64
import inspect
import json
from types import SimpleNamespace
from urllib.parse import quote
from unittest.mock import AsyncMock, patch

from django.contrib.auth.models import AnonymousUser
from django.test import AsyncRequestFactory, SimpleTestCase

import httpx

from citation_api_import import views


class CitationProxyUnitTest(SimpleTestCase):
    def setUp(self):
        self.factory = AsyncRequestFactory()

    def _request(
        self, method="get", url="/proxy/", authenticated=True, **extra
    ):
        headers = extra.pop("http", {})
        req = getattr(self.factory, method)(url, headers=headers)
        req.user = (
            SimpleNamespace(is_authenticated=True)
            if authenticated
            else AnonymousUser()
        )

        async def auser():
            return req.user

        req.auser = auser
        return req

    async def _call(self, req, target_url):
        res = views.proxy(req, target_url)
        if inspect.isawaitable(res):
            res = await res
        return res

    async def test_auth_and_method_enforced(self):
        anon_res = await self._call(
            self._request(authenticated=False),
            "https://api.crossref.org/v1/works",
        )
        self.assertEqual(anon_res.status_code, 302)

        post_req = self._request(method="post")
        post_res = views.proxy(post_req, "https://api.crossref.org/v1/works")
        if inspect.isawaitable(post_res):
            post_res = await post_res
        self.assertEqual(post_res.status_code, 405)

    async def test_allowlist_and_malformed_urls_rejected(self):
        bad_urls = [
            "https://evil.example.com/works",
            "http://api.crossref.org/v1/works",
            "x",
            "https://zenon.dainst.org.evil.com/Search/Results",
            "https://api.crossref.org@evil.example.com/works",
            "https://user:pass@api.crossref.org/v1/works",
            "file:///etc/passwd",
        ]
        for bad in bad_urls:
            with self.subTest(url=bad):
                res = await self._call(self._request(), bad)
                self.assertEqual(res.status_code, 403)

    async def test_cookie_jar_round_trip_and_redirects(self):
        calls = []

        async def fake_get(url, **kwargs):
            calls.append((url, kwargs.get("headers", {})))
            if len(calls) == 1:
                self.assertNotIn("Cookie", kwargs["headers"])
                return httpx.Response(
                    302,
                    headers=[
                        (
                            "location",
                            "https://zenon.dainst.org/.within.website/x/cmd/anubis/api/pass-challenge?step=1",
                        ),
                        (
                            "set-cookie",
                            "techaro-verif=abc123; Path=/; Secure",
                        ),
                        ("set-cookie", "PHPSESSID=sess42; Path=/; HttpOnly"),
                    ],
                    text="Found",
                )
            self.assertIn("techaro-verif=abc123", kwargs["headers"]["Cookie"])
            self.assertIn("PHPSESSID=sess42", kwargs["headers"]["Cookie"])
            return httpx.Response(
                200,
                headers={
                    "content-type": "text/html; charset=utf-8",
                    "set-cookie": "techaro-auth=xyz789; Path=/; HttpOnly",
                },
                text="<html><body>real results</body></html>",
            )

        req = self._request(
            http={"X-Citation-Proxy-Cookies": quote(json.dumps({}))}
        )
        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get,
        ):
            res = await self._call(
                req,
                "https://zenon.dainst.org/Search/Results?lookfor=fish",
            )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.content, b"<html><body>real results</body></html>"
        )
        self.assertIn("text/html", res["Content-Type"])
        self.assertEqual(res["Cache-Control"], "no-store")
        jar = json.loads(
            base64.b64decode(res["X-Citation-Proxy-Jar"]).decode("utf-8")
        )
        self.assertEqual(jar.get("techaro-verif"), "abc123")
        self.assertEqual(jar.get("PHPSESSID"), "sess42")
        self.assertEqual(jar.get("techaro-auth"), "xyz789")
        self.assertEqual(len(calls), 2)

        # Browser sends jar back on next request -> upstream receives cookies.
        seen_cookie = []

        async def fake_get_again(url, **kwargs):
            seen_cookie.append(kwargs["headers"].get("Cookie", ""))
            return httpx.Response(200, text="ok")

        req2 = self._request(
            http={"X-Citation-Proxy-Cookies": quote(json.dumps(jar))}
        )
        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get_again,
        ):
            res2 = await self._call(
                req2, "https://zenon.dainst.org/Record/1/Export?style=BibTeX"
            )
        self.assertEqual(res2.status_code, 200)
        self.assertTrue(
            any("techaro-auth=xyz789" in c for c in seen_cookie), seen_cookie
        )

    async def test_cookie_header_injection_dropped(self):
        seen = {}

        async def fake_get(url, **kwargs):
            seen["headers"] = kwargs["headers"]
            return httpx.Response(200, text="ok")

        bad_jar = {
            "good-cookie": "ok",
            "evil\r\nX-Inject": "bad",
            "alsobad": "value\r\nInjected: 1",
        }
        req = self._request(
            http={"X-Citation-Proxy-Cookies": quote(json.dumps(bad_jar))}
        )
        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get,
        ):
            res = await self._call(
                req, "https://api.crossref.org/v1/works?query=x"
            )
        self.assertEqual(res.status_code, 200)
        cookie_header = seen["headers"].get("Cookie", "")
        self.assertEqual(cookie_header, "good-cookie=ok")
        self.assertNotIn("X-Inject", seen["headers"])

    async def test_non_allowlisted_redirect_not_followed(self):
        calls = []

        async def fake_get(url, **kwargs):
            calls.append(url)
            return httpx.Response(
                302,
                headers=[
                    ("location", "https://169.254.169.254/latest/meta-data")
                ],
                text="redirect",
            )

        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get,
        ):
            res = await self._call(
                self._request(), "https://zenon.dainst.org/Search/Results"
            )
        self.assertEqual(len(calls), 1)
        self.assertEqual(res.status_code, 302)

    async def test_upstream_timeout_returns_502(self):
        async def fake_get(url, **kwargs):
            raise httpx.ConnectTimeout("simulated timeout")

        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get,
        ):
            res = await self._call(
                self._request(), "https://api.crossref.org/v1/works"
            )
        self.assertEqual(res.status_code, 502)

    async def test_crossref_mailto_and_query_string_forwarded(self):
        seen_urls = []

        async def fake_get(url, **kwargs):
            seen_urls.append(url)
            return httpx.Response(200, json={"status": "ok"})

        req = self._request()
        req.META["QUERY_STRING"] = "query.bibliographic=fish&rows=5"
        with patch(
            "httpx.AsyncClient.get",
            new_callable=AsyncMock,
            side_effect=fake_get,
        ):
            res = await self._call(req, "https://api.crossref.org/v1/works")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(
            any("query.bibliographic=fish" in u for u in seen_urls)
        )
        self.assertTrue(any("mailto=" in u for u in seen_urls))
