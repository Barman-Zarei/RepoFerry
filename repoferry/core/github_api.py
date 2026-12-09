import time
import requests


class GitHubError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class GitHubClient:
    def __init__(self, token, base="https://api.github.com", retries=3, session=None, sleep=time.sleep):
        self.token = token
        self.base = base.rstrip("/")
        self.retries = retries
        self.sleep = sleep
        self.session = session or requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    def request(self, method, path, **kw):
        url = path if path.startswith("http") else self.base + path
        last = None
        for attempt in range(self.retries + 1):
            try:
                r = self.session.request(method, url, timeout=30, **kw)
            except requests.RequestException as e:
                last = GitHubError(f"Network error: {e}")
                self.sleep(min(2 ** attempt, 10))
                continue
            limited = r.status_code == 429 or (r.status_code == 403 and r.headers.get("X-RateLimit-Remaining") == "0")
            if limited:
                reset = int(r.headers.get("X-RateLimit-Reset", "0"))
                wait = max(1, min(reset - int(time.time()), 120)) if reset else 30
                self.sleep(wait)
                last = GitHubError("Rate limited", r.status_code)
                continue
            if r.status_code >= 500:
                last = GitHubError(f"Server error {r.status_code}", r.status_code)
                self.sleep(min(2 ** attempt, 10))
                continue
            if r.status_code >= 400:
                try:
                    msg = r.json().get("message", r.text)
                except ValueError:
                    msg = r.text
                raise GitHubError(f"{r.status_code}: {msg}", r.status_code)
            return r
        raise last or GitHubError("Request failed")

    def get(self, path, **kw):
        return self.request("GET", path, **kw).json()

    def post(self, path, **kw):
        return self.request("POST", path, **kw).json()

    def patch(self, path, **kw):
        return self.request("PATCH", path, **kw).json()

    def paginate(self, path, params=None):
        params = dict(params or {})
        params.setdefault("per_page", 100)
        url = path
        while url:
            r = self.request("GET", url, params=params)
            yield from r.json()
            url = r.links.get("next", {}).get("url")
            params = None

    # --- convenience -------------------------------------------------
    def me(self):
        return self.get("/user")

    def orgs(self):
        return list(self.paginate("/user/orgs"))

    def list_repos(self, owner=None, is_org=False):
        if owner and is_org:
            return self.paginate(f"/orgs/{owner}/repos", {"type": "all"})
        return self.paginate("/user/repos", {"affiliation": "owner"})

    def repo_exists(self, owner, name):
        try:
            self.get(f"/repos/{owner}/{name}")
            return True
        except GitHubError as e:
            if e.status == 404:
                return False
            raise

    def create_repo(self, owner, is_org, name, private, description):
        body = {"name": name, "private": private, "description": description or ""}
        path = f"/orgs/{owner}/repos" if is_org else "/user/repos"
        return self.post(path, json=body)
