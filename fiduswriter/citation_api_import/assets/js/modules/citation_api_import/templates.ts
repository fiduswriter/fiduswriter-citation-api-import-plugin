import {escapeText} from "fwtoolkit"

const esc = value =>
    escapeText(value === null || value === undefined ? "" : String(value))

const truncate = (value, maxLength) => {
    const text = value === null || value === undefined ? "" : String(value)
    return text.length < maxLength
        ? esc(text)
        : `${esc(text.substring(0, maxLength))}...`
}

export const searchApiTemplate = ({searchers}) =>
    `<p>
        <input id="bibimport-search-text" class="linktitle" type="text" value=""
                placeholder="${esc(gettext("Title, Author, DOI, etc."))}"><br>
        ${searchers.map(searcher => `<input type="checkbox" class="bibimport-search-enabled" id="bibimport-enable-${esc(searcher.id)}">&nbsp;${esc(searcher.name)}`).join(" ")}
        <button id="bibimport-search-button" class="fw-button fw-dark" type="button">
            ${esc(gettext("search"))}
        </button>
    </p>
    <div id="bibimport-search-header"></div>
    ${searchers.map(searcher => `<div id="bibimport-search-result-${esc(searcher.id)}" class="bibimport-search-result"></div>`).join("")}`

export const searchApiResultGesisTemplate = ({items}) => {
    return (
        '<h3 class="fw-green-title">GESIS Search</h3><table class="fw-data-table fw-large dataTable-table">' +
        `<tr>
            <th></th>
            <th>${esc(gettext("Title"))}</th>
            <th>${esc(gettext("Author(s)"))}</th>
            <th>${esc(gettext("Published"))}</th>
            <th>${esc(gettext("Abstract"))}</th>
        </tr>` +
        items
            .map(item => {
                const itemTitle = item.title
                    ? typeof item.title === "object"
                        ? item.title[0]
                        : item.title
                    : ""
                const itemAbstract = item.abstract
                    ? typeof item.abstract === "object"
                        ? item.abstract[0]
                        : item.abstract
                    : ""
                const authors = Array.isArray(item.person)
                    ? item.person.join("; ")
                    : item.person || ""
                return `<tr class="item">
                <td><button type="button"
                        class="api-import fw-button fw-orange fw-small"
                        data-id="${esc(item.id)}"
                        data-type="${esc(item.type)}"
                >
                    ${esc(gettext("Import"))}
                </button></td>
                <td>
                ${itemTitle ? `<h3>${esc(itemTitle)}</h3>` : ""}
                </td>
                <td>
                    ${authors ? `<p>${esc(authors)}</p>` : ""}
                </td>
                <td>
                    ${item.date ? `<p>${esc(item.date)}</p>` : ""}
                </td>
                <td>
                    ${itemAbstract ? `<p>${truncate(itemAbstract, 200)}</p>` : ""}
                </td>
            </tr>`
            })
            .join("") +
        "</table>"
    )
}

export const searchApiResultDataciteTemplate = ({items}) => {
    return (
        '<h3 class="fw-green-title">Datacite</h3><table class="fw-data-table fw-large dataTable-table">' +
        `<tr>
            <th></th>
            <th>${esc(gettext("Title"))}</th>
            <th>${esc(gettext("Author(s)"))}</th>
            <th>${esc(gettext("Published"))}</th>
            <th>${esc(gettext("DOI"))}</th>
            <th>${esc(gettext("Description"))}</th>
        </tr>` +
        items
            .map(
                item =>
                    `<tr class="item">
                <td><button type="button" class="api-import fw-button fw-orange fw-small"
                        data-doi="${esc(String(item.doi || ""))}">
                    ${esc(gettext("Import"))}
                </button></td>
                <td><h3>
                    ${esc(item.title)}
                </h3></td>
                <td>
                ${
                    Array.isArray(item.author) && item.author.length
                        ? `<p>
                        ${item.author
                            .map(author =>
                                author.literal
                                    ? esc(String(author.literal))
                                    : `${esc(String(author.family || ""))} ${esc(
                                          String(author.given || "")
                                      )}`.trim()
                            )
                            .join(", ")}
                    </p>`
                        : ""
                }
                </td>
                <td>
                    ${item.published ? `<p>${esc(item.published)}</p>` : ""}
                </td>
                <td>
                    ${item.doi ? `<p>${esc(item.doi)}</p>` : ""}
                </td>
                <td>
                    ${item.description ? `<p>${truncate(item.description, 200)}</p>` : ""}
                </td>
            </tr>`
            )
            .join("") +
        "</table>"
    )
}

export const searchApiResultPubmedTemplate = ({items}) => {
    return (
        '<h3 class="fw-green-title">Pubmed</h3><table class="fw-data-table fw-large dataTable-table">' +
        `<tr>
            <th></th>
            <th>${esc(gettext("Title"))}</th>
            <th>${esc(gettext("Author(s)"))}</th>
            <th>${esc(gettext("Published"))}</th>
            <th>${esc(gettext("Journal"))}</th>
            <th>${esc(gettext("PMID"))}</th>
        </tr>` +
        items
            .map(
                item =>
                    `<tr class="item">
                <td><button type="button" class="api-import fw-button fw-orange fw-small"
                        data-pmid="${esc(item.pmid)}">
                    ${esc(gettext("Import"))}
                </button></td>
                <td><h3>
                    ${esc(item.title)}
                </h3></td>
                <td>
                    <p>${esc(item.authors)}</p>
                </td>
                <td>
                    <p>${esc(item.published)}</p>
                </td>
                <td>
                    <p>${esc(item.journalTitle)}</p>
                </td>
                <td>
                    <p>${esc(item.pmid)}</p>
                </td>
            </tr>`
            )
            .join("") +
        "</table>"
    )
}

export const searchApiResultCrossrefTemplate = ({items}) => {
    return (
        '<h3 class="fw-green-title">Crossref</h3><table class="fw-data-table fw-large dataTable-table">' +
        `<tr>
            <th></th>
            <th>${esc(gettext("Title/Published"))}</th>
            <th>${esc(gettext("DOI"))}</th>
            <th>${esc(gettext("Abstract"))}</th>
        </tr>` +
        items
            .map(item => {
                const publishedDate =
                    item.published && item.published["date-parts"]
                        ? item.published["date-parts"]
                              .map(part => part.join("-"))
                              .join(", ")
                        : ""
                const abstractWithoutHTML = item.abstract
                    ? String(item.abstract).replace(/<[^>]*>?/gm, "")
                    : ""
                return `<tr class="item">
                <td><button type="button" class="api-import fw-button fw-orange fw-small"
                        data-doi="${esc(item.DOI)}">
                    ${esc(gettext("Import"))}
                </button></td>
                <td><h3>
                    ${esc(item.title)} ${esc(publishedDate)}
                </h3></td>
                <td>
                    ${item.DOI ? `<p>${esc(item.DOI)}</p>` : ""}
                </td>
                <td>
                    ${abstractWithoutHTML.length ? `<p>${truncate(abstractWithoutHTML, 200)}</p>` : ""}
                </td>
            </tr>`
            })
            .join("") +
        "</table>"
    )
}

export const searchApiResultZenonTemplate = ({items}) => {
    return (
        '<h3 class="fw-green-title">Zenon</h3><table class="fw-data-table fw-large dataTable-table">' +
        `<tr>
            <th></th>
            <th>${esc(gettext("Title"))}</th>
            <th>${esc(gettext("Author(s)"))}</th>
            <th>${esc(gettext("Published"))}</th>
        </tr>` +
        items
            .map(item => {
                const authors = Array.isArray(item.authors)
                    ? item.authors.join(", ")
                    : item.authors || ""
                return `<tr class="item">
                <td><button type="button"
                        class="api-import fw-button fw-orange fw-small"
                        data-id="${esc(item.id)}"
                >
                    ${esc(gettext("Import"))}
                </button></td>
                <td><h3>
                    ${esc(item.title)}
                </h3></td>
                <td>
                    ${authors ? `<p>${esc(authors)}</p>` : ""}
                </td>
                <td>
                    ${item.published ? `<p>${esc(item.published)}</p>` : ""}
                </td>
            </tr>`
            })
            .join("") +
        "</table>"
    )
}
