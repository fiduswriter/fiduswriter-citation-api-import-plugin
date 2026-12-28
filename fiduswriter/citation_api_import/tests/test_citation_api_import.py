import hashlib
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from testing.live_server import ChannelsLiveServerTestCase
from testing.selenium_helper import SeleniumHelper


class CitationImportTest(SeleniumHelper, ChannelsLiveServerTestCase):
    fixtures = ["initial_documenttemplates.json", "initial_styles.json"]

    @classmethod
    def _mock_external_apis(cls):
        cls._orig_async_client_get = httpx.AsyncClient.get

        async def mock_get(self, url, **kwargs):
            if "api.crossref.org/v1/works?" in url:
                if "xss-payload" in url:
                    return httpx.Response(
                        200,
                        json={
                            "status": "ok",
                            "message": {
                                "items": [
                                    {
                                        "DOI": '10.1234/x" onmouseover="window.__xssDoi=1',
                                        "title": [
                                            '<img src=x onerror="window.__xssTitle=1">'
                                        ],
                                        "author": [
                                            {
                                                "family": "<b>Bad</b>",
                                                "given": "X",
                                            }
                                        ],
                                        "published": {"date-parts": [[2020]]},
                                        "abstract": "<p>Safe <script>window.__xssAbs=1</script></p>",
                                    }
                                ]
                            },
                        },
                    )
                return httpx.Response(
                    200,
                    json={
                        "status": "ok",
                        "message": {
                            "items": [
                                {
                                    "DOI": "10.1234/example-money",
                                    "title": ["Money and Banking"],
                                    "author": [
                                        {"family": "Smith", "given": "John"}
                                    ],
                                    "published": {"date-parts": [[2020]]},
                                    "abstract": "<p>An example abstract.</p>",
                                }
                            ]
                        },
                    },
                )
            if "api.crossref.org/v1/works/" in url and "/transform" in url:
                return httpx.Response(
                    200,
                    text="@article{example-money,\n"
                    "  author = {Smith, John},\n"
                    "  title = {Money and Banking},\n"
                    "  journal = {Journal},\n"
                    "  year = {2020}\n"
                    "}",
                )
            if "search.gesis.org/searchengine" in url:
                return httpx.Response(
                    200,
                    json={
                        "hits": {
                            "hits": [
                                {
                                    "_source": {
                                        "id": "gesis-fish-1",
                                        "type": "publication",
                                        "title": ["Fish Ecology"],
                                        "person": ["John Doe"],
                                        "date": "2021",
                                        "abstract": "About fish.",
                                    }
                                }
                            ]
                        }
                    },
                )
            if "search.gesis.org/services/bibtex.php" in url:
                return httpx.Response(
                    200,
                    text="@article{gesis-fish-1,\n"
                    "  author = {Doe, John},\n"
                    "  title = {Fish Ecology},\n"
                    "  journal = {Journal},\n"
                    "  year = {2021}\n"
                    "}",
                )
            if (
                "api.datacite.org/dois" in url
                and "/dois/application/" not in url
            ):
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": "10.1234/datacite-doi",
                                "type": "dois",
                                "attributes": {
                                    "doi": "10.1234/datacite-doi",
                                    "titles": [{"title": "Datacite Example"}],
                                    "creators": [
                                        {
                                            "givenName": "Jane",
                                            "familyName": "Doe",
                                        }
                                    ],
                                    "publicationYear": 2022,
                                    "descriptions": [
                                        {"description": "DataCite abstract"}
                                    ],
                                },
                            }
                        ]
                    },
                )
            if "api.datacite.org/dois/application/x-bibtex/" in url:
                return httpx.Response(
                    200,
                    text="@article{datacite,\n"
                    "  author = {Author},\n"
                    "  title = {Title},\n"
                    "  year = {2021}\n"
                    "}",
                )
            if "zenon.dainst.org" in url:
                headers = kwargs.get("headers") or {}
                cookie_header = headers.get("Cookie", "")
                has_auth = "techaro.lol-anubis-auth-test=1" in cookie_header
                if "/.within.website/x/cmd/anubis/api/pass-challenge" in url:
                    qs = parse_qs(urlparse(url).query)
                    cid = qs.get("id", [""])[0]
                    resp_hash = qs.get("response", [""])[0]
                    nonce = qs.get("nonce", [""])[0]
                    redir = qs.get("redir", [""])[0]
                    random_data = (
                        "0123456789abcdef0123456789abcdef0123456789abcdef"
                    )
                    expected = hashlib.sha256(
                        (random_data + nonce).encode("utf-8")
                    ).hexdigest()
                    verif_cookie_ok = (
                        "techaro.lol-anubis-cookie-verification-test="
                        "anubis-test-1"
                    ) in cookie_header
                    if (
                        cid == "anubis-test-1"
                        and resp_hash == expected
                        and expected.startswith("0")
                        and verif_cookie_ok
                        and redir
                    ):
                        return httpx.Response(
                            302,
                            headers=[
                                ("location", redir),
                                (
                                    "set-cookie",
                                    "techaro.lol-anubis-auth-test=1; Path=/",
                                ),
                            ],
                            text="Found",
                        )
                    return httpx.Response(403, text="invalid anubis challenge")
                if "/Export" in url:
                    if not has_auth:
                        return httpx.Response(
                            200, text="anubis_challenge login required"
                        )
                    return httpx.Response(
                        200,
                        text=(
                            "@article{zenon123,\n"
                            "  author = {Curie, Marie},\n"
                            "  title = {Glass in Antiquity},\n"
                            "  year = {1921}\n}"
                        ),
                    )
                if "/Search/Results" in url:
                    if has_auth:
                        return httpx.Response(
                            200,
                            text=(
                                '<ul class="record-list search-results-solr">'
                                '<li id="result0" class="result ajaxItem">'
                                '<input type="hidden" value="zenon123" class="hiddenId" />'
                                '<div class="col-sm-8 middle">'
                                '<div><a href="/Record/zenon123" class="title getFull">'
                                '<img src=x onerror="window.__zenonXss=1">Glass in Antiquity'
                                "</a></div><div>von "
                                '<a href="/Author/Home?author=Curie">'
                                "Curie, Marie, 1867-</a><br/>"
                                "Veröffentlicht in Aarhus 1921."
                                "</div></div></li></ul>"
                            ),
                            headers={"content-type": "text/html"},
                        )
                    challenge_json = json.dumps(
                        {
                            "rules": {"algorithm": "fast", "difficulty": 1},
                            "challenge": {
                                "id": "anubis-test-1",
                                "randomData": (
                                    "0123456789abcdef0123456789abcdef"
                                    "0123456789abcdef"
                                ),
                            },
                        }
                    )
                    return httpx.Response(
                        200,
                        text=(
                            '<html><head><script id="anubis_challenge" '
                            'type="application/json">'
                            + challenge_json
                            + "</script></head><body>"
                            "Making sure you are not a bot!</body></html>"
                        ),
                        headers=[
                            ("content-type", "text/html"),
                            (
                                "set-cookie",
                                "techaro.lol-anubis-cookie-verification-test="
                                "anubis-test-1; Path=/",
                            ),
                        ],
                    )
                return httpx.Response(200, text="<html><body></body></html>")
            if "europepmc" in url:
                return httpx.Response(200, json={"resultList": {"result": []}})
            return httpx.Response(404)

        httpx.AsyncClient.get = mock_get

    @classmethod
    def _unmock_external_apis(cls):
        httpx.AsyncClient.get = cls._orig_async_client_get

    @classmethod
    def setUpClass(cls):
        cls._mock_external_apis()
        super().setUpClass()
        cls.base_url = cls.live_server_url
        driver_data = cls.get_drivers(1)
        cls.driver = driver_data["drivers"][0]
        cls.client = driver_data["clients"][0]
        cls.driver.implicitly_wait(driver_data["wait_time"])
        cls.wait_time = driver_data["wait_time"]

    @classmethod
    def tearDownClass(cls):
        cls.driver.quit()
        super().tearDownClass()
        cls._unmock_external_apis()

    def setUp(self):
        self.user = self.create_user(
            username="Yeti", email="yeti@snowman.com", passtext="otter1"
        )

    def _assert_api_import_stylesheet_loaded(self):
        """The dialog stylesheet must come from STATIC_URL and load as CSS.

        Passing a bare "citation_api_import.css" to ensureCSS makes the
        browser resolve it relative to the current page (e.g.
        /bibliography/citation_api_import.css), which Django answers with a
        301 to an HTML page that the browser refuses to apply as CSS.
        """
        WebDriverWait(self.driver, 10).until(
            lambda driver: driver.execute_script(
                """
                var links = Array.from(
                    document.querySelectorAll('link[rel~="stylesheet"]')
                ).filter(function(l) {
                    return l.href.indexOf("citation_api_import.css") !== -1;
                });
                if (!links.length) {
                    return false;
                }
                return links.every(function(l) {
                    var path = new URL(l.href, document.baseURI).pathname;
                    if (path.indexOf("/bibliography/") === 0 ||
                            path.indexOf("/document/") === 0) {
                        return false;
                    }
                    try {
                        return !!(l.sheet && l.sheet.cssRules.length > 0);
                    } catch (e) {
                        return false;
                    }
                });
                """
            ),
            message="citation_api_import.css must load from static storage",
        )

    def test_import_on_bibliography_page(self):
        self.login_user(self.user, self.driver, self.client)
        self.driver.get(self.base_url + "/bibliography")
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Import from Database"]'
        ).click()
        self._assert_api_import_stylesheet_loaded()
        self.driver.find_element(By.ID, "bibimport-enable-crossref").click()
        self.driver.find_element(By.ID, "bibimport-search-text").send_keys(
            "Money"
        )
        WebDriverWait(self.driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button.api-import"))
        ).click()
        WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".edit-bib.fw-link-text")
            )
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".edit-bib.fw-link-text"
                )
            ),
            1,
        )

    def test_import_in_editor(self):
        self.login_user(self.user, self.driver, self.client)
        self.driver.get(self.base_url + "/")
        WebDriverWait(self.driver, self.wait_time).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, ".new_document button")
            )
        ).click()
        WebDriverWait(self.driver, self.wait_time).until(
            EC.presence_of_element_located((By.CLASS_NAME, "editor-toolbar"))
        )
        # Wait for the document webfonts to finish loading. Until they do, the
        # layout shifts and a click on .doc-body lands in the title part,
        # leaving the Cite toolbar button disabled.
        self.driver.set_script_timeout(30)
        self.driver.execute_async_script(
            "document.fonts.ready.then(() => "
            "arguments[arguments.length - 1]())"
        )
        self.driver.find_element(By.CSS_SELECTOR, ".doc-body").click()
        # Invoke the Cite toolbar action directly. Clicking the toolbar
        # button can race the toolbar's responsive re-render (overflow items
        # move to the "more" menu, replacing the button DOM); the toolbar click
        # handling itself is covered by the editor tests, while this test
        # focuses on the citation dialog plugin integration.
        self.driver.execute_script(
            "var ed = window.theApp.config.page;"
            "var item = ed.menu.toolbarModel.content.find("
            "  function(i){ return i.title === 'Cite' }"
            ");"
            "if (item && item.action) item.action(ed);"
        )
        WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located((By.ID, "configure-citation"))
        )
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Import from database"]'
        ).click()
        self._assert_api_import_stylesheet_loaded()
        self.assertEqual(
            len(self.driver.find_elements(By.ID, "bibimport-enable-gesis")),
            1,
        )
        self.driver.find_element(By.ID, "bibimport-enable-crossref").click()
        self.driver.find_element(By.ID, "bibimport-search-text").send_keys(
            "Money"
        )
        WebDriverWait(self.driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button.api-import"))
        ).click()
        self.assertEqual(
            len(self.driver.find_elements(By.CSS_SELECTOR, "span.delete")), 1
        )
        self.driver.find_element(
            By.XPATH, '//*[normalize-space()="Insert"]'
        ).click()
        WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "span.citation"))
        )
        self.assertEqual(
            len(self.driver.find_elements(By.CSS_SELECTOR, "span.citation")), 1
        )
        # Edit editor explicitly
        self.driver.get(self.base_url + "/")
        time.sleep(1)

    def test_crossref_results_escape_metadata(self):
        self.login_user(self.user, self.driver, self.client)
        self.driver.get(self.base_url + "/bibliography")
        self.driver.find_element(
            By.XPATH, '//button[contains(., "Import from Database")]'
        ).click()
        self._assert_api_import_stylesheet_loaded()
        self.driver.find_element(By.ID, "bibimport-enable-crossref").click()
        inp = self.driver.find_element(By.ID, "bibimport-search-text")
        self.driver.execute_script(
            "arguments[0].value = 'xss-payload';"
            "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
            inp,
        )
        WebDriverWait(self.driver, 15).until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    "#bibimport-search-result-crossref .api-import",
                )
            )
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, "#bibimport-search-result-crossref img"
                )
            ),
            0,
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, "#bibimport-search-result-crossref script"
                )
            ),
            0,
        )
        self.assertIsNone(
            self.driver.execute_script("return window.__xssTitle")
        )
        self.assertIsNone(self.driver.execute_script("return window.__xssAbs"))
        btn = self.driver.find_element(
            By.CSS_SELECTOR, "#bibimport-search-result-crossref .api-import"
        )
        self.assertIsNone(btn.get_attribute("onmouseover"))
        self.assertIsNone(btn.get_attribute("onclick"))
        self.assertEqual(
            btn.get_attribute("data-doi"),
            '10.1234/x" onmouseover="window.__xssDoi=1',
        )

    def test_zenon_anubis_human_check_flow(self):
        self.login_user(self.user, self.driver, self.client)
        self.driver.get(self.base_url + "/bibliography")
        self.driver.execute_script("window.sessionStorage.clear()")
        self.driver.find_element(
            By.XPATH, '//button[contains(., "Import from Database")]'
        ).click()
        self._assert_api_import_stylesheet_loaded()

        self.assertEqual(
            len(self.driver.find_elements(By.ID, "bibimport-enable-gesis")),
            1,
        )
        self.driver.find_element(By.ID, "bibimport-enable-zenon").click()
        self.driver.find_element(By.ID, "bibimport-search-text").send_keys(
            "glass"
        )

        verify_btn = WebDriverWait(self.driver, 15).until(
            EC.element_to_be_clickable((By.ID, "bibimport-zenon-verify"))
        )
        verify_btn.click()

        WebDriverWait(self.driver, 25).until(
            EC.element_to_be_clickable(
                (By.CSS_SELECTOR, "#bibimport-search-result-zenon .api-import")
            )
        )
        # XSS metadata must be rendered as text, not live DOM elements.
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, "#bibimport-search-result-zenon img"
                )
            ),
            0,
        )
        self.assertIsNone(
            self.driver.execute_script("return window.__zenonXss")
        )
        zenon_html = self.driver.find_element(
            By.ID, "bibimport-search-result-zenon"
        ).get_attribute("innerHTML")
        self.assertIn("Glass in Antiquity", zenon_html)
        # Author birth year 1867- must not be used as publication year 1921.
        self.assertIn("1921", zenon_html)
        self.assertNotIn("<p>1867</p>", zenon_html)

        self.driver.find_element(
            By.CSS_SELECTOR, "#bibimport-search-result-zenon .api-import"
        ).click()
        WebDriverWait(self.driver, 15).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".edit-bib.fw-link-text")
            )
        )
        self.assertEqual(
            len(
                self.driver.find_elements(
                    By.CSS_SELECTOR, ".edit-bib.fw-link-text"
                )
            ),
            1,
        )

    def _install_gesis_fetch_mock(self):
        source = """
        (function() {
            if (window.__gesisMockInstalled) return;
            window.__gesisMockInstalled = true;
            var origFetch = window.fetch.bind(window);
            window.fetch = function(input, init) {
                var url = typeof input === 'string' ? input : (input && input.url) || '';
                if (url.indexOf('https://search.gesis.org/searchengine') === 0) {
                    window.__gesisLastCred = (init && init.credentials) || 'same-origin';
                    window.__gesisCalls = (window.__gesisCalls || 0) + 1;
                    if (url.indexOf('blockme') !== -1) {
                        return Promise.resolve(new Response('blocked', {status: 403, headers: {'Content-Type': 'text/html'}}));
                    }
                    var payload = {
                        hits: {hits: [
                            {_id: 'rec-nodoi', _source: {
                                id: 'rec-nodoi', type: 'publication',
                                title: '<img src=x onerror="window.__gesisXss=1">Social Trust',
                                person: ['Smith, John', 'Doe, Jane'],
                                date: '2021',
                                coreJournalTitle: 'Journal of Trust',
                                abstract: ['An abstract about trust']
                            }},
                            {_id: 'rec-doi', _source: {
                                id: 'rec-doi', type: 'research_data',
                                title: 'Panel Dataset 2020',
                                person: ['Doe, Jane'],
                                date: '2020',
                                doi: 'https://doi.org/10.7802/1234'
                            }}
                        ]}
                    };
                    return Promise.resolve(new Response(
                        JSON.stringify(payload),
                        {status: 200, headers: {'Content-Type': 'application/json'}}
                    ));
                }
                return origFetch(input, init);
            };
        })();
        """
        result = self.driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument", {"source": source}
        )
        return result["identifier"]

    def _remove_gesis_fetch_mock(self, identifier):
        self.driver.execute_cdp_cmd(
            "Page.removeScriptToEvaluateOnNewDocument",
            {"identifier": identifier},
        )

    def test_gesis_direct_browser_search_and_local_bibtex(self):
        self.login_user(self.user, self.driver, self.client)
        ident = self._install_gesis_fetch_mock()
        try:
            self.driver.get(self.base_url + "/bibliography")
            self.driver.find_element(
                By.XPATH, '//button[contains(., "Import from Database")]'
            ).click()
            self._assert_api_import_stylesheet_loaded()

            self.driver.find_element(By.ID, "bibimport-enable-gesis").click()
            inp = self.driver.find_element(By.ID, "bibimport-search-text")
            self.driver.execute_script(
                "arguments[0].value = 'trust';"
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
                inp,
            )
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_all_elements_located(
                    (
                        By.CSS_SELECTOR,
                        "#bibimport-search-result-gesis .api-import",
                    )
                )
            )
            time.sleep(0.5)
            buttons = self.driver.find_elements(
                By.CSS_SELECTOR, "#bibimport-search-result-gesis .api-import"
            )
            self.assertEqual(len(buttons), 2)
            self.assertEqual(
                self.driver.execute_script("return window.__gesisLastCred"),
                "omit",
            )
            self.assertEqual(
                len(
                    self.driver.find_elements(
                        By.CSS_SELECTOR,
                        "#bibimport-search-result-gesis img",
                    )
                ),
                0,
            )
            self.assertIsNone(
                self.driver.execute_script("return window.__gesisXss")
            )
            self.assertIn(
                "Smith, John; Doe, Jane",
                self.driver.find_element(
                    By.ID, "bibimport-search-result-gesis"
                ).text,
            )

            # First item has no DOI -> local BibTeX built from metadata.
            buttons[0].click()
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, ".edit-bib.fw-link-text")
                )
            )
            self.assertEqual(
                len(
                    self.driver.find_elements(
                        By.CSS_SELECTOR, ".edit-bib.fw-link-text"
                    )
                ),
                1,
            )
        finally:
            self._remove_gesis_fetch_mock(ident)

    def test_gesis_doi_proxy_and_error_fallback(self):
        self.login_user(self.user, self.driver, self.client)
        ident = self._install_gesis_fetch_mock()
        try:
            self.driver.get(self.base_url + "/bibliography")
            self.driver.find_element(
                By.XPATH, '//button[contains(., "Import from Database")]'
            ).click()
            self.driver.find_element(By.ID, "bibimport-enable-gesis").click()
            inp = self.driver.find_element(By.ID, "bibimport-search-text")
            self.driver.execute_script(
                "arguments[0].value = 'panel';"
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
                inp,
            )
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_all_elements_located(
                    (
                        By.CSS_SELECTOR,
                        "#bibimport-search-result-gesis .api-import",
                    )
                )
            )
            time.sleep(0.5)
            buttons = self.driver.find_elements(
                By.CSS_SELECTOR, "#bibimport-search-result-gesis .api-import"
            )
            self.assertEqual(len(buttons), 2)

            # Second item has a DOI -> BibTeX via DataCite proxy.
            buttons[1].click()
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, ".edit-bib.fw-link-text")
                )
            )
            self.assertEqual(
                len(
                    self.driver.find_elements(
                        By.CSS_SELECTOR, ".edit-bib.fw-link-text"
                    )
                ),
                1,
            )

            # Reopen dialog and search "blockme" -> 403 -> fallback link.
            self.driver.find_element(
                By.XPATH, '//button[contains(., "Import from Database")]'
            ).click()
            self.driver.find_element(By.ID, "bibimport-enable-gesis").click()
            inp2 = self.driver.find_element(By.ID, "bibimport-search-text")
            self.driver.execute_script(
                "arguments[0].value = 'blockme';"
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));",
                inp2,
            )
            link = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located(
                    (
                        By.CSS_SELECTOR,
                        '#bibimport-search-result-gesis a[target="_blank"]',
                    )
                )
            )
            self.assertTrue(
                link.get_attribute("href").startswith(
                    "https://search.gesis.org/?source="
                )
            )
            self.assertIn("noopener", link.get_attribute("rel"))

            uncaught = [
                entry
                for entry in self.driver.get_log("browser")
                if entry.get("level") == "SEVERE"
                and "Uncaught" in entry.get("message", "")
            ]
            self.assertEqual(uncaught, [])
        finally:
            self._remove_gesis_fetch_mock(ident)
