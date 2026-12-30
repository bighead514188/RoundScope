# RoundScope 私有部署

## Windows 和 macOS 图形启动器

从 [GitHub Releases](https://github.com/bighead514188/RoundScope/releases) 选择设备对应的安装包，完整解压到可写的本地文件夹。发行包内置 Python，不包含比赛数据。

- **Windows x64** 下载 `RoundScope-2.0-Windows.zip` 对应版本的压缩包，双击 `RoundScope.exe`。程序未进行代码签名。可用 `Get-FileHash` 和对应的 `SHA256SUMS.txt` 核对。
- **macOS** 在「苹果菜单 → 关于本机」查看芯片。Apple 芯片选择 `-macOS-arm64.zip`，Intel 选择 `-macOS-x86_64.zip`。用访达把解压后的程序移到可写目录，双击 `RoundScope.app`。程序使用临时签名，未经 Apple 公证。可运行 `shasum -a 256 文件名.zip` 并与 `SHA256SUMS-macOS.txt` 核对。若系统拦截，确认来源可信后可在「系统设置 → 隐私与安全性」选择「仍要打开」。

**首次使用**。已有兼容的 `arena.duckdb` 时，将其放在启动程序旁，Mac 上要放在 `.app` 外面。没有快照时，仅限获授权的团队和评审阅读 [GRID 数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md) 后，勾选授权并点击「下载并准备数据」。窗口会显示下载进度、建库和载入状态。可设置 `STL_DATA_DIR` 指向已有的授权数据缓存。默认缓存位于 Windows 的 `%LOCALAPPDATA%\RoundScope` 或 Mac 的 `~/Library/Application Support/RoundScope` 下的 `stl-hackathon-2026-grid-starter` 文件夹。

**使用和退出**。工作台在本机浏览器中打开，也可点击「打开工作台」。使用时保持启动窗口打开，点击「退出」停止本地服务。再次打开时会复用已有快照。需要自定义端口时仍可用 `--no-browser --port 8766` 启动后台服务。

**更新程序**。每次启动会查询 GitHub 最新正式版。发现新版时，可继续打开当前工作台，或点击「更新到最新版」。程序按平台下载独立 EXE 或 Mac 压缩包，校验 GitHub 提供的 SHA-256 并试启动新版，成功后停止本地服务、替换程序并重启。更新保留同目录的数据库和本地缓存。请先保存工作，退出其他实例，并确保安装目录可写。网络异常时仍可使用本地数据，稍后点击「重新检查」。源码运行时可打开发布页手动下载。

![首次启动和更新入口，图中版本号为演示数据](launcher.png)

**历史版本**。2.0 及更早的发行包仍使用命令行。Windows 首次准备使用 `Prepare.cmd`，Mac 使用 `Prepare.command`，Mac 后续启动使用 `Start.command`。首次迁移到图形版需要手动下载并解压新版，再将已有快照放到程序旁。

## 从源码运行

竞赛对照需要完整快照，命令见根目录 README。只需试用时可走以下小样本流程。

安装 64 位 Python 3.14 后双击项目根目录的 `start.cmd`。脚本会检查或新建 `.venv` 并安装依赖。已有 `.venv` 使用其他 Python 版本时会停止，保留原环境。

如果缺少 `build/arena.duckdb`，脚本会下载或复用四场默认比赛的原始样本，然后生成数据库。首次安装和缺少样本时需要联网。原始数据默认位于项目同级目录 `stl-hackathon-2026-grid-starter`，可提前用 `STL_DATA_DIR` 指向项目以外的目录。

服务启动后打开 [RoundScope](http://127.0.0.1:8765/)。按 Ctrl+C 停止。若端口被占用，可在项目根目录用 PowerShell 指定端口。

```powershell
.venv\Scripts\python.exe -m scout.server --db build/arena.duckdb --host 127.0.0.1 --port 8766
```

在 `/api/health` 看到 `{"status":"ok"}` 表示服务已响应。用 `/api/catalog` 检查数据目录接口。变更比赛范围时先停服，另建数据库，再用 `--db` 指向新文件。启动脚本会复用现有数据库，修改原始文件不会自动触发重建。

## 私有访问与容器

只给获授权人员访问。请遵守原始数据目录内的 LICENSE.md，禁止将 GRID 数据、数据库或可提取这些内容的服务公开发布。检查 `web/` 只包含预期对浏览器可见的静态资源。

默认监听本机，无密码时同一台电脑上的其他用户也可能访问。设置环境变量 `ROUNDSCOPE_PASSWORD` 后，所有路径均要求 HTTP Basic 身份验证，用户名为 `scout`。非本机绑定必须设置密码。依据 [RFC 7617](https://www.rfc-editor.org/rfc/rfc7617.html)，Basic 凭据本身没有加密。远程访问请通过受限网络内的 HTTPS 反向代理，保留 Authorization 请求头，并限制登录尝试。不要直接向外开放 8765。

以下为 Docker Compose 部署步骤，本机未运行容器验证。先在宿主机生成 `build/arena.duckdb` 并停止本机服务。容器以 UID 10001 启动，需对该文件有读权限。使用 PowerShell 7 在项目根目录执行。

```powershell
$env:ROUNDSCOPE_PASSWORD = Read-Host -MaskInput '设置访问密码'
docker compose up --build -d
docker compose logs --tail 50
curl.exe -u scout http://127.0.0.1:8765/api/health
```

Compose 只将端口发布到宿主机回环地址，数据库以只读方式挂载。更新数据库前执行 `docker compose down`，更新后再次启动。密码经容器环境变量传入，有 Docker 管理权限的人员可读取它。请勿将密码写入仓库或共享 Compose 的完整配置输出。

## 服务行为

Waitress 使用 8 个工作线程，最多同时执行 4 个常规分析请求。超过限制时返回 503 和 `Retry-After: 1`。静态文件和健康检查不占分析名额。读取接口支持 GET 和 HEAD，响应采用私有缓存并通过 ETag 重新验证。304 节约传输流量，仍会执行对应的服务调用。

[AI 教练](ai-coach.md) 的 `/api/coach` 和 `/api/coach/test` 接受 POST，不写入数据库。模型单独限制为一次一项分析或测试，繁忙时返回 429。模型状态、POST 和错误响应禁止 HTTP 缓存。反向代理需保留原始 Host，允许 8 KiB JSON 请求体及至少 185 秒的响应等待时间，不应记录请求体。多人或容器部署请使用服务端预设，只有绑定回环且从本机直接访问的工作台允许手填地址。

## 变更与回退

1. 将新增样本构建到 `build/next.duckdb`，使用 `python -m tools.check_snapshot --db build/next.duckdb` 复核。原服务仍读取旧快照。
2. 在另一个本机端口以 `--db build/next.duckdb --port 8766` 启动，验证目录、指标、地图和回放。确认无误后停服，保留旧库为短期回退副本，使用新库启动主服务。切换时避免浏览器继续使用旧页面。
3. 回退时停服并改用旧库启动。注意更新版本时保持应用与快照字段兼容。赛事授权结束后按许可处理源缓存、构建数据库、备份、笔记与导出物。

笔记使用浏览器 localStorage，以域名和端口隔离，无跨设备同步。更换端口或浏览器后不会自动显示。需要保存时先导出简报，清空本站数据会清除笔记。
