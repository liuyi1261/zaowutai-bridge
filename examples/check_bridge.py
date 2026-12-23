# -*- coding: utf-8 -*-
"""造物台资产桥 HTTP 自检 / 上传 / 下载示例（只用标准库）。

用法：
  python check_bridge.py --url http://127.0.0.1:8188 --token <server_key> --list
  python check_bridge.py --url http://IP:8188 --token <key> --put D:\\x\\人物_新郎.safetensors slug/人物_新郎.safetensors
  python check_bridge.py --url http://IP:8188 --token <key> --get slug/人物_新郎.safetensors D:\\out\\人物_新郎.safetensors
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def _headers(token):
    h = {"Accept": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    return h


def req(url, token, method="GET", data=None, timeout=120):
    r = urllib.request.Request(url, data=data, method=method, headers=_headers(token))
    if data is not None:
        r.add_header("Content-Type", "application/octet-stream")
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except Exception as e:  # noqa: BLE001
        return 0, {}, str(e).encode("utf-8", "replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="ComfyUI base URL, e.g. http://127.0.0.1:8188")
    ap.add_argument("--token", default="", help="server_key / MANJU_BRIDGE_TOKEN (Bearer)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--put", nargs=2, metavar=("LOCAL", "REMOTE_REL"))
    ap.add_argument("--get", nargs=2, metavar=("REMOTE_REL", "LOCAL"))
    a = ap.parse_args()
    base = a.url.rstrip("/")
    if a.info:
        st, _h, b = req(base + "/manju/bridge", a.token)
        print(st, b.decode("utf-8", "replace")[:1000])
        return 0 if st == 200 else 1
    if a.list:
        st, _h, b = req(base + "/manju/refmods", a.token)
        if st != 200:
            print("HTTP", st, b.decode("utf-8", "replace")[:500])
            return 1
        d = json.loads(b.decode("utf-8"))
        print("bridge", d.get("bridge"), d.get("version"), "files", len(d.get("files") or []))
        for x in d.get("files") or []:
            print(" ", x.get("name"), x.get("size"))
        return 0
    if a.put:
        local, remote = a.put
        data = open(local, "rb").read()
        url = base + "/manju/refmods/" + urllib.parse.quote(remote.replace("\\", "/"), safe="/")
        st, _h, b = req(url, a.token, method="PUT", data=data)
        print("PUT", remote, "HTTP", st, b.decode("utf-8", "replace")[:400])
        return 0 if st == 200 else 1
    if a.get:
        remote, local = a.get
        url = base + "/manju/refmods/" + urllib.parse.quote(remote.replace("\\", "/"), safe="/")
        st, h, b = req(url, a.token)
        if st != 200:
            print("GET", remote, "HTTP", st, b.decode("utf-8", "replace")[:400])
            return 1
        os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
        with open(local + ".part", "wb") as f:
            f.write(b)
        os.replace(local + ".part", local)
        print("GET", remote, "->", local, len(b), "sha256", hashlib.sha256(b).hexdigest()[:16],
              "header", str(h.get("X-Manju-Sha256") or h.get("X-Manju-Sha256".lower()) or "")[:16])
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
