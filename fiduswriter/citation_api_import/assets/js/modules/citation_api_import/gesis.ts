import {addAlert, escapeText} from "fwtoolkit"

import {searchApiResultGesisTemplate} from "./templates"

const GESIS_SEARCH_API = "https://search.gesis.org/searchengine"
const GESIS_UI_ORIGIN = "https://search.gesis.org"
const DOI_RE = /10\.\d{4,9}\/[A-Za-z0-9._;/():+-]+/

const cleanBibValue = value => {
    const str = value === null || value === undefined ? "" : String(value)
    return str.replace(/[{}]/g, "").replace(/\s+/g, " ").trim()
}

export const extractGesisDoi = item => {
    if (!item || typeof item !== "object") {
        return ""
    }
    // Never use doi_scale (that is a related measurement instrument's DOI).
    const candidates = []
    if (Array.isArray(item.doi)) {
        candidates.push(...item.doi)
    } else if (item.doi) {
        candidates.push(item.doi)
    }
    if (item.handle) {
        candidates.push(item.handle)
    }
    if (Array.isArray(item.links)) {
        item.links.forEach(link => {
            if (!link) {
                return
            }
            if (link.label === "DOI" && link.link) {
                candidates.push(link.link)
            }
        })
    }
    if (item.current_version) {
        candidates.push(item.current_version)
    }

    for (const candidate of candidates) {
        const str = String(candidate || "")
            .replace(/^https?:\/\/(dx\.)?doi\.org\//i, "")
            .replace(/^doi:\s*/i, "")
            .trim()
        const match = str.match(DOI_RE)
        if (match) {
            const doi = match[0].replace(/[.,;\s]+$/, "")
            if (/^10\.\d{4,9}\/[A-Za-z0-9._;/():+-]+$/.test(doi)) {
                return doi
            }
        }
    }
    return ""
}

export const buildLocalGesisBibtex = (item, doi = "") => {
    const title = Array.isArray(item.title)
        ? item.title[0] || ""
        : item.title || ""
    const authors = Array.isArray(item.person)
        ? item.person
              .map(p => cleanBibValue(p))
              .filter(p => p)
              .join(" and ")
        : cleanBibValue(item.person || "")
    const dateText = String(item.date || "")
    const yearMatch = dateText.match(/\b(?:18|19|20)\d{2}\b/)
    const year = yearMatch ? yearMatch[0] : ""
    const journal = cleanBibValue(
        item.coreJournalTitle ||
            (Array.isArray(item.journal) ? item.journal[0] : item.journal) ||
            ""
    )
    const publisher = Array.isArray(item.publisher)
        ? item.publisher.join("; ")
        : item.publisher || ""

    let entryType = "misc"
    if (journal) {
        entryType = "article"
    } else if (item.type === "publication" && publisher) {
        entryType = "book"
    }

    const keyBase = String(item.id || item._id || "record").replace(
        /[^A-Za-z0-9_-]/g,
        "_"
    )
    const fields = []
    if (authors) {
        fields.push(`  author = {${authors}}`)
    }
    fields.push(`  title = {${cleanBibValue(title)}}`)
    if (year) {
        fields.push(`  year = {${year}}`)
    }
    if (journal) {
        fields.push(`  journal = {${journal}}`)
    }
    if (publisher) {
        fields.push(`  publisher = {${cleanBibValue(publisher)}}`)
    }
    if (doi) {
        fields.push(`  doi = {${doi}}`)
    }
    if (item.urn) {
        fields.push(`  urn = {${cleanBibValue(item.urn)}}`)
    }

    return `@${entryType}{gesis-${keyBase},\n${fields.join(",\n")}\n}`
}

export class GesisSearcher {
    constructor(importer) {
        this.importer = importer
        this.id = "gesis"
        this.name = "GESIS"
        this.lookupSeq = 0
        this.itemCache = new Map()
    }

    _buildSearchQuery(searchTerm) {
        return {
            size: 5,
            query: {
                bool: {
                    must: [
                        {
                            query_string: {
                                query: searchTerm,
                                default_operator: "AND"
                            }
                        }
                    ],
                    filter: [
                        {
                            terms: {
                                type: [
                                    "publication",
                                    "research_data",
                                    "instruments_tools"
                                ]
                            }
                        }
                    ]
                }
            }
        }
    }

    _gesisUiUrl(searchQuery) {
        return `${GESIS_UI_ORIGIN}/?source=${encodeURIComponent(
            JSON.stringify(searchQuery)
        )}`
    }

    _externalLinkHtml(searchQuery) {
        const url = escapeText(this._gesisUiUrl(searchQuery))
        return `<p class="cai-gesis-external"><a href="${url}" target="_blank" rel="noopener noreferrer">${escapeText(gettext("Open this search on GESIS in a new tab"))}</a></p>`
    }

    _renderFallback(searchEl, searchQuery, messageText) {
        if (!searchEl || !searchEl.isConnected) {
            return
        }
        searchEl.innerHTML = `<div class="cai-verify-box"><p>${escapeText(messageText)}</p>${this._externalLinkHtml(searchQuery)}</div>`
    }

    bind() {
        document
            .querySelectorAll("#bibimport-search-result-gesis .api-import")
            .forEach(resultEl => {
                const id = resultEl.dataset.id
                resultEl.addEventListener("click", () => this.getBibtex(id))
            })
    }

    lookup(searchTerm) {
        const seq = ++this.lookupSeq
        const searchQuery = this._buildSearchQuery(searchTerm)
        // GESIS /searchengine returns Access-Control-Allow-Origin headers and
        // works directly from a user's browser (their own IP and browser
        // headers), whereas our server IP is Cloudflare-blocked. Omit cookies:
        // GESIS sets CORS without needing any cookies, and sending
        // cf_clearance cookies can actually trigger 403s.
        const params = new URLSearchParams({
            source: JSON.stringify(searchQuery),
            source_content_type: "application/json"
        })
        const searchUrl = `${GESIS_SEARCH_API}?${params.toString()}`

        return fetch(searchUrl, {
            method: "GET",
            credentials: "omit"
        })
            .then(response => {
                if (!response.ok) {
                    throw new Error("HTTP " + response.status)
                }
                return response.json()
            })
            .then(json => {
                if (seq !== this.lookupSeq) {
                    return
                }
                const searchEl = document.getElementById(
                    "bibimport-search-result-gesis"
                )
                if (!searchEl) {
                    return
                }
                const hits = json.hits?.hits || []
                const items = hits
                    .map(hit => {
                        const source =
                            hit && hit["_source"] ? hit["_source"] : null
                        if (!source) {
                            return null
                        }
                        const item = {
                            ...source,
                            id: source.id || hit._id || "",
                            type: source.type || "publication"
                        }
                        this.itemCache.set(item.id, item)
                        return item
                    })
                    .filter(item => item && item.id)

                searchEl.innerHTML = items.length
                    ? this._externalLinkHtml(searchQuery) +
                      searchApiResultGesisTemplate({items})
                    : this._externalLinkHtml(searchQuery)
                this.bind()
            })
            .catch(error => {
                if (seq !== this.lookupSeq) {
                    return
                }
                console.error("GESIS direct browser search failed:", error)
                const searchEl = document.getElementById(
                    "bibimport-search-result-gesis"
                )
                this._renderFallback(
                    searchEl,
                    searchQuery,
                    gettext(
                        "Direct GESIS search could not be reached from your browser. You can still run this search directly on GESIS:"
                    )
                )
            })
    }

    _fetchDoiBibtex(doi) {
        const dataciteUrl = `/api/citation_api_import/proxy/https://api.datacite.org/dois/application/x-bibtex/${doi}`
        const crossrefUrl = `/api/citation_api_import/proxy/https://api.crossref.org/v1/works/${encodeURIComponent(
            doi
        )}/transform`
        return fetch(dataciteUrl, {
            method: "GET",
            credentials: "include"
        })
            .then(response => {
                if (response.ok) {
                    return response.text()
                }
                return fetch(crossrefUrl, {
                    method: "GET",
                    credentials: "include",
                    headers: {Accept: "application/x-bibtex"}
                }).then(crResponse => {
                    if (!crResponse.ok) {
                        throw new Error("DOI BibTeX lookup failed")
                    }
                    return crResponse.text()
                })
            })
            .then(text => {
                if (!text || text.includes("<html") || !text.includes("@")) {
                    throw new Error("No valid BibTeX from DOI transform")
                }
                return text
            })
    }

    getBibtex(id) {
        const item = this.itemCache.get(id) || {id}
        const doi = extractGesisDoi(item)

        const importFrom = promise =>
            promise
                .then(bibtex => this.importer.importBibtex(bibtex))
                .then(() => {
                    this.importer.dialog.close()
                    return true
                })

        const withDoi = doi
            ? importFrom(this._fetchDoiBibtex(doi)).catch(() =>
                  importFrom(Promise.resolve(buildLocalGesisBibtex(item, doi)))
              )
            : importFrom(Promise.resolve(buildLocalGesisBibtex(item, "")))

        return withDoi.catch(error => {
            console.error("GESIS BibTeX import failed:", error)
            addAlert(
                "warning",
                gettext(
                    "Could not import this record from GESIS. Please try again or open GESIS in a new tab."
                )
            )
        })
    }
}
