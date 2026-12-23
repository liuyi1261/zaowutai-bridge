# 造物台资产桥 · zaowutai-bridge

> **v1.1.0（2026-12-23）**：`GET /manju/bridge` 新增 `deps` 字段（只读探测）：torch/CUDA/GPU 架构 + SageAttention 版本/文件/archs/`qattn_sm89`/`sage_state`（`ok`/`mismatch`/`missing`/`warn`/`unknown`）。造物台页面里的「依赖体检」据此把资产桥与 SageAttention 一起列入；云端 4090 上旧 SageAttention 2.2.0（CUDA12 egg）会显示 `mismatch`（H3 视频 node154 会崩）。旧桥（v1.0.0）仍可用，只是不带 `deps`。`/manju/refmods*` 接口不变。

给 ComfyUI 补一个很小的 **HTTP 资产口**，让造物台能像上传参考图/下载成品一样，通过
`server_url + server_key (Bearer)` 读写 `ComfyUI/models/refmods/` 里的 RefMod（`.safetensors`），
不再需要 SSH / 云厂商 API。自用版、云端、分发版共用一套逻辑。

> 这是造物台的**公开小文件中转仓库**：只放小程序、小插件、安装辅助文件；
> 不放密钥、模型大文件、客户数据、项目/产物。

## 仓库内容

- `__init__.py`：ComfyUI custom node「造物台资产桥」，仓库根目录即可被 ComfyUI-Manager / `custom_nodes` 识别。
- `docs/CLOUD_INSTALL.md`：云端/本地安装说明。
- `examples/check_bridge.py`：不依赖第三方库的 HTTP 自检/上传/下载示例。
- 后续其它云端小工具、脚本、安装辅助文件也可以放在本仓库（按目录/Release 分开）。

## 安装

### 方式 A：ComfyUI-Manager（推荐给云端）

在 ComfyUI 的 Manager → **Install via Git URL** 填：

```
https://github.com/liuyi1261/zaowutai-bridge
```

装好后**重启 ComfyUI**（自定义节点的路由在启动时注册）。

### 方式 B：手动 git clone / 下载 zip（无需 SSH）

在云端 ComfyUI 所在机器的终端 / JupyterLab 里：

```bash
cd <ComfyUI目录>/custom_nodes
git clone https://github.com/liuyi1261/zaowutai-bridge.git zaowutai-bridge
# 或者下载 zip 解压到 custom_nodes/zaowutai-bridge
```

重启 ComfyUI。若用造物台本地 ComfyUI：把本仓库放到
`<ComfyUI>/custom_nodes/zaowutai-bridge/`（造物台安装/首次运行可自动放好），重启 ComfyUI。

## 验证

```bash
# 有认证的云端：带与 server_key 相同的 Bearer
curl -H "Authorization: Bearer <server_key>" http://<ip>:<port>/manju/refmods
# 本地无认证的 ComfyUI：
curl http://127.0.0.1:8188/manju/refmods
```

成功返回：

```json
{"ok": true, "bridge": "zaowutai-refmod-assets", "version": "1.0.0",
 "root": "models/refmods", "files": [{"name": "项目slug/人物_新郎.safetensors", "size": 1180240, "mtime": 1766...}]}
```

也可以看 `GET /manju/bridge`（只返回桥名称/版本/能力，不含文件列表）。

## HTTP 接口（v1）

所有 `/manju/refmods*` 读写接口都走现有认证；如果所在 ComfyUI 没有外层认证，
请设环境变量 `MANJU_BRIDGE_TOKEN=<token>`，客户端带 `Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/manju/bridge` | 桥信息/版本/能力（只读） |
| GET | `/manju/refmods` | 列出 `models/refmods/**/*.safetensors`（`?prefix=<相对目录>` 可过滤） |
| GET | `/manju/refmods/<相对名>` | 下载单个文件（`X-Manju-Sha256` 响应头带 sha256） |
| PUT | `/manju/refmods/<相对名>` | 上传/覆盖单个 `.safetensors`（body 原始字节；最大 256MB；原子替换） |

安全限制：

- 仅允许 `models/refmods/` 下、以 `.safetensors` 结尾的相对路径；拒绝绝对路径、`..`、`graph_presets`、符号链接逃逸。
- 不提供任意文件读/执行/命令接口；不返回服务器绝对路径。
- 上传大小默认上限 256MB（`MANJU_BRIDGE_MAX_UPLOAD` 可改）。
- **不要把没有认证的 ComfyUI/本桥直接暴露公网**；云端请保持 ComfyUI 网页认证开启（Bearer），或设置 `MANJU_BRIDGE_TOKEN`。
  造物台不会、也禁止为了连接而关闭 ComfyUI 认证。

## 造物台客户端用法（计划）

`refmod_sync.py` 改为纯 HTTP：

1. 程序启动/出片前探测 `GET /manju/refmods`；404 → 提示云端缺资产桥并给出本仓库安装链接；200 → 可同步。
2. 本机/项目里的 RefMod 上传：`PUT /manju/refmods/<项目slug>/<名字>.safetensors`。
3. 云端生成的 RefMod 下载：`GET /manju/refmods/<项目slug>/<名字>.safetensors` 回项目 `婚礼/10_RefMod/refmods/`。
4. 不再使用 SSH/SFTP，不再依赖 `paramiko` 或某个云厂商的登录方式。

## 版本 / 兼容

- 需要 ComfyUI 带 `PromptServer.instance.routes`（aiohttp 路由；近两年版本都有）。
- 仅要求 Python 标准库 + aiohttp（ComfyUI 自带）。
- 当前版本：`1.0.0`（仓库 tag `v1.0.0`）。

## 安全/隐私

本仓库是公开的：请勿放入任何密钥、授权文件、真实配置、用户照片、项目数据或大模型。
资产桥本身不含密钥；它沿用 ComfyUI 现有访问控制。

## License

MIT

## 版本

- **v1.1.0**（2026-12-23）：`GET /manju/bridge` 增加 `deps`（torch/CUDA/GPU 架构、SageAttention 版本/构建兼容状态）；`capabilities` 加 `deps.probe`；不改变 RefMod 存储接口/鉴权。
- **v1.0.0**（2026-12-23）：RefMod 项目化资产桥（list/get/put + Bearer + X-Manju-Sha256），替代 SSH/SFTP。
