import {addAlert, escapeText} from "fwtoolkit"

import {
    buildAnubisPassChallengeUrl,
    extractAnubisChallengeFromHtml,
    solveAnubisPow
} from "./anubis"
import {fetchViaProxy} from "./proxy_client"
import {searchApiResultZenonTemplate} from "./templates"

const ZENON_ORIGIN = "https://zenon.dainst.org"
const ZENON_DOMAIN = "zenon.dainst.org"
const SEARCH_PATH = "/Search/Results"
const SUPPORTED_POW_ALGORITHMS = new Set(["fast", "slow", "sha256"])

// Function to clean names
const cleanName = name => {
    // Remove dates (e.g., "1943-", "1856-1938")
    let cleanedName = String(name || "").replace(/,?\s*\d{4}(-\d{0,4})?/g, "")

    // Remove trailing commas and periods unless it's an abbreviation
    cleanedName = cleanedName.replace(/([^A-Za-z])[.,]+$/, "$1")

    return cleanedName.trim() // Trim any extra spaces
}

export class ZenonSearcher {
    constructor(importer) {
        this.importer = importer
        this.id = "zenon"
        this.name = "Zenon"
        this.lookupSeq = 0
    }

    bind() {
        document
            .querySelectorAll("#bibimport-search-result-zenon .api-import")
            .forEach(resultEl => {
                const id = resultEl.dataset.id
                resultEl.addEventListener("click", () => this.getBibtex(id))
            })
    }

    _searchExternalUrl(searchTerm) {
        const params = new URLSearchParams()
        params.set("lookfor", searchTerm)
        params.set("type", "AllFields")
        params.set("submit", "Find")
        return `${ZENON_ORIGIN}${SEARCH_PATH}?${params.toString()}`
    }

    _parseItems(html) {
        const doc = new DOMParser().parseFromString(html, "text/html")
        const items = Array.from(doc.querySelectorAll("li.result"))
            .map(el => {
                if (!el || el.textContent.length === 0) {
                    return false
                }
                const idInput = el.querySelector("input.hiddenId")
                const id = idInput ? idInput.value : ""
                if (!id) {
                    return false
                }
                const titleEl = el.querySelector("a.title")
                const title = titleEl ? titleEl.textContent.trim() : ""
                const authors = Array.from(
                    el.querySelectorAll('a[href*="/Author/"]')
                )
                    .map(a => cleanName(a.textContent))
                    .filter(name => name)

                // Extract publication year from publication info without
                // picking up birth/death years in author names.
                let published = "Unknown"
                const pubEl = el.querySelector(".col-sm-8.middle")
                if (pubEl) {
                    const clone = pubEl.cloneNode(true)
                    clone
                        .querySelectorAll("a.title, a[href*='/Author/']")
                        .forEach(node => node.remove())
                    const yearMatch = (clone.textContent || "").match(
                        /\b(?:18|19|20)\d{2}\b/
                    )
                    if (yearMatch) {
                        published = yearMatch[0]
                    }
                }
                return {
                    id,
                    authors,
                    published,
                    title
                }
            })
            .filter(item => item)
        return items
    }

    _renderResults(searchEl, html) {
        const items = this._parseItems(html)
        if (!searchEl || !searchEl.isConnected) {
            return
        }
        searchEl.innerHTML = items.length
            ? searchApiResultZenonTemplate({items})
            : ""
        this.bind()
    }

    _renderChallengeCard(searchEl, challengeData, searchTerm, messageText) {
        if (!searchEl || !searchEl.isConnected) {
            return
        }
        searchEl.innerHTML = `<div class="cai-verify-box">
            <p class="cai-verify-title"><strong>${escapeText(gettext("Zenon human verification"))}</strong></p>
            <p>${escapeText(gettext("Zenon protects its catalogue with a short calculation (Anubis proof-of-work) to make sure visitors are human. You can run this check right here."))}</p>
            <button type="button" id="bibimport-zenon-verify" class="fw-button fw-green">
                ${escapeText(gettext("Verify for Zenon"))}
            </button>
            <div class="cai-verify-progress-wrap">
                <progress id="bibimport-zenon-progress" max="100" value="0" hidden></progress>
            </div>
            <div id="bibimport-zenon-verify-status" class="cai-verify-status" aria-live="polite">${escapeText(messageText || "")}</div>
            <p class="cai-verify-external"><a href="${ZENON_ORIGIN}/" target="_blank" rel="noopener noreferrer">${escapeText(gettext("Or open Zenon in a new browser tab"))}</a></p>
        </div>`

        const button = searchEl.querySelector("#bibimport-zenon-verify")
        if (button) {
            button.addEventListener("click", () =>
                this._verifyAndSearch(
                    searchTerm,
                    challengeData,
                    searchEl,
                    button
                )
            )
        }
    }

    async _verifyAndSearch(searchTerm, challengeData, searchEl, button) {
        const statusEl = searchEl.querySelector(
            "#bibimport-zenon-verify-status"
        )
        const progressEl = searchEl.querySelector("#bibimport-zenon-progress")
        const setStatus = text => {
            if (statusEl && statusEl.isConnected) {
                statusEl.textContent = text
            }
        }

        const rules = challengeData.rules || {}
        const algorithm = String(rules.algorithm || "fast")
        const difficulty = Number(rules.difficulty) || 1
        if (!SUPPORTED_POW_ALGORITHMS.has(algorithm)) {
            setStatus(
                gettext(
                    "This Zenon verification type cannot be solved inside Fidus Writer yet. Please use the link below to open Zenon directly."
                )
            )
            return
        }
        if (
            typeof crypto === "undefined" ||
            typeof crypto.subtle === "undefined"
        ) {
            setStatus(
                gettext(
                    "Secure crypto functions are not available in this browser. Please use the link below to open Zenon directly."
                )
            )
            return
        }

        button.disabled = true
        button.classList.add("fw-disabled")
        if (progressEl) {
            progressEl.hidden = false
            progressEl.value = 0
        }

        try {
            setStatus(
                `${gettext("Solving Zenon verification...")} (${gettext("difficulty")} ${difficulty})`
            )
            const {hash, nonce, elapsedTime} = await solveAnubisPow(
                challengeData.challenge.randomData,
                difficulty,
                {
                    onProgress: ({attempts}) => {
                        // Hex difficulty 2 is ~256 hashes, so map attempts
                        // onto the expected number for a rough progress feel.
                        const expected = Math.pow(16, difficulty)
                        const pct = Math.min(
                            95,
                            Math.round((attempts / expected) * 100)
                        )
                        if (progressEl && progressEl.isConnected) {
                            progressEl.value = pct
                        }
                    }
                }
            )
            if (progressEl && progressEl.isConnected) {
                progressEl.value = 100
            }
            setStatus(gettext("Verification calculated. Loading results..."))

            const passUrl = buildAnubisPassChallengeUrl({
                origin: ZENON_ORIGIN,
                challengeId: challengeData.challenge.id,
                hash,
                nonce,
                redir: this._searchExternalUrl(searchTerm),
                elapsedTime
            })
            const response = await fetchViaProxy(passUrl, {
                accept: "text/html",
                domain: ZENON_DOMAIN
            })
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`)
            }
            const html = await response.text()
            const newChallenge = extractAnubisChallengeFromHtml(html)
            if (newChallenge) {
                this._renderChallengeCard(
                    searchEl,
                    newChallenge,
                    searchTerm,
                    gettext(
                        "Zenon asked for another check. Please click Verify again."
                    )
                )
                return
            }
            this._renderResults(searchEl, html)
        } catch (error) {
            console.error("Zenon verification failed:", error)
            setStatus(
                gettext(
                    "Verification failed. Please try again or open Zenon in a new tab."
                )
            )
            button.disabled = false
            button.classList.remove("fw-disabled")
            if (progressEl) {
                progressEl.hidden = true
            }
        }
    }

    lookup(searchTerm) {
        const seq = ++this.lookupSeq
        return fetchViaProxy(`${ZENON_ORIGIN}${SEARCH_PATH}`, {
            params: {lookfor: searchTerm, type: "AllFields", submit: "Find"},
            accept: "text/html",
            domain: ZENON_DOMAIN
        })
            .then(response => {
                if (!response.ok) {
                    throw new Error("HTTP " + response.status)
                }
                return response.text()
            })
            .then(html => {
                if (seq !== this.lookupSeq) {
                    // A newer search superseded this one.
                    return
                }
                const searchEl = document.getElementById(
                    "bibimport-search-result-zenon"
                )
                if (!searchEl) {
                    // window was closed before result was ready.
                    return
                }
                const challenge = extractAnubisChallengeFromHtml(html)
                if (challenge) {
                    this._renderChallengeCard(
                        searchEl,
                        challenge,
                        searchTerm,
                        ""
                    )
                    return
                }
                this._renderResults(searchEl, html)
            })
            .catch(error => {
                if (seq !== this.lookupSeq) {
                    return
                }
                const searchEl = document.getElementById(
                    "bibimport-search-result-zenon"
                )
                if (searchEl) {
                    searchEl.textContent = gettext(
                        "Zenon search failed. Please try again later or open Zenon directly."
                    )
                }
                throw error
            })
    }

    getBibtex(id) {
        return fetchViaProxy(
            `${ZENON_ORIGIN}/Record/${encodeURIComponent(id)}/Export`,
            {
                params: {style: "BibTeX"},
                accept: "application/x-bibtex, text/plain",
                domain: ZENON_DOMAIN
            }
        )
            .then(response => {
                if (!response.ok) {
                    throw new Error("HTTP " + response.status)
                }
                return response.text()
            })
            .then(bibtex => {
                if (bibtex.includes("anubis_challenge")) {
                    throw new Error("Zenon returned a new human check")
                }
                return this.importer.importBibtex(bibtex).then(() => {
                    this.importer.dialog.close()
                })
            })
            .catch(error => {
                console.error("Zenon BibTeX import failed:", error)
                addAlert(
                    "warning",
                    gettext(
                        "Could not import this record from Zenon. Please try again after verifying for Zenon."
                    )
                )
            })
    }
}
