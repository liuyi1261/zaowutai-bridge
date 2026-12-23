# -*- coding: utf-8 -*-
"""造物台资产桥 · Zaowutai Asset Bridge (for ComfyUI)

给 ComfyUI 补一个小小的、受现有认证保护的 HTTP 口，用来读写
`ComfyUI/models/refmods/` 下的 `.safetensors`（RefMod 资产）。

为什么需要它：ComfyUI 自带的 HTTP 只有 input 上传 / output 下载；RefMod
（以及未来其他模型类小资产）在 models/ 里，没有原生 HTTP 接口。装了本桥后，
造物台客户端只需要 `server_url + server_key (Bearer)` 就能：
  - 列云端/本地 RefMod
  - 下载 RefMod 回本机项目（归档）
  - 上传本机项目 RefMod 到 ComfyUI models/refmods/<项目slug>/
不需要 SSH / 云厂商 API；自用、云上、分发同一套逻辑。

安全：
  - 路由挂载在 ComfyUI 的 PromptServer 上，沿用 ComfyUI 自身/云端网关的认证；
  - 如部署环境本身无认证，请设环境变量 MANJU_BRIDGE_TOKEN 并让客户端带同一个 Bearer；
  - 只允许 models/refmods 下、以 .safetensors 结尾的相对路径；拒绝绝对路径/../符号链接逃逸；
  - 上传走临时文件 + 原子替换，大小上限默认 256MB（MANJU_BRIDGE_MAX_UPLOAD 可调）；
  - 不执行外部命令、不访问任意目录、不打印密钥。

仓库：https://github.com/liuyi1261/zaowutai-bridge
"""
import hashlib
import os
import time
import uuid
from urllib.parse import unquote

try:
    from aiohttp import web
except Exception:  # pragma: no cover - only needed inside ComfyUI
    web = None

VERSION = "1.1.0"
BRIDGE_NAME = "zaowutai-refmod-assets"

try:
    import folder_paths
    _MODELS_DIR = str(folder_paths.models_dir)
except Exception:  # pragma: no cover
    _MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")

REFMODS_DIR = os.environ.get("MANJU_REFMODS_DIR") or os.path.join(_MODELS_DIR, "refmods")
MAX_UPLOAD = int(os.environ.get("MANJU_BRIDGE_MAX_UPLOAD") or (256 * 1024 * 1024))
_SKIP_DIRS = {"graph_presets", ".git", "__pycache__"}
_ROUTES_REGISTERED = False


def bridge_token():
    """可选的桥自身 token（环境变量）。空 = 完全依赖 ComfyUI/网关认证。"""
    return str(os.environ.get("MANJU_BRIDGE_TOKEN") or "").strip()


def _authorized(request):
    tok = bridge_token()
    if not tok:
        return True  # 由 ComfyUI/云端网关的认证层负责
    got = str(request.headers.get("Authorization") or "")
    return got == "Bearer " + tok


def _norm_rel(raw):
    """用户给的相对名 → 安全的 models/refmods 相对路径（posix 形式）。"""
    s = unquote(str(raw or "")).strip().replace("\\", "/")
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or len(parts) > 12:
        raise ValueError("empty or too deep name")
    for p in parts:
        if any(ord(ch) < 32 for ch in p) or "\x00" in p:
            raise ValueError("control character in name")
        if p == ".." or p in _SKIP_DIRS:
            raise ValueError("reserved or traversal path")
    if not parts[-1].lower().endswith(".safetensors"):
        raise ValueError("only .safetensors is allowed")
    return "/".join(parts)


def _path_for(rel):
    rel = _norm_rel(rel)
    root = os.path.realpath(REFMODS_DIR)
    os.makedirs(root, exist_ok=True)
    dst = os.path.realpath(os.path.join(root, *rel.split("/")))
    try:
        inside = os.path.commonpath([root, dst]) == root
    except ValueError:
        inside = False
    if not inside or dst == root:
        raise ValueError("path escapes models/refmods")
    return rel, dst


def list_refmods(prefix=""):
    root = os.path.realpath(REFMODS_DIR)
    out = []
    if not os.path.isdir(root):
        return out
    pre = str(prefix or "").replace("\\", "/").strip("/")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in sorted(dirnames) if d not in _SKIP_DIRS]
        for fn in sorted(filenames):
            if not fn.lower().endswith(".safetensors"):
                continue
            p = os.path.join(dirpath, fn)
            rel = os.path.relpath(p, root).replace("\\", "/")
            if pre and not (rel == pre or rel.startswith(pre.rstrip("/") + "/")):
                continue
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append({"name": rel, "size": int(st.st_size), "mtime": int(st.st_mtime)})
    return out


def save_refmod_bytes(rel, data):
    rel, dst = _path_for(rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".uploading-" + uuid.uuid4().hex[:10]
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, dst)
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
    return {"ok": True, "name": rel, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def _json_error(status, msg):
    return web.json_response({"ok": False, "error": str(msg), "bridge": BRIDGE_NAME,
                              "version": VERSION}, status=status)


def register_routes(routes):
    """挂到 PromptServer.instance.routes；也可在测试里挂到独立 aiohttp app。"""
    @routes.get("/manju/refmods")
    async def manju_refmods_list(request):
        if not _authorized(request):
            return _json_error(401, "unauthorized")
        return web.json_response({"ok": True, "bridge": BRIDGE_NAME, "version": VERSION,
                                  "root": "models/refmods",
                                  "files": list_refmods(request.query.get("prefix") or "")})

    @routes.get("/manju/refmods/{name:.+}")
    async def manju_refmods_get(request):
        if not _authorized(request):
            return _json_error(401, "unauthorized")
        try:
            rel, dst = _path_for(request.match_info.get("name", ""))
        except ValueError as e:
            return _json_error(400, e)
        if not os.path.isfile(dst):
            return _json_error(404, "not found: " + rel)
        try:
            with open(dst, "rb") as f:
                raw = f.read()
        except OSError as e:
            return _json_error(500, "read failed: %s" % e)
        return web.Response(body=raw, content_type="application/octet-stream",
                            headers={"X-Manju-Bridge": VERSION,
                                     "X-Manju-Sha256": hashlib.sha256(raw).hexdigest(),
                                     "X-Manju-Size": str(len(raw))})

    @routes.put("/manju/refmods/{name:.+}")
    async def manju_refmods_put(request):
        if not _authorized(request):
            return _json_error(401, "unauthorized")
        try:
            rel, _dst = _path_for(request.match_info.get("name", ""))
        except ValueError as e:
            return _json_error(400, e)
        cl = request.content_length
        if cl is not None and int(cl) > MAX_UPLOAD:
            return _json_error(413, "too large (max %d bytes)" % MAX_UPLOAD)
        try:
            data = await request.read()
        except Exception as e:  # noqa: BLE001
            return _json_error(400, "read body failed: %s" % e)
        if not data:
            return _json_error(400, "empty body")
        if len(data) > MAX_UPLOAD:
            return _json_error(413, "too large (max %d bytes)" % MAX_UPLOAD)
        try:
            res = save_refmod_bytes(rel, data)
            print("[manju-asset-bridge] PUT %s (%d bytes)" % (rel, len(data)), flush=True)
            return web.json_response(res)
        except Exception as e:  # noqa: BLE001
            return _json_error(500, "save failed: %s" % e)

    @routes.get("/manju/bridge")
    async def manju_bridge_info(request):
        # 公开的只读版本信息（不含文件/路径/密钥），给客户端/体检做探测。
        # v1.1.0：附带 deps（torch/CUDA/GPU 架构 + SageAttention 版本/构建是否匹配），
        # 让 ComfyUI 页面里的「依赖体检」也能发现旧 SageAttention 2.2.0（CUDA12）会崩的问题。
        return web.json_response({"ok": True, "bridge": BRIDGE_NAME, "version": VERSION,
                                  "capabilities": ["refmods.list", "refmods.get", "refmods.put", "deps.probe"],
                                  "max_upload": MAX_UPLOAD,
                                  "own_token": bool(bridge_token()),
                                  "deps": _deps_info()})


def _deps_info():
    """只读探测当前 ComfyUI 进程的依赖状态（给页面体检/排障用；不装包、不改环境、不返回路径以外敏感信息）。
    重点：云端 4090（torch 2.10.x + CUDA 13.x + sm89）若 SageAttention 仍是旧 2.2.0 CUDA12 egg，
    则 sage_state=mismatch → H3 视频 node154 会崩。其它环境只要求可 import 且架构包含当前 GPU。"""
    info = {"probe": "zaowutai-bridge.deps.v1", "torch": "", "cuda": "", "gpu_arch": "",
            "sage_version": "", "sage_file": "", "sage_archs": [], "qattn_sm89": False,
            "sage_state": "unknown", "reason": ""}
    try:
        import torch
        info["torch"] = str(getattr(torch, "__version__", "") or "")
        info["cuda"] = str(getattr(getattr(torch, "version", None), "cuda", "") or "")
        try:
            if torch.cuda.is_available():
                cap = torch.cuda.get_device_capability(0)
                info["gpu_arch"] = "sm%d%d" % (int(cap[0]), int(cap[1]))
        except Exception as e:  # noqa: BLE001
            info["reason"] = "cuda_probe: %s" % str(e)[:120]
    except Exception as e:  # noqa: BLE001
        info["reason"] = "torch: %s" % str(e)[:120]
    try:
        import importlib.metadata as md
        info["sage_version"] = str(md.version("sageattention") or "")
    except Exception as e:  # noqa: BLE001
        if not info["reason"]:
            info["reason"] = "sage_dist: %s" % str(e)[:100]
    try:
        import sageattention as sa
        info["sage_file"] = str(getattr(sa, "__file__", "") or "")
        import sageattention.core as core
        try:
            info["sage_archs"] = [str(x) for x in core.get_cuda_arch_versions()]
        except Exception as e:  # noqa: BLE001
            info["reason"] = (info["reason"] + "；" if info["reason"] else "") + "sage_archs: %s" % str(e)[:100]
        info["qattn_sm89"] = bool(getattr(core, "_qattn_sm89", None) is not None)
    except Exception as e:  # noqa: BLE001
        info["sage_file"] = ""
        info["reason"] = (info["reason"] + "；" if info["reason"] else "") + "sage_import: %s: %s" % (type(e).__name__, str(e)[:180])
    tv, cv, arch, sv = info["torch"], info["cuda"], info["gpu_arch"], info["sage_version"]
    archs = info["sage_archs"]
    if not info["sage_file"]:
        info["sage_state"] = "missing"
    elif not tv:
        info["sage_state"] = "unknown"
    elif tv.startswith("2.10.") and cv.startswith("13.") and arch == "sm89":
        good = ("cu130" in sv and "abi3stable" in sv and "sm89" in archs and info["qattn_sm89"])
        info["sage_state"] = "ok" if good else "mismatch"
        if not good:
            info["reason"] = "torch 2.10+cu130/sm89 需要 cu130+abi3stable 的 sm89 匹配构建（当前 %s）" % (sv or "?")
    else:
        ok = (not arch) or (not archs) or (arch in archs) or any("sm" in str(x) for x in archs)
        info["sage_state"] = "ok" if ok else "warn"
    return info


def _setup_routes():
    global _ROUTES_REGISTERED
    if _ROUTES_REGISTERED or web is None:
        return False
    try:
        from server import PromptServer
        ps = getattr(PromptServer, "instance", None)
        if ps is None:
            return False
        routes = ps.routes
        register_routes(routes)
        _ROUTES_REGISTERED = True
        print("[manju-asset-bridge] routes ready: /manju/refmods (v%s)" % VERSION, flush=True)
        return True
    except Exception as e:  # noqa: BLE001
        print("[manju-asset-bridge] route setup skipped: %s" % e, flush=True)
        return False


# 让 ComfyUI / Manager 认识这是一个合法 custom node（同时提供一个只读状态节点）。
class ManjuAssetBridgeStatus:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"note": ("STRING", {"default": "zaowutai asset bridge", "multiline": False})}}

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("status",)
    FUNCTION = "run"
    CATEGORY = "Manju/Cloud"

    def run(self, note=""):
        files = list_refmods()
        return ("%s v%s · models/refmods · %d file(s) · root=%s"
                % (BRIDGE_NAME, VERSION, len(files), REFMODS_DIR),)


NODE_CLASS_MAPPINGS = {"ManjuAssetBridgeStatus": ManjuAssetBridgeStatus}
NODE_DISPLAY_NAME_MAPPINGS = {"ManjuAssetBridgeStatus": "造物台资产桥状态 (Manju Asset Bridge)"}

_setup_routes()
