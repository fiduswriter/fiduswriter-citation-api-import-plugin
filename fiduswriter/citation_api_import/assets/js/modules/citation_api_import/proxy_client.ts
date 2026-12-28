// Cookie-aware client for the citation API proxy.
//
// The proxy keeps no server-side cookie state (so any Aethonan worker can serve
// follow-up requests). Instead it returns the merged cookie jar of an external
// domain in X-Citation-Proxy-Jar (base64-encoded JSON) and accepts a jar from
// X-Citation-Proxy-Cookies (encodeURIComponent(JSON.stringify(jar))). We store
// one jar per external domain in sessionStorage so Anubis clearance cookies
// survive closing and reopening the import dialog within the same tab.

const PROXY_PATH = "/api/citation_api_import/proxy/"
const COOKIE_JAR_HEADER = "X-Citation-Proxy-Cookies"
const RESPONSE_JAR_HEADER = "X-Citation-Proxy-Jar"
const STORAGE_PREFIX = "fw-citation-proxy-jar:"

const memoryJars = new Map()

const readStorageJar = domain => {
    try {
        const raw = window.sessionStorage.getItem(STORAGE_PREFIX + domain)
        if (!raw) {
            return null
        }
        const parsed = JSON.parse(raw)
        return parsed && typeof parsed === "object" ? parsed : null
    } catch (_e) {
        return null
    }
}

const writeStorageJar = (domain, jar) => {
    try {
        window.sessionStorage.setItem(
            STORAGE_PREFIX + domain,
            JSON.stringify(jar)
        )
    } catch (_e) {
        // sessionStorage unavailable (e.g. restricted storage) -> memory only.
    }
}

export const getProxyJar = domain => {
    if (memoryJars.has(domain)) {
        return {...memoryJars.get(domain)}
    }
    const stored = typeof window !== "undefined" ? readStorageJar(domain) : null
    const jar = stored || {}
    memoryJars.set(domain, {...jar})
    return {...jar}
}

export const setProxyJar = (domain, jar) => {
    const clean =
        jar && typeof jar === "object" && !Array.isArray(jar) ? jar : {}
    memoryJars.set(domain, {...clean})
    if (typeof window !== "undefined") {
        writeStorageJar(domain, clean)
    }
}

const decodeJarHeader = value => {
    const bytes = Uint8Array.from(atob(value), ch => ch.charCodeAt(0))
    return JSON.parse(new TextDecoder().decode(bytes))
}

export const fetchViaProxy = async (
    baseUrl,
    {params, accept = "application/json", domain} = {}
) => {
    const qIndex = baseUrl.indexOf("?")
    const pathPart = qIndex >= 0 ? baseUrl.slice(0, qIndex) : baseUrl
    const rawQuery = qIndex >= 0 ? baseUrl.slice(qIndex + 1) : ""
    const domainKey = domain || new URL(pathPart).hostname
    const query = params
        ? Object.entries(params)
              .map(
                  ([key, value]) =>
                      `${encodeURIComponent(key)}=${encodeURIComponent(
                          String(value)
                      )}`
              )
              .join("&")
        : rawQuery

    const proxyUrl = `${PROXY_PATH}${pathPart}${query ? `?${query}` : ""}`
    const headers = {
        "X-Requested-With": "XMLHttpRequest",
        Accept: accept
    }
    const jar = getProxyJar(domainKey)
    if (Object.keys(jar).length) {
        headers[COOKIE_JAR_HEADER] = encodeURIComponent(JSON.stringify(jar))
    }

    const response = await fetch(proxyUrl, {
        method: "GET",
        headers,
        credentials: "include"
    })

    const jarHeader = response.headers.get(RESPONSE_JAR_HEADER)
    if (jarHeader) {
        try {
            setProxyJar(domainKey, decodeJarHeader(jarHeader))
        } catch (error) {
            console.error("Could not decode proxy cookie jar:", error)
        }
    }
    return response
}
