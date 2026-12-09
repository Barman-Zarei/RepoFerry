package app.repoferry

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class GitHubException(message: String, val status: Int = 0) : Exception(message)

/** Blocking GitHub REST client (call from Dispatchers.IO). Retries 5xx / network errors and waits out rate limits. */
class GitHubApi(val token: String, private val base: String = "https://api.github.com", private val retries: Int = 3) {
    private val http = OkHttpClient.Builder().connectTimeout(30, TimeUnit.SECONDS).readTimeout(60, TimeUnit.SECONDS).build()
    private val json = "application/json".toMediaType()

    private class Reply(val code: Int, val body: String, val next: String?)

    private fun call(method: String, url: String, body: JSONObject? = null): Reply {
        var last = GitHubException("Request failed")
        for (attempt in 0..retries) {
            val payload = if (method == "GET") null else (body?.toString() ?: "{}").toRequestBody(json)
            val req = Request.Builder().url(url).header("Authorization", "Bearer $token")
                .header("Accept", "application/vnd.github+json").header("X-GitHub-Api-Version", "2022-11-28")
                .method(method, payload).build()
            try {
                http.newCall(req).execute().use { r ->
                    val text = r.body?.string().orEmpty()
                    val limited = r.code == 429 || (r.code == 403 && r.header("X-RateLimit-Remaining") == "0")
                    when {
                        limited -> {
                            val reset = r.header("X-RateLimit-Reset")?.toLongOrNull() ?: 0L
                            val wait = if (reset > 0) (reset - System.currentTimeMillis() / 1000).coerceIn(1, 120) else 30
                            last = GitHubException("Rate limited", r.code)
                            Thread.sleep(wait * 1000)
                        }
                        r.code >= 500 -> { last = GitHubException("Server error ${r.code}", r.code); Thread.sleep(minOf(1L shl attempt, 10L) * 1000) }
                        r.code >= 400 -> {
                            val msg = try { JSONObject(text).optString("message", text) } catch (e: Exception) { text }
                            throw GitHubException("${r.code}: $msg", r.code)
                        }
                        else -> return Reply(r.code, text, nextLink(r.header("Link")))
                    }
                }
            } catch (e: java.io.IOException) {
                last = GitHubException("Network error: ${e.message}")
                Thread.sleep(minOf(1L shl attempt, 10L) * 1000)
            }
        }
        throw last
    }

    private fun nextLink(h: String?): String? =
        h?.split(",")?.firstOrNull { it.contains("rel=\"next\"") }?.substringAfter("<")?.substringBefore(">")

    fun getJson(path: String): JSONObject = JSONObject(call("GET", base + path).body)
    fun postJson(path: String, body: JSONObject): JSONObject = JSONObject(call("POST", base + path, body).body)
    fun patchJson(path: String, body: JSONObject): JSONObject = JSONObject(call("PATCH", base + path, body).body)

    fun paginate(path: String, query: String = ""): List<JSONObject> {
        val out = mutableListOf<JSONObject>()
        var url: String? = "$base$path?per_page=100" + if (query.isNotEmpty()) "&$query" else ""
        while (url != null) {
            val r = call("GET", url)
            val arr = JSONArray(r.body)
            for (i in 0 until arr.length()) out += arr.getJSONObject(i)
            url = r.next
        }
        return out
    }

    fun me(): JSONObject = getJson("/user")
    fun orgs(): List<JSONObject> = paginate("/user/orgs")
    fun listRepos(owner: String?, isOrg: Boolean): List<JSONObject> =
        if (owner != null && isOrg) paginate("/orgs/$owner/repos", "type=all") else paginate("/user/repos", "affiliation=owner")

    fun repoExists(owner: String, name: String): Boolean = try {
        getJson("/repos/$owner/$name"); true
    } catch (e: GitHubException) { if (e.status == 404) false else throw e }

    fun createRepo(owner: String, isOrg: Boolean, name: String, private: Boolean, description: String): JSONObject =
        postJson(if (isOrg) "/orgs/$owner/repos" else "/user/repos",
            JSONObject().put("name", name).put("private", private).put("description", description))
}
