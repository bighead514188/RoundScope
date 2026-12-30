# RoundScope 2.0　无畏契约战队分析系统

[中文工作台](http://127.0.0.1:8765/) · [English interface](http://127.0.0.1:8765/?lang=en) · [Judge guide & methodology](docs/JUDGING.md) · [教练速查](docs/coach.md) · [私有部署](docs/deployment.md) · [验收记录](docs/validation.md) · [待优化问题清单](docs/backlog.md)

RoundScope 让教练从队伍习惯直接跳到原回合。支持敌队侦察、Cloud9 与 Cloud9 GC 自查。两个名单独立统计。当前版本包含 M01 到 M07 的数据管道、特征、模型、工作台、回合复盘与交付工具。详见[模块与接口](docs/modules.md)、[逐项口径](docs/metrics.md)和[算法说明](docs/intelligence.md)。

## AI 教练

在「赛前情报 → AI 反制战术」可从对手习惯生成三阶段反制方案，发送到可编辑的战术板。无需模型即可使用规则方案。详见[赛前情报说明](docs/prep.md)。

在「回合档案 → 打开回合 → AI 教练」选择本回合、本地图局或整场系列赛。默认使用本地 Qwen3.5-9B，Windows x64 可运行 `./tools/SetupCoach.ps1` 安装。也可以打开「模型来源 → 外部 API」，填写兼容 Chat Completions 的 HTTPS 地址、模型 ID 和 API Key。测试连接无需比赛数据。详见[模型配置、统计范围和限制](docs/ai-coach.md)。不安装模型也能正常播放回合。

## Windows 和 macOS 下载

打开[最新正式版](https://github.com/bighead514188/RoundScope/releases/latest)或[历史版本](https://github.com/bighead514188/RoundScope/releases)。按设备选择压缩包，完整解压到可写目录。Mac 用户可在「苹果菜单 → 关于本机」查看芯片。

| 设备 | 下载文件的结尾 | 图形版启动程序 |
| --- | --- | --- |
| Windows x64 | `-Windows.zip` | `RoundScope.exe` |
| Mac，Apple 芯片（M 系列） | `-macOS-arm64.zip` | `RoundScope.app` |
| Mac，Intel 处理器 | `-macOS-x86_64.zip` | `RoundScope.app` |

发行包内置 Python，不含比赛数据。已有兼容的 `arena.duckdb` 时，将其放在启动程序旁。首次准备数据前请阅读[授权和部署说明](docs/deployment.md)。获授权后可在启动窗口中确认许可，查看下载、建库和载入进度。使用工作台时请保持窗口打开。

启动器会检查 GitHub 最新正式版。发现新版时，点击「更新到最新版」即可下载、校验并重启，保留本地比赛数据库。**2.0 及更早的发行包**仍使用原有启动脚本，需要在首个图形版发布后手动下载一次。

## 直接使用

本机工作目录已有 `build/arena.duckdb`。双击项目根目录的 `start.cmd` 运行当前源码。若已启动旧版，请在旧版控制台按 Ctrl+C 停止服务后再启动。浏览器右上角可切换语言。历史发行包保留打包时的界面。

| 工作台 | 可以完成的判断 |
| --- | --- |
| [赛前情报](docs/prep.md) | 选我方、对手、地图和攻防，按优先级查看应对建议、命中回合与反例，打印简报，查看哨兵布防与狙击手威胁地图，检测己方战术暴露，连播精选片段，绘制 A/B 路线评估沿途风险 |
| 战术总览 | 结合回合胜率、首杀、转化、手枪局和最近比分，选出复查对象 |
| 技能地图 | 按选手、英雄、技能和时间窗比较准备期与实战释放区域。显示热力图和散点图，点击热点跳转到对应事件。切换冥驹图层看开局持有者、持有变化和分时位置 |
| 能力画像 | 查看[选手画像](http://127.0.0.1:8765/?page=profiles)与[战队画像](http://127.0.0.1:8765/?page=profiles&subject=team)，对比不同选手、战队或同一对象在两组条件下的六维评分和 18 项明细，复查各自的回合 |
| 选手与经济 | 查看选手明细、首杀首死、伤害、助攻、武器、攻防目标、装备对位与阵容表现 |
| 战术模式 | 复查 5 秒补枪、开局双人施法、同伴间距、重复开局和技能首次释放时间 |
| 对照分析 | 核对同英雄开局使用率差异、独立对照、未命中回合、上回合结果、近期变化和按系列赛留出的模型误差 |
| 回合档案 | 逐秒查看双边阵容、位置、血量与事件。按日期、对手和笔记搜索，可收藏并导出简报 |
| [战术板](http://127.0.0.1:8765/board.html) | 自选地图、英雄、技能与道具。分阶段画路线、记录分工、演示和导出。也可从复盘带入当前切片的可见站位 |

### 能力画像、战术板与复盘

选手卡和战队卡分别标注常用角色和常用阵容。击杀、伤害、首杀、助攻、生存、补枪各由三项细分评分组成。选手与战队各自参照全库同类样本，筛选后仍用同一参照。分数用于定位复查方向，样本少时波动较大。详见[六维评分与分母](docs/player-cards.md)。

点「对比」进入[选手对比](http://127.0.0.1:8765/?page=profiles&compare=1)或[战队对比](http://127.0.0.1:8765/?page=profiles&subject=team&compare=1)。左右可以独立选择地图、攻防和高级筛选，也可以选择同一名选手或同一支战队。试试[对比 Cloud9 在莲华古城的进攻与防守](http://127.0.0.1:8765/?page=profiles&subject=team&compare=1&team=79&map=lotus&side=attacker&compareTeam=79&compareMap=lotus&compareSide=defender)。数值默认左右并排，雷达图默认分开，可切换为「重叠对比」。

战术板和复盘默认开启「技能范围」。战术板可预览、放置和转向。复盘中点击技能事件可看示意、尺寸或生效条件。对落点未知的范围技能，点击地图可以自由试放，试放结果不计入比赛数据。详见[技能尺寸与来源](docs/ability-ranges.md)。

复盘默认打开「显示估算站位」。虚线和 ≈ 标出用前后观测推算的位置。关闭后只保留有效切片坐标。推演会保留当前可见站位与估算标识，战队统计始终使用原始数据。详见[估算规则与误差验证](docs/replay-positions.md)。

战术板独立于分析样本和筛选条件。编辑结果保存在当前站点的浏览器本地存储。先导出 JSON 再换浏览器或端口。使用方法见[教练速查](docs/coach.md)。导出含比赛位置的战术时请遵守原始数据的使用范围。

技能地图、回合复盘和战术板共享 13 张静态矢量底图。几何及坐标校准改编自 [Icarus](https://github.com/SunkenInTime/icarus/tree/9dc88d39723ed49a90118ec0c3a949097b20ae18)，保留[来源、修改说明与 Apache 2.0 许可](web/icarus.html)。英雄及技能图标、地图点位来自 Valorant-API。当前底图不按赛事历史版本切换。

仓库包含离线素材。需要重建时可用 `python tools/build_callouts.py`、`python tools/fetch_abilities.py` 和 `python tools/build_tactical_maps.py`。后两项在本地无缓存时需要联网。几何重建另需 NumPy、Shapely 2.x，日常启动不需要这两个包。启动本地服务后使用 `python tools/check_board.py` 做浏览器验收。

### 一条复核路径

1. 进入 [Cloud9 在莲华古城的对照分析](http://127.0.0.1:8765/?page=chart)。10.06 版本进攻方，霓虹前十秒使用高速通道为 20/29，独立对照三队为 9/36。
2. 选择「查看样本与反例」检查 20 个命中回合和 9 个未命中回合。可切换到 36 个对照回合复盘。Cloud9 分母仅来自两场系列赛，未控制装备和其他英雄。
3. 选择[查看分布](http://127.0.0.1:8765/?side=attacker&page=map&hero=neon&ability=fast-lane&window=early&patch=10.06)。20 个可分区回合中有 16 个从 A 大厅附近释放。点击热点、选择回合，确认首轮道具和队友跟进。施法者位置无法证明技能落点或最终进攻方向。
4. 在复盘底部写笔记并收藏。笔记只保存在当前浏览器和站点，按战队视角保存，不随链接共享。导出简报包含当前全局筛选范围的指标、重点样本、反例、建议和收藏。导出前检查笔记内容。地图的局部筛选仅影响图层。

## 数据与启动

当前选取 VCT Americas、Masters Toronto 及 Cloud9 GC 相关赛事。139 个来源中纳入 129 场系列赛、30 支战队、12 张地图、323 个地图局、6,826 回合、5,430,420 个选手时间切片和 241,364 次全阶段技能事件。10 段不完整、回滚、无效或缺关键边界的数据隔离在 `sessions`。数据中心显示本地实际覆盖和 UTC 日期。比赛索引更新后数量可能变化。

源代码包和各平台评审包都不含 GRID 数据库和原始文件。首次准备评审环境请按[部署指南](docs/deployment.md)操作。源码从项目根目录执行以下命令可重建扩大样本。只运行 `start.cmd` 且没有数据库时使用四场小样本，无法复现完整独立对照。建同名快照前请先停止服务。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/fetch_arena.py --circuit --build build/arena.duckdb
.\.venv\Scripts\python.exe -m scout.server --browser
```

## 开发与验收

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m tools.check_snapshot
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools/check_profiles.py
.\.venv\Scripts\python.exe tools/check_ui.py --out build
.\.venv\Scripts\python.exe tools/check_board.py
.\.venv\Scripts\python.exe tools/check_ranges.py
node --test tests/ability-ranges.test.mjs tests/report-scope.test.mjs
.\.venv\Scripts\python.exe tools/package_windows.py
.\.venv\Scripts\python.exe tools/package_release.py
```

Python 单元测试使用合成数据。技能字典和对比筛选测试使用 Node.js 24，运行工作台无需安装 Node.js。快照检查覆盖所有已选战队与地图。启动无密码的本机服务后，`tools/check_profiles.py` 可使用 Chromium 或 Edge 检查两类画像，支持含常规地图和英雄的合成快照。若当前队伍有多张地图，还会检查跨图对比。全赛区浏览器验收使用本机 Edge、完整赛区快照和默认端口。测试使用临时浏览器上下文。`build` 内的截图、简报仅供本地检查。

## 自动发布 Windows 和 macOS 版本

将新版本标签推到 GitHub 即可触发 [Desktop release](https://github.com/bighead514188/RoundScope/actions/workflows/windows-release.yml)。支持 `1.2`、`1.2.3` 及带小写 `v` 的相同格式。确认目标提交含工作流后，按实际版本号执行以下命令。

```shell
git tag -a 1.2 -m "RoundScope 1.2"
git push origin 1.2
```

工作流在 Windows x64、Apple 芯片和 Intel Mac 上分别从标签提交构建，自动把版本写入构建副本，运行单元测试并用合成比赛启动程序。三项构建均通过后，GitHub Release 提供独立 EXE、Windows 和源码压缩包及其 `SHA256SUMS.txt`，两个 Mac 压缩包及其 `SHA256SUMS-macOS.txt`。发布使用仓库自带的 `GITHUB_TOKEN`。推送标签的用户需有仓库写入权限。若从另一条 Actions 工作流用默认 `GITHUB_TOKEN` 推送标签，GitHub 不会触发新的推送工作流，可手动运行。

补发旧版本时，在 Actions → Desktop release → Run workflow 选择 `main`，输入已存在的标签名。只为已发布版本补充 Mac 下载时，勾选 `macos_only`。旧版本不会取代较高版本的 Latest 标记，重复运行会保留已发布的附件。若上传中断，可重新运行以补全同一提交的自动草稿。发布说明可在打标签前写入 `.github/release-notes/版本号.md`，文件名省略前缀 `v`。

## M01 时间切片示例

[打开验收笔记本](notebooks/01_time_slices.ipynb)。仓库保留代码与说明，按下方步骤在本地生成图表和运行结果。示例采用 2025 年 1 月 3 场 Cloud9 系列赛与 2026 年 9 月 1 场 Cloud9 GC 系列赛，共 9 个地图局、195 个回合。两支战队独立统计。

以 10.00 版本的莲华古城为例，Cloud9 的 v1c 使用幽影防守时，在 27 个符合条件的回合里都于开局前 10 秒交过烟。10 至 20 秒内再次交烟的有 12 个回合。回看第二个时间窗时，三场比赛分别是 4/12、1/7 和 7/8。可以优先回看第三场，核实变化发生在什么局势下。三个对手和经济条件不同，现有样本无法判断原因，也无法代表当前打法。

### 在 Windows 复现四场示例

项目使用 Python 3.14 自带的 Zstandard 流式解压。先在项目根目录运行以下 PowerShell 命令。已配置的工作区可直接从下载命令开始，下载器会检查本地文件。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/fetch_sample.py
.\.venv\Scripts\python.exe -m valprep
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

默认数据目录为项目同级的 `../stl-hackathon-2026-grid-starter`。下载与建库均可传 `--data-dir` 或设置环境变量 `STL_DATA_DIR`。文件缺失时先下载。脚本只取选中的无畏契约文件和必要索引，不拉取完整仓库。

默认输出为 `build/scouting.duckdb`。每次重建包含本次指定的全部系列赛，校验成功后替换同名快照。需要保留旧库时，使用 `--output build/other.duckdb`。在 Windows 下重建前请关闭连接该文件的客户端。以下命令复现本次验收，额外检查双数据流和回滚样本。

```powershell
.\.venv\Scripts\python.exe tools/fetch_sample.py 2748746 2748750 2748754 2972931 2855006 2855902
.\.venv\Scripts\python.exe -m valprep 2748746 2748750 2748754 2972931 2855006 2855902 --step-ms 1000 --max-age-ms 2000
```

可选的笔记本环境用 `.\.venv\Scripts\python.exe -m pip install -r requirements-notebook.txt` 配置。选择这个虚拟环境的 Python 内核运行。图表优先使用微软雅黑，也支持 Noto Sans CJK SC 和苹方。笔记本固定核对上面四场有效样本及默认参数。

## 在 DuckDB 中复查

在项目根目录建立只读连接。以下两个查询分别得到命中比例和对应回合。每窗只统计至少使用过一次的回合，位置缺失不影响使用次数。两个时间窗可能包含同一回合。

```python
import duckdb
db = duckdb.connect("build/scouting.duckdb", read_only=True)
db.execute("SET TimeZone='UTC'")
db.execute("""
    CREATE TEMP VIEW smoke AS
    SELECT * FROM opening_windows('omen', 'dark-cover', 10000, 2)
    WHERE map_name='lotus' AND side='defender' AND team_id='79' AND player_id='10612'
""")
print(db.execute("""
    SELECT from_ms, until_ms, sum(hit) AS hit_rounds, count(*) AS eligible,
           sum(cast_count) AS casts, sum(located_casts) AS located
    FROM smoke GROUP BY ALL ORDER BY 1
""").fetchall())
print(db.execute("""
    SELECT series_id, session_no, game_id, round_no, event_ids
    FROM smoke WHERE from_ms=10000 AND hit ORDER BY 1,2,3,4
""").fetchall())
db.close()
```

## 数据契约

| 表或视图 | 每行对应 | 使用注意 |
| --- | --- | --- |
| `sources`、`sessions` | 系列赛、单次数据流 | 文件覆盖、回退次数和排除原因，序号重新开始的流单独处理 |
| `rounds` | 一个回合 | 按系列赛、数据流、地图局、回合号定位。结局和时长只用于标签与回顾 |
| `round_players` | 选手 × 回合 | 冻结结束时的攻防方、英雄、剩余经济、装备价值、大狙持有状态 |
| `round_events`、`live_events` | 回合内事件、交战阶段事件 | 事件包序号和包内索引可定位原始记录，保留发生时间及按顺序可用时间 |
| `casts` | GRID 技能事件 | 左连接官方补充数据。质量为 ok 才显示插值后的释放者位置，不能当作技能落点 |
| `player_updates` | 选手在某一可用时刻的末次状态变化 | 合并局部字段。保留 GRID 原始血量与位置证据 |
| `time_slices`、`player_slices`、`team_slices` | 时间窗、选手片首状态、战队片首汇总 | 主键以回合定位键加 `start_ms`，选手或战队层再加相应 ID |
| `opening_windows(agent, ability, width_ms, n_windows)` | 一名选手在一回合的一个观察窗 | 只纳入覆盖所有窗口的出场回合，包含期间阵亡的选手。输入与英雄匹配的技能 ID |

### 时间与缺失

- 回合定位键为 `series_id, session_no, game_id, round_no`。按事件包序号和包内索引重放。冻结结束前记为 buy，冻结结束至判胜事件前记为 live，其余记为 post。交战零点是冻结结束，时间单位毫秒。判胜前同毫秒的击杀仍属于 live，末窗为此保留最后 1 毫秒。
- 片首状态只读取 `available_ms <= start_ms` 的最后一次更新。可用时间取当前回合已读取事件时间的累计最大值。它是按事件顺序重建的下界，实际网络到达时间未知。回顾按 `elapsed_ms` 分桶，不能把整窗结果用于同一窗起点的预测。插值坐标另需检查 `cast_position_available_ms`，避免提前使用后一帧。
- 位置单位为厘米。开局首次记录或坐标变化才重置计时，死亡清空坐标。最近坐标变化时间距切片不超过上限时标记为 `at_cutoff` 或 `carried`。超期、缺失、阵亡分别标为 `stale`、`unknown`、`dead`，切片坐标均置空。该规则无法区分站定与数据未刷新，不能据此计算精确轨迹。
- 生死优先用 GRID 的 `alive`。存活者血量不在 1 至上限范围时置空，原始值留在 `player_updates`。护甲只表示最近报告值。四场示例中 1,086 条存活切片未通过血量检查。扩大样本的质量检查见[指标字典](docs/metrics.md)。
- 无效会话、事件回滚、暂停、序号断裂或关键边界缺失等情况采取保守整段隔离，详见 `sessions.excluded_reason`。当前尚未实现回滚重放。完整场次的逐队比分必须与 `meta/games.csv` 一致。新赛制或结构变化可能需要扩展解析器。

## 数据来源与使用

[赛事要求](https://cloud9.devpost.com/details/submission-specifics) · [GRID 数据仓库](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter) · [技能补充说明](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/tree/main/val-ability-supplements) · [数据许可](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md)

赛事数据限比赛项目使用。原始包、明细、缓存和构建出的数据库留在本地。测试使用合成数据。GRID 事件版权归 GRID eSports GmbH 与 Riot Games, Inc. 所有，补充数据及索引版权归 Cloud9 Esports, Inc. 所有。
