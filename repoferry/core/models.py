from dataclasses import dataclass
from enum import Enum


class Support(str, Enum):
    FULL = "full"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class ResourceInfo:
    key: str
    label: str
    support: Support
    note: str = ""


RESOURCES = [
    ResourceInfo("git_history", "Git history", Support.FULL, "Full commit history via bare clone + push."),
    ResourceInfo("branches", "Branches", Support.FULL),
    ResourceInfo("tags", "Tags", Support.FULL),
    ResourceInfo("labels", "Labels", Support.FULL),
    ResourceInfo("milestones", "Milestones", Support.FULL),
    ResourceInfo("issues", "Issues", Support.PARTIAL, "Authors/dates are recorded in the body; assignees are not migrated."),
    ResourceInfo("issue_comments", "Issue comments", Support.PARTIAL, "Posted by the migrating account with original author noted."),
    ResourceInfo("pulls", "Pull requests", Support.PARTIAL, "Recreated as issues (GitHub cannot import PRs via API)."),
    ResourceInfo("releases", "Releases", Support.PARTIAL, "Release notes and tags only; binary assets are not copied."),
    ResourceInfo("wiki", "Wiki", Support.PARTIAL, "Requires the destination wiki to be initialised."),
    ResourceInfo("reviews", "PR reviews", Support.UNSUPPORTED, "Not possible through the public API."),
    ResourceInfo("discussions", "Discussions", Support.UNSUPPORTED, "No public API to create discussions."),
    ResourceInfo("discussion_comments", "Discussion comments", Support.UNSUPPORTED, "No public API to create discussions."),
]
RESOURCE_BY_KEY = {r.key: r for r in RESOURCES}


def validate_options(options):
    """Return a list of human-readable problems (empty list = valid)."""
    opts = set(options)
    problems = []
    unknown = opts - set(RESOURCE_BY_KEY) - {"allow_existing"}
    if unknown:
        problems.append("Unknown resources: " + ", ".join(sorted(unknown)))
    if not opts - {"allow_existing"}:
        problems.append("Select at least one resource to migrate.")
    if ({"branches", "tags"} & opts) and "git_history" not in opts:
        problems.append("Branches/tags require Git history.")
    if "issue_comments" in opts and "issues" not in opts and "pulls" not in opts:
        problems.append("Issue comments require Issues or Pull requests.")
    return problems
