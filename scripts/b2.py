"""Copy original files to the Backblaze B2 bucket (second, independent copy). Standard library only.

Uses B2's native API with the key in the secrets B2_KEY_ID, B2_APP_KEY and B2_BUCKET. Files are stored
under <prefix>/<name>; an existing file with the same name is left as it is (nothing is overwritten).
Usage as a script: python3 b2.py backfill <repo>  - copies every release file of the repo not yet in B2.
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

_auth = None


def enabled():
    return all(os.environ.get(k) for k in ("B2_KEY_ID", "B2_APP_KEY", "B2_BUCKET"))


def _call(url, data=None, headers=None):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, headers=headers or {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def auth():
    global _auth
    if _auth:
        return _auth
    import base64
    tok = base64.b64encode(f"{os.environ['B2_KEY_ID']}:{os.environ['B2_APP_KEY']}".encode()).decode()
    a = _call("https://api.backblazeb2.com/b2api/v3/b2_authorize_account", headers={"Authorization": "Basic " + tok})
    api = a["apiInfo"]["storageApi"]
    bucket_id = api.get("bucketId")
    if not bucket_id:
        b = _call(api["apiUrl"] + "/b2api/v3/b2_list_buckets", {"accountId": a["accountId"], "bucketName": os.environ["B2_BUCKET"]},
                  {"Authorization": a["authorizationToken"]})
        bucket_id = b["buckets"][0]["bucketId"]
    _auth = {"api": api["apiUrl"], "token": a["authorizationToken"], "bucket": bucket_id}
    return _auth


def exists(name):
    a = auth()
    r = _call(a["api"] + "/b2api/v3/b2_list_file_names", {"bucketId": a["bucket"], "startFileName": name, "maxFileCount": 1}, {"Authorization": a["token"]})
    return bool(r.get("files")) and r["files"][0]["fileName"] == name


def upload(path, name):
    """Upload one file (up to 5 GB) unless a file of that name is already stored. Returns True when stored.
    B2 asks clients to fetch a fresh upload URL and back off when it answers 429/503, so up to 6 tries."""
    if not enabled():
        return False
    import time
    try:
        if exists(name):
            return True
    except Exception as e:
        print(f"B2 check failed for {name}: {str(e)[:200]}")
    sha1 = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            sha1.update(chunk)
    size = os.path.getsize(path)
    for i in range(6):
        try:
            a = auth()
            u = _call(a["api"] + "/b2api/v3/b2_get_upload_url", {"bucketId": a["bucket"]}, {"Authorization": a["token"]})
            with open(path, "rb") as fh:
                req = urllib.request.Request(u["uploadUrl"], data=fh, method="POST", headers={
                    "Authorization": u["authorizationToken"], "X-Bz-File-Name": urllib.parse.quote(name, safe="/"),
                    "Content-Type": "b2/x-auto", "Content-Length": str(size), "X-Bz-Content-Sha1": sha1.hexdigest()})
                with urllib.request.urlopen(req, timeout=3600) as r:
                    r.read()
            return True
        except Exception as e:
            msg = str(e)
            print(f"B2 upload try {i + 1} failed for {name}: {msg[:200]}")
            if "401" in msg:
                globals()["_auth"] = None
            time.sleep(min(300, 15 * 2 ** i))
    return False


def backfill(repo):
    r = subprocess.run(["gh", "release", "list", "--repo", repo, "--limit", "500", "--json", "tagName"], capture_output=True, text=True)
    tags = [t["tagName"] for t in json.loads(r.stdout or "[]") if t["tagName"] != "app-data"]
    done = 0
    for tag in tags:
        assets = json.loads(subprocess.run(["gh", "release", "view", tag, "--repo", repo, "--json", "assets"], capture_output=True, text=True).stdout or "{}").get("assets", [])
        for a in assets:
            name = f"{repo.split('/')[1]}/{tag}/{a['name']}"
            if exists(name):
                continue
            tmp = "/tmp/b2_backfill.bin"
            subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", tmp, a["url"]], check=True)
            if upload(tmp, name):
                done += 1
            os.remove(tmp)
    print(f"B2 backfill: {done} files copied this run")


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "backfill":
    if not enabled():
        sys.exit("B2 secrets are not set")
    backfill(sys.argv[2])
