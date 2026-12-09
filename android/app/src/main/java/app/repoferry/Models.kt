package app.repoferry

import org.json.JSONObject

enum class Support { FULL, PARTIAL, UNSUPPORTED }

data class Resource(val key: String, val label: String, val support: Support, val note: String = "")

val RESOURCES = listOf(
    Resource("git_history", "Git history", Support.FULL, "Full commit history via bare clone + push."),
    Resource("branches", "Branches", Support.FULL),
    Resource("tags", "Tags", Support.FULL),
    Resource("labels", "Labels", Support.FULL),
    Resource("milestones", "Milestones", Support.FULL),
    Resource("issues", "Issues", Support.PARTIAL, "Authors/dates are recorded in the body; assignees are not migrated."),
    Resource("issue_comments", "Issue comments", Support.PARTIAL, "Posted by the migrating account with original author noted."),
    Resource("pulls", "Pull requests", Support.PARTIAL, "Recreated as issues (GitHub cannot import PRs via API)."),
    Resource("releases", "Releases", Support.PARTIAL, "Release notes and tags only; binary assets are not copied."),
    Resource("wiki", "Wiki", Support.PARTIAL, "Requires the destination wiki to be initialised."),
    Resource("reviews", "PR reviews", Support.UNSUPPORTED, "Not possible through the public API."),
    Resource("discussions", "Discussions", Support.UNSUPPORTED, "No public API to create discussions."),
    Resource("discussion_comments", "Discussion comments", Support.UNSUPPORTED, "No public API to create discussions."),
)
val RESOURCE_BY_KEY = RESOURCES.associateBy { it.key }
val RECOMMENDED = setOf("git_history", "branches", "tags", "labels", "milestones", "issues", "issue_comments", "releases")

/** Returns human-readable problems; empty list means the selection is valid. */
fun validateOptions(options: Set<String>): List<String> {
    val problems = mutableListOf<String>()
    val unknown = options - RESOURCE_BY_KEY.keys - "allow_existing"
    if (unknown.isNotEmpty()) problems += "Unknown resources: " + unknown.sorted().joinToString(", ")
    if ((options - "allow_existing").isEmpty()) problems += "Select at least one resource to migrate."
    if (("branches" in options || "tags" in options) && "git_history" !in options) problems += "Branches/tags require Git history."
    if ("issue_comments" in options && "issues" !in options && "pulls" !in options) problems += "Issue comments require Issues or Pull requests."
    return problems
}

data class RepoRef(
    val owner: String, val name: String, val private: Boolean, val description: String,
    val defaultBranch: String, val hasWiki: Boolean,
) {
    val fullName get() = "$owner/$name"

    fun toJson(): JSONObject = JSONObject().put("owner", owner).put("name", name).put("private", private)
        .put("description", description).put("default_branch", defaultBranch).put("has_wiki", hasWiki)

    companion object {
        fun fromJson(o: JSONObject) = RepoRef(o.getString("owner"), o.getString("name"), o.optBoolean("private", true),
            o.str("description"), o.str("default_branch", "main"), o.optBoolean("has_wiki", true))

        fun fromApi(o: JSONObject) = RepoRef(o.getJSONObject("owner").getString("login"), o.getString("name"),
            o.optBoolean("private"), o.str("description"), o.str("default_branch", "main"), o.optBoolean("has_wiki", true))
    }
}

/** org.json returns the string "null" for JSON null; this treats null/missing as the default. */
fun JSONObject.str(key: String, def: String = ""): String = if (isNull(key)) def else optString(key, def)
