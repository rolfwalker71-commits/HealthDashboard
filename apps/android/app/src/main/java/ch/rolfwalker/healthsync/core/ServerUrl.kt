package ch.rolfwalker.healthsync.core

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** Adresse des eigenen Servers. Ohne Schema gilt https; unverschlüsselt nur im lokalen Netz (wie auf iOS). */
object ServerUrl {
    private val PRIVATE = Regex("""^(localhost|127\..*|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|.*\.local)$""")

    fun parse(input: String): HttpUrl? {
        val text = input.trim().trimEnd('/')
        if (text.isEmpty()) return null
        val url = (if ("://" in text) text else "https://$text").toHttpUrlOrNull() ?: return null
        return url.takeIf { it.isHttps || PRIVATE.matches(it.host) }
    }
}
