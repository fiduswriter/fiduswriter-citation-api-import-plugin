// Minimal client-side solver for Anubis proof-of-work challenges (SHA-256).
//
// Anubis gives browsers a calculation task ("instead of having to do work
// yourself") with rules {algorithm, difficulty} and challenge {id, randomData}.
// The expected hash is hex(SHA-256(randomData + nonce)) starting with
// `difficulty` zero nibbles, submitted to
// /.within.website/x/cmd/anubis/api/pass-challenge with the verification
// cookie issued alongside the challenge page.

const textEncoder = new TextEncoder()

const sha256Hex = async text => {
    const buffer = await crypto.subtle.digest(
        "SHA-256",
        textEncoder.encode(text)
    )
    return Array.from(new Uint8Array(buffer))
        .map(byte => byte.toString(16).padStart(2, "0"))
        .join("")
}

export const isAnubisChallengeData = data =>
    Boolean(
        data &&
            typeof data === "object" &&
            data.challenge &&
            typeof data.challenge.id === "string" &&
            typeof data.challenge.randomData === "string" &&
            data.rules &&
            typeof data.rules.difficulty === "number"
    )

export const extractAnubisChallengeFromHtml = html => {
    if (!html || !html.includes("anubis_challenge")) {
        return null
    }
    const doc = new DOMParser().parseFromString(html, "text/html")
    return extractAnubisChallengeFromDoc(doc)
}

export const extractAnubisChallengeFromDoc = doc => {
    if (!doc || !doc.getElementById) {
        return null
    }
    const el = doc.getElementById("anubis_challenge")
    if (!el) {
        return null
    }
    try {
        const data = JSON.parse(el.textContent)
        return isAnubisChallengeData(data) ? data : null
    } catch (_e) {
        return null
    }
}

export const buildAnubisPassChallengeUrl = ({
    origin,
    challengeId,
    hash,
    nonce,
    redir,
    elapsedTime
}) => {
    const params = new URLSearchParams()
    params.set("id", challengeId)
    params.set("response", hash)
    params.set("nonce", String(nonce))
    params.set("redir", redir)
    params.set("elapsedTime", String(elapsedTime))
    return `${origin}/.within.website/x/cmd/anubis/api/pass-challenge?${params.toString()}`
}

export const solveAnubisPow = async (
    randomData,
    difficulty,
    {onProgress, batchSize = 16} = {}
) => {
    const safeDifficulty = Math.max(1, Math.min(Number(difficulty) || 1, 12))
    const targetPrefix = "0".repeat(safeDifficulty)
    const start = Date.now()
    let nextNonce = 0
    let attempts = 0
    let lastYield = Date.now()

    while (true) {
        const batch = []
        for (let i = 0; i < batchSize; i++) {
            batch.push(sha256Hex(randomData + String(nextNonce + i)))
        }
        const hashes = await Promise.all(batch)
        for (let i = 0; i < hashes.length; i++) {
            attempts += 1
            if (hashes[i].startsWith(targetPrefix)) {
                const nonce = nextNonce + i
                return {
                    hash: hashes[i],
                    nonce,
                    elapsedTime: Math.max(1, Date.now() - start),
                    attempts
                }
            }
        }
        nextNonce += batchSize

        const now = Date.now()
        if (now - lastYield >= 25) {
            if (onProgress) {
                onProgress({attempts, elapsedMs: now - start})
            }
            // Let the browser repaint and keep buttons responsive.
            await new Promise(resolve => setTimeout(resolve, 0))
            lastYield = Date.now()
        }
    }
}
