import {getJson} from "fwtoolkit"

import {searchApiResultDataciteTemplate} from "./templates"

export class DataciteSearcher {
    constructor(importer) {
        this.importer = importer
        this.id = "datacite"
        this.name = "Datacite"
    }

    bind() {
        document
            .querySelectorAll("#bibimport-search-result-datacite .api-import")
            .forEach(resultEl => {
                const doi = resultEl.dataset.doi
                resultEl.addEventListener("click", () => this.getBibtex(doi))
            })
    }

    lookup(searchTerm) {
        return getJson(
            "/api/citation_api_import/proxy/https://api.datacite.org/dois",
            {query: searchTerm, "page[size]": "5"}
        ).then(json => {
            const items = (json?.data || []).map(hit => {
                const attr = hit.attributes || {}
                return {
                    doi: attr.doi,
                    title: attr.titles?.[0]?.title || attr.title || "",
                    author: (attr.creators || []).map(c => ({
                        literal:
                            c.name ||
                            [c.givenName, c.familyName]
                                .filter(Boolean)
                                .join(" ")
                    })),
                    published: attr.publicationYear || attr.published || "",
                    description: (
                        attr.descriptions?.[0]?.description ||
                        attr.description ||
                        ""
                    )
                        .replace(/<[^>]+>/g, " ")
                        .trim()
                }
            })
            const searchEl = document.getElementById(
                "bibimport-search-result-datacite"
            )
            if (!searchEl) {
                // window was closed before result was ready.
                return
            }
            if (items.length) {
                searchEl.innerHTML = searchApiResultDataciteTemplate({items})
            } else {
                searchEl.innerHTML = ""
            }
            this.bind()
        })
    }

    getBibtex(doi) {
        this.importer.dialog.close()
        fetch(
            `/api/citation_api_import/proxy/https://api.datacite.org/dois/application/x-bibtex/${doi}`,
            {
                method: "GET"
            }
        )
            .then(response => {
                if (!response.ok) {
                    throw new Error("HTTP " + response.status)
                }
                return response.text()
            })
            .then(bibtex => this.importer.importBibtex(bibtex))
            .catch(error =>
                console.error("DataCite BibTeX import failed:", error)
            )
    }
}
