# -*- coding: utf-8 -*-
"""
在 github.com:443 不可达、但 api.github.com 正常时，用 Git Data API 完成一次推送。

做的事和 git push 等价：按本地工作区内容建 blob → 建 tree → 建 commit → 移动 ref。
用法：python tools/api_push.py <owner/repo> <branch> <base_sha> [message-file]
"""
import base64
import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"


def token():
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True,
                          check=True).stdout.strip()


def call(path, method="GET", payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token())
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        raise SystemExit(f"HTTP {e.code} {path}\n{body}")


def main():
    repo, branch, base_sha = sys.argv[1], sys.argv[2], sys.argv[3]
    msg = sys.argv[4] if len(sys.argv) > 4 else "sync"
    explicit = sys.argv[5:]

    # 默认以本地 git 的 base..HEAD 为变更清单；本地与远端分叉时显式传文件路径
    if explicit:
        changes = [["M", p] for p in explicit]
    else:
        out = subprocess.run(["git", "diff", "--name-status", base_sha, "HEAD"],
                             capture_output=True, text=True, check=True).stdout
        changes = [line.split("\t") for line in out.splitlines() if line.strip()]

    entries = []
    for status, path in changes:
        if status == "D":
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})
            print(f"  删除 {path}")
            continue
        raw = open(path, "rb").read()
        blob = call(f"/repos/{repo}/git/blobs", "POST", {
            "content": base64.b64encode(raw).decode("ascii"),
            "encoding": "base64",
        })
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        print(f"  写入 {path}  {len(raw):,} 字节")

    base = call(f"/repos/{repo}/git/commits/{base_sha}")
    tree = call(f"/repos/{repo}/git/trees", "POST",
                {"base_tree": base["tree"]["sha"], "tree": entries})
    commit = call(f"/repos/{repo}/git/commits", "POST",
                  {"message": msg, "tree": tree["sha"], "parents": [base_sha]})
    call(f"/repos/{repo}/git/refs/heads/{branch}", "PATCH",
         {"sha": commit["sha"], "force": False})
    print(f"\n已推送 {commit['sha'][:10]} -> {branch}，共 {len(entries)} 个变更")


if __name__ == "__main__":
    main()
