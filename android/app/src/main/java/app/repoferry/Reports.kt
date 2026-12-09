package app.repoferry

import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object Reports {
    fun build(db: Db, jobId: Long): JSONObject {
        val job = db.getJob(jobId) ?: throw IllegalArgumentException("Unknown job")
        val items = db.items(jobId)
        fun group(status: String) = JSONArray().also { a ->
            items.filter { it.status == status }.forEach { i ->
                a.put(JSONObject().put("repo", i.repo).put("stage", i.stage).put("detail", i.detail)
                    .put("note", if (status == "unsupported") RESOURCE_BY_KEY[i.stage]?.note ?: "" else ""))
            }
        }
        val summary = JSONObject(); for (s in listOf("done", "failed", "skipped", "unsupported")) summary.put(s, items.count { it.status == s })
        val verification = JSONArray(); items.filter { it.stage == "repo" }.forEach { verification.put(JSONObject().put("repo", it.repo).put("verified", it.status == "done")) }
        return JSONObject().put("generated", SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date()))
            .put("job", JSONObject().put("id", job.id).put("source", job.source).put("dest", job.dest).put("status", job.status))
            .put("options", job.config.optJSONArray("options") ?: JSONArray()).put("summary", summary)
            .put("succeeded", group("done")).put("failed", group("failed")).put("skipped", group("skipped"))
            .put("unsupported", group("unsupported")).put("verification", verification)
    }

    private fun esc(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;")

    fun html(rep: JSONObject): String {
        val j = rep.getJSONObject("job"); val s = rep.getJSONObject("summary")
        fun table(title: String, key: String): String {
            val a = rep.getJSONArray(key)
            if (a.length() == 0) return "<h2>${esc(title)}</h2><p class='m'>None</p>"
            val rows = (0 until a.length()).joinToString("") {
                val o = a.getJSONObject(it)
                "<tr><td>${esc(o.getString("repo"))}</td><td>${esc(o.getString("stage"))}</td><td>${esc(o.str("detail").ifEmpty { o.str("note") })}</td></tr>"
            }
            return "<h2>${esc(title)} (${a.length()})</h2><table><tr><th>Repository</th><th>Resource</th><th>Details</th></tr>$rows</table>"
        }
        val cards = listOf("done", "failed", "skipped", "unsupported").joinToString("") { "<div class='c'><b>${s.getInt(it)}</b><br>$it</div>" }
        return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Migration report #${j.getLong("id")}</title><style>body{font-family:system-ui,sans-serif;background:#0f1115;color:#e6e8ee;margin:1rem}
table{width:100%;border-collapse:collapse}td,th{border-bottom:1px solid #2a2f3a;padding:.5rem;text-align:left}
.c{display:inline-block;background:#181b22;border-radius:12px;padding:1rem 1.4rem;margin:0 .5rem .5rem 0}.m{color:#8b93a7}</style></head><body>
<h1>Migration report #${j.getLong("id")}</h1><p class="m">${esc(j.getString("source"))} → ${esc(j.getString("dest"))} · ${esc(j.getString("status"))} · ${esc(rep.getString("generated"))}</p>
$cards${table("Succeeded", "succeeded")}${table("Failed", "failed")}${table("Skipped", "skipped")}${table("Unsupported", "unsupported")}</body></html>"""
    }
}
