"""Optional command-line interface (the desktop GUI is the primary interface)."""
import argparse
import os
import sys

from repoferry.core.engine import MigrationEngine
from repoferry.core.github_api import GitHubClient
from repoferry.core.models import validate_options
from repoferry.core.report import build_report, write_html, write_json
from repoferry.core.storage import Store


def _norm(r):
    return {"owner": r["owner"]["login"], "name": r["name"], "private": r["private"],
            "description": r.get("description"), "default_branch": r.get("default_branch", "main"),
            "has_wiki": r.get("has_wiki", True)}


def main(argv=None):
    p = argparse.ArgumentParser(prog="repoferry-cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="list repositories")
    ls.add_argument("--owner"); ls.add_argument("--org", action="store_true")
    mg = sub.add_parser("migrate", help="migrate repositories")
    mg.add_argument("--src-owner", required=True); mg.add_argument("--src-org", action="store_true")
    mg.add_argument("--dest-owner", required=True); mg.add_argument("--dest-org", action="store_true")
    mg.add_argument("--repos", required=True, help="comma-separated repository names")
    mg.add_argument("--resources", default="git_history,branches,tags,labels,milestones,issues,releases")
    mg.add_argument("--report-dir", default=".")
    a = p.parse_args(argv)
    src_tok, dst_tok = os.environ.get("REPOFERRY_SRC_TOKEN"), os.environ.get("REPOFERRY_DEST_TOKEN")
    if not src_tok:
        sys.exit("Set REPOFERRY_SRC_TOKEN (and REPOFERRY_DEST_TOKEN for migrate).")
    src = GitHubClient(src_tok)
    if a.cmd == "list":
        for r in src.list_repos(a.owner, a.org):
            print(f'{r["full_name"]}\t{"private" if r["private"] else "public"}')
        return 0
    dst = GitHubClient(dst_tok or src_tok)
    opts = set(filter(None, a.resources.split(",")))
    problems = validate_options(opts)
    if problems:
        sys.exit("; ".join(problems))
    wanted = set(a.repos.split(","))
    repos = [_norm(r) for r in src.list_repos(a.src_owner, a.src_org) if r["name"] in wanted]
    store = Store(os.path.join(a.report_dir, "repoferry-cli.db"))
    job = store.create_job(a.src_owner, a.dest_owner, {"options": sorted(opts), "repos": repos})
    eng = MigrationEngine(src, dst, store, emit=lambda e: print(f'[{e["level"]}] {e["message"]}') if e["type"] == "log" else None)
    eng.start(job, repos, a.dest_owner, a.dest_org, opts)
    eng.join()
    rep = build_report(store, job)
    write_json(rep, os.path.join(a.report_dir, f"report-{job}.json")); write_html(rep, os.path.join(a.report_dir, f"report-{job}.html"))
    print(rep["summary"])
    return 1 if rep["summary"]["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
