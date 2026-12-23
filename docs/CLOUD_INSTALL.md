# 云端 / 本地安装说明（无需 SSH 的资产同步）

## 云端（ComfyUI）

目标：让云端 ComfyUI 多一个 `custom_nodes/zaowutai-bridge`，提供
`/manju/refmods` 的 HTTP 读写（带 ComfyUI 现有 Bearer 认证）。**装一次即可**；
之后上传/下载 RefMod 不用 SSH，也不用云厂商 API。

### 方式 1：ComfyUI-Manager（推荐）

1. 打开云端 ComfyUI 页面 → Manager → **Install via Git URL**。
2. 填：`https://github.com/liuyi1261/zaowutai-bridge`
3. 安装完成后**重启 ComfyUI**（不是刷新页面，要重启进程/重开实例里的 ComfyUI）。
4. 验证（把 `<ip>:<port>`、`<server_key>` 换成你的）：
   ```
   curl -H "Authorization: Bearer <server_key>" http://<ip>:<port>/manju/refmods
   ```
   返回 `{"ok":true,"bridge":"zaowutai-refmod-assets",...}` 即成功；返回 404 说明还没装上/没重启。

### 方式 2：云端终端 / JupyterLab（无需 SSH）

优云等控制台有 **JupyterLab** 或 Web 终端入口，登录后在终端里：

```bash
cd <你的ComfyUI目录>/custom_nodes
git clone https://github.com/liuyi1261/zaowutai-bridge.git zaowutai-bridge
# 没有 git 或 GitHub 慢时：下载 zip 解压到 custom_nodes/zaowutai-bridge
```

然后重启 ComfyUI 进程（或重开轻量实例；注意别把正在跑的其它任务弄丢）。

> 如果是 **优云智算**：实例自带 SSH（如 23 端口 root），也可以由维护者首次装桥；但这不是用户日常步骤。
> 如果能**保存自定义镜像**：把装好节点/模型/本桥的实例保存为镜像，以后从该镜像开机即自带，连安装都省。

### 方式 3：离线 zip / 私网

仓库的 `Code → Download ZIP` 或 Release 里的 zip，上传到云端的 JupyterLab 文件区，解压到
`custom_nodes/zaowutai-bridge`，重启 ComfyUI。仍不需要 SSH。

## 本地 ComfyUI

造物台可把仓库自带的一份 `zaowutai-bridge/` 复制到
`<ComfyUI>/custom_nodes/zaowutai-bridge/`；重启 ComfyUI 后本地也有同样接口：
`http://127.0.0.1:8188/manju/refmods`（本地无认证时无需 Bearer）。

## 常见问题

- **404**：检查目录名、`__init__.py` 是否存在、ComfyUI 是否**重启**（热刷新不够）。
- **401/403**：保持 ComfyUI 的 Bearer 认证开启；请求头 `Authorization: Bearer <server_key>`。
  若 ComfyUI 无外层认证、又要放在公网，请设 `MANJU_BRIDGE_TOKEN`（重启生效）并让客户端带同一 token。
- **安装节点包/模型/本桥需要 SSH 吗？** 不需要。它们都是云端从 GitHub / 模型链接下载自己的文件；
  本桥也是从 GitHub 公开仓库下载。SSH 只是维护者可选排障通道，不是用户流程。
- **会不会像上次挖矿那样？** 上次是**临时关闭 ComfyUI 认证**导致公网无认证 `/prompt` 被 RCE；
  本桥自始至终要求现有认证/Bearer，且只读写 `models/refmods` 的 `.safetensors`，不接受表达式/命令/任意路径。

## 更新

`git pull`（或 Manager 更新）→ 重启 ComfyUI；程序侧用 `GET /manju/bridge` 读版本做兼容检查。
