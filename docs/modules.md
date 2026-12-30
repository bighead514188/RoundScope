# RoundScope 2.0 模块、接口与边界

七个模块共用一份只读快照。主键为系列赛、数据流、地图局与回合号，服务端追加战队 ID 得到 `rid`。离线数据清洗、实时筛选、赛后统计和模型验证分层执行。分析窗口止于判胜。选手死亡、复活和同一毫秒内的事件依靠 GRID 顺序处理。

## 赛前情报

[七项赛前功能及接口](prep.md)共用 `scout/match_scope.py` 的双队样本。`web/prep.html` 支持中英文，工作台可直达。对手与己方分别从只读快照查询，战术草稿、已保存的战术板及本地录像由浏览器处理。

## 从一个教练问题开始

对手的控场选手经常开局交烟。教练想知道首烟是固定习惯，还是只在特定经济、阵容或对手行为下出现。系统先显示两段时间窗的命中回合与总回合，点开后看每场差异，再定位原回合。只有数据足以支撑时才增加空间解释。

| 模块 | 输入依赖 | 交付与验收 |
| --- | --- | --- |
| M01 时间切片与回合证据 | GRID 事件、技能补充、比分索引 | 统一时间轴、选手与战队状态、技能窗口查询。样本逐队比分吻合，异常流有原因，状态不读取未来记录 |
| M02 基础指标与局势条件 | M01 | `valprep/metrics.sql` 生成选手和战队宽表。`scout/analytics.py` 按指定样本聚合九项指标、首杀、经济、阵容、对手、选手与武器。个人和战队下包分开核验 |
| M03 技能时机与空间分区 | M01、M02 | `spatial.py` 将厘米坐标仿射映射到底图。18 米内最近地名，超出归未分区。`setups.py` 统计有分区的重复施法回合。`profiles.py` 按选手和英雄拆分冥驹持有人次 |
| M04 队内协同和双方交互 | M02、M03 | `intelligence.py` 复算双方 5 秒补枪、3 秒接续。`spacing.py` 统计两人同时存活且坐标有效的前 20 秒切片覆盖、平面距离中位数和 10 米内比例 |
| M05 决策与战术模式 | M02 至 M04 | `intelligence.py` 统计开局施法前缀、反例和按开局已知条件平滑的衔接概率。最近完整系列赛独立留出，比较与全局历史频率的 Brier 误差 |
| M06 适应性与跨队基准 | M02、M05 | 观察同侧输赢后衔接、最近四场变化、同条件跨队基准。`tendencies.py` 控制地图、版本、攻防和英雄，排除直接交手，逐队剔除复核方向，并以 Wilson 区间排序 |
| M07 教练工作台 | M01 至 M06 | `service.py` 维护只读索引和证据。`server.py` 处理静态文件和接口。`web/` 负责中文和英文视图、局部地图、回放、浏览器笔记和打印导出 |

「能力画像」复用 M02 的选手和战队数据及 M04 的补枪配对。`scout/player_cards.py` 在服务启动时分别建立参照分布，按筛选计算 `players[].profile`、`team_profile` 和每维的 `details`，供 `web/profiles.js` 和 `web/profile-compare.js` 共用。页面参数 `subject`、`player`、`face`、`axis` 控制主体、视图和展开项。详见[六维评分](player-cards.md)。

`compare=1` 开启对比，雷达图用 `overlay=1` 开启重叠。左侧沿用全局参数，右侧使用 `compareTeam`、`comparePlayer`、`compareMap`、`compareSide`、`compareAgainst`、`comparePatch`、`compareBuy`、`compareWeapon`、`compareComposition`、`compareSeries`。`web/report-scope.js` 负责恢复和写入右侧筛选。旧链接缺少 `compareMap` 时，右侧初始沿用左侧筛选。新链接始终写入 `compareMap`，省略的右侧攻防和高级筛选表示无限制。

战术板及复盘通过 `web/ability-ranges.js` 读取[范围字典](ability-ranges.md)，共用 `web/ranges.js` 绘图。`tools/build_callouts.py` 根据底图变换生成每米对应的地图单位。战术假设、手动试放和参考轮廓均不进入原始事件或统计。

## 从事件到复盘

1. `tools/fetch_arena.py` 获取索引、比赛事件流和技能补充。`valprep/grid.py` 逐流解析，按事件顺序绑定局内上下文。遇到异常边界时保留隔离原因。
2. `valprep/build.py` 在临时文件中生成持久化快照，先对照地图比分，再执行切片、指标和粒度校验。成功后替换目标文件。失败不会清掉旧快照。
3. 服务启动时一次性读取战队回合、战斗、技能和冥驹快照。报告缓存 24 个全局条件组合，回放缓存 32 个战队视角回合。每个分析请求使用独立的 DuckDB 游标。回放按需取十名选手的帧，避免一次下发全部位置。
4. 页面将全局和地图筛选写入网址。服务端确定样本和各项分母。事件密度由浏览器在当前视图内以高斯核着色，色阶随视图变化，不作为跨条件的量化比较。

## 只读接口

| 请求 | 返回结构 |
| --- | --- |
| `GET /api/health` | 服务存活状态 |
| `GET /api/catalog` | 战队、地图、可用武器、系列赛、对手、版本、阵容、总量、数据流校验与切片设置 |
| `GET /api/report?team=79&map=lotus` | `scope`、`n`、`series`、`games`、`rounds`、`peers`、`kpis`、`players`、`team_profile`、`economy`、`operators`、`intelligence`、`openings`、`skills`、`spatial`、`opponents`、`patches` |
| `GET /api/report?team=79&map=lotus&mode=profiles` | `scope`、`n`、`rounds`、`players`（仅含身份、出场、角色、回合键与画像）、`team_profile` |
| `GET /api/report?team=79&map=lotus&side=attacker&patch=10.06&mode=spatial&window=early&hero=neon&ability=fast-lane` | 单独的空间结果，含事件、可定位数、分区、重复释放、技能明细、样本及位置质量 |
| `GET /api/replay?rid=…` | 用报告返回的 rid 取单回合，含双方选手、按时间排序事件、时间片。角色切换会改变主队视角 |
| `GET /api/coach/status` | 默认 Qwen 状态、是否允许手填配置及预设模型信息，无凭据 |
| `POST /api/coach/test` | 向选定服务发送固定的 JSON 格式测试，不读取比赛 |
| `POST /api/coach` | 提交 `rid`、`scope`、`lang`，使用[默认或指定模型](ai-coach.md)返回复盘报告和回放证据。比赛库仍为只读 |

全局查询条件为 `team, map, side, against, patch, buy, series, composition, weapon`。武器筛选匹配本队任意选手开局已识别的主武器或副武器，经济页的武器统计按人优先取主武器。地图局部条件为 `hero, ability, caster, layer, window, at`。技能指定英雄。`utility` 图层支持 `prep, early, late, opening, middle, end, round`，分别对应准备期、0–10、10–20、0–20、20–40、40 秒后与完整交战期。`op` 图层的 `at` 支持 0、5、10、15、20、30、40 秒。自定义切片间隔可能缺少这些时间点，部署应使用默认一秒切片。

无样本显示为空。无分母的比率为 null。未知战队、重复参数与无效时间窗返回 400，回合不存在返回 404。服务采用 GET 和 HEAD，超负荷时返回 503。详见[部署](deployment.md)。

## 六类特征与五类主体

| 特征 | 选手 | 战队 | 队内关系 | 敌我双方 | 跨队比较 |
| --- | --- | --- | --- | --- | --- |
| 空间 | 释放位置 | 开局分布 | 两人间距 | 交战位置差 | 同图区域偏好 |
| 时间 | 首次施法 | 首次交火 | 技能接续间隔 | 首次伤害后的响应时间 | 同条件节奏分位数 |
| 协同 | 接续参与率 | 连续技能覆盖率 | 常见配对 | 交火后补枪 | 同阵容配合频率 |
| 决策 | 技能使用选择 | 经济与武器选择 | 大狙持有者变化 | 人数变化后的行动 | 同局势行为差异 |
| 战术 | 开局角色 | 高频开局序列 | 小组模式 | 攻守序列共现 | 模式相似度 |
| 适应性 | 近期习惯变化 | 前后半场差异 | 搭档变化 | 对手条件下的变化 | 相对基准的漂移 |

这张矩阵列出研究方向。2.0 的具体实现以上方模块表为准。暂未建模视野、协同覆盖、连续移动、首次伤害后响应、战术意图、真实落点和全赛区排名。即使同一行为在多场比赛中重复，也需要查看相反样本和可比对照。

## 协作和验收

1. 产品经理定义教练的判断与复查路径，注明筛选项、时间窗和样本不足时的显示。
2. 数据分析师维护指标的业务含义、粒度、单位、分子分母、有效条件、缺失处理和证据键。
3. 算法工程师标注原始观测、规则推导与模型估计。先建立可复算的基线，按历史时点构造特征，预测与回顾分开验收。
4. 全栈工程师实现统一数据接口、异常隔离和性能测试。主对话协调共享契约，结合实测结果与用户确认下一模块。

### 复现验收

运行 `python -m unittest discover -s tests -v` 检查合成数据与接口。`python -m tools.check_snapshot` 检查每个战队地图组合、全局分母和对照排除，并逐组抽查一个回放。启动本地服务后运行 `python tools/check_ui.py --out build` 做浏览器验收。具体命令与工具版本见项目主页。
