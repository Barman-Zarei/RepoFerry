import html
import json
import time

from .models import RESOURCE_BY_KEY


def build_report(store, job_id):
    job = store.get_job(job_id)
    items = store.items(job_id)
    by = lambda s: [i for i in items if i["status"] == s]
    return {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "job": {k: job[k] for k in ("id", "source", "dest", "status", "created", "finished")},
        "options": sorted(job["config"].get("options", [])),
        "summary": {s: len(by(s)) for s in ("done", "failed", "skipped", "unsupported")},
        "succeeded": by("done"), "failed": by("failed"), "skipped": by("skipped"),
        "unsupported": [dict(i, note=RESOURCE_BY_KEY[i["stage"]].note if i["stage"] in RESOURCE_BY_KEY else "")
                        for i in by("unsupported")],
        "verification": [{"repo": i["repo"], "stage": i["stage"], "verified": i["status"] == "done"}
                         for i in items if i["stage"] == "repo"],
    }


def write_json(report, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


def render_html(report):
    e = html.escape
    def table(title, rows):
        if not rows:
            return f"<h2>{e(title)}</h2><p class='muted'>None</p>"
        body = "".join(f"<tr><td>{e(r['repo'])}</td><td>{e(r['stage'])}</td><td>{e(str(r.get('detail') or r.get('note') or ''))}</td></tr>" for r in rows)
        return f"<h2>{e(title)} ({len(rows)})</h2><table><tr><th>Repository</th><th>Resource</th><th>Details</th></tr>{body}</table>"
    j, s = report["job"], report["summary"]
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>Migration report #{j['id']}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f1115;color:#e6e8ee;max-width:960px;margin:2rem auto;padding:0 1rem}}
table{{width:100%;border-collapse:collapse;margin-bottom:1.5rem}}td,th{{border-bottom:1px solid #2a2f3a;padding:.5rem;text-align:left}}
.card{{display:inline-block;background:#181b22;border-radius:12px;padding:1rem 1.5rem;margin:0 .5rem .5rem 0}}.muted{{color:#8b93a7}}</style></head><body>
<h1>Migration report #{j['id']}</h1><p class="muted">{e(j['source'])} → {e(j['dest'])} · status: {e(j['status'])} · generated {e(report['generated'])}</p>
{''.join(f"<div class='card'><b>{v}</b><br>{k}</div>" for k, v in s.items())}
{table('Succeeded', report['succeeded'])}{table('Failed', report['failed'])}{table('Skipped', report['skipped'])}{table('Unsupported', report['unsupported'])}
</body></html>"""
    return doc


def write_html(report, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(render_html(report))
