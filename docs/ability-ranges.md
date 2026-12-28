# 战术板与回放的技能范围

**这些轮廓用于讨论战术。** 在战术板上，可把烟幕中心放在入口试封，也可拖动方向技能比较覆盖。回放中的 GRID 事件只说明某人使用了技能。补充坐标表示施法者当时的插值位置，无法据此确认抛物线、落点、实际覆盖或命中。切勿据此计算命中率、技能收益或敌方人数。

## 图形读法

- 所有线性尺寸单位为米，取 PC 版俯视参考值。下表中 `R` 表示圆或扇形半径，`°` 表示扇形完整夹角，`长×宽` 指纵向距离和横向全宽。单个长度只画中心线，屏幕线宽没有物理含义。
- 常规圆的中心是计划落点、装置、锚点或爆点。KAY/O 的无效命令、斯凯的愈生之息、维斯的铁棘禁园采用施法者作为参考中心。持续技能的中心可能移动，回放只展示施法瞬间的参考圈。
- 方向技能从生效区起点延伸。玉城、裁断、震慑绊线以两端的中点定位。暗魇、稳态剥离、剧震余波、狂猎之怒的宽度按半径的两倍换算，忽略首尾曲面。高速通道展示双墙间距与前方长度，通道内部可通行。
- 多阶段技能只选一个明确阶段。例如彩雷飞溅取主雷外圈，自动哨兵取探测半径，孤高火力取击杀后的减速圈。多落点技能一次示意一个点。可弯曲、可提前停止或可蓄力的技能一般取直线最长值。墙面、楼层、视线、生成时间、移动与碰撞均未模拟。
- 没有数字的技能给出定性说明。例见[薄冰](https://wiki.playvalorant.com/en-us/Slow_Orb)随地面展开、[阻域屏障](https://wiki.playvalorant.com/en-us/Barrier_Mesh)多向生成且单段最长约 10 米、[哨戒炮台](https://wiki.playvalorant.com/en-us/Turret)搜索约 100° 的前方视野。炮台的激活距离不能替代射程。

## 事件对照与尺寸来源

按项目[双语技能表](../web/abilities.js)的当前按键排列，对应[事件词典](../web/lexicon.js)中的技能标识。表格包含预留别名和未出现在本地比赛中的技能。数据来自 [VALORANT Wiki](https://wiki.playvalorant.com/en-us/Abilities) 各技能的 Stats 与历史记录，点击数字可查看具体条目。页面会更新，包含游戏文件数值、补丁说明和社区测试值。所有轮廓均按近似参考处理，没有逐补丁还原历史版本。例见[铁棘禁园](https://wiki.playvalorant.com/en-us/Steel_Garden)的半径变更与[夜临](https://wiki.playvalorant.com/en-us/Nightfall)的宽度变更。

| 英雄与标识 | C | Q | E | X |
| --- | --- | --- | --- | --- |
| 星礈 `astra` | `gravity-well` [R4.75](https://wiki.playvalorant.com/en-us/Gravity_Well) | `nova-pulse` [R4.75](https://wiki.playvalorant.com/en-us/Nova_Pulse) | `nebula-dissipate` / `nebula` [R4.75](https://wiki.playvalorant.com/en-us/Nebula_/_Dissipate) | `cosmic-divide` |
| 铁臂 `breach` | `aftershock` [10×6](https://wiki.playvalorant.com/en-us/Aftershock) | `flashpoint` | `fault-line` [56×8](https://wiki.playvalorant.com/en-us/Fault_Line) | `rolling-thunder` [32×18](https://wiki.playvalorant.com/en-us/Rolling_Thunder) |
| 炼狱 `brimstone` | `stim-beacon` [R6](https://wiki.playvalorant.com/en-us/Stim_Beacon) | `incendiary` [R4.5](https://wiki.playvalorant.com/en-us/Incendiary) | `sky-smoke` [R4.15](https://wiki.playvalorant.com/en-us/Sky_Smoke) | `orbital-strike` [R9](https://wiki.playvalorant.com/en-us/Orbital_Strike) |
| 尚勃勒 `chamber` | `trademark` [R10](https://wiki.playvalorant.com/en-us/Trademark) | `headhunter` | `rendezvous` [R18](https://wiki.playvalorant.com/en-us/Rendezvous) | `tour-de-force` [R6](https://wiki.playvalorant.com/en-us/Tour_De_Force) |
| 暮蝶 `clove` | `pick-me-up` | `meddle` [R4](https://wiki.playvalorant.com/en-us/Meddle) | `ruse` [R4](https://wiki.playvalorant.com/en-us/Ruse) | `not-dead-yet` |
| 零 `cypher` | `trapwire` [15](https://wiki.playvalorant.com/en-us/Trapwire) | `cyber-cage` [R3.72](https://wiki.playvalorant.com/en-us/Cyber_Cage) | `spycam` | `neural-theft` |
| 钢锁 `deadlock` | `barrier-mesh` | `sonic-sensor` [9×8](https://wiki.playvalorant.com/en-us/Sonic_Sensor) | `gravnet` [R6.5](https://wiki.playvalorant.com/en-us/GravNet) | `annihilation` [R6.5](https://wiki.playvalorant.com/en-us/Annihilation) |
| 黑梦 `fade` | `prowler` | `seize` [R6.58](https://wiki.playvalorant.com/en-us/Seize) | `haunt` [R30](https://wiki.playvalorant.com/en-us/Haunt) | `nightfall` [40×20](https://wiki.playvalorant.com/en-us/Nightfall) |
| 盖可 `gekko` | `mosh-pit` [R6.2](https://wiki.playvalorant.com/en-us/Mosh_Pit) | `wingman` | `dizzy` [R2.5](https://wiki.playvalorant.com/en-us/Dizzy) | `thrash` [R5](https://wiki.playvalorant.com/en-us/Thrash) |
| 海神 `harbor` | `storm-surge` [R6](https://wiki.playvalorant.com/en-us/Storm_Surge) | `high-tide` [60](https://wiki.playvalorant.com/en-us/High_Tide) | `cove` [R4.6](https://wiki.playvalorant.com/en-us/Cove) | `reckoning` [34×21](https://wiki.playvalorant.com/en-us/Reckoning) |
| 遐思 `hush` | `flow` | `flashbulb` | `displacement` | `suspension` |
| 壹决 `iso` | `contingency` | `undercut` [34.875×6](https://wiki.playvalorant.com/en-us/Undercut) | `double-tap` | `kill-contract` [36×15](https://wiki.playvalorant.com/en-us/Kill_Contract) |
| 捷风 `jett` | `cloudburst` [R3.35](https://wiki.playvalorant.com/en-us/Cloudburst) | `updraft` | `tailwind` | `blade-storm` |
| K/O `kay/o` | `frag-ment` [R4](https://wiki.playvalorant.com/en-us/FRAG-ment) | `flash-drive` | `zero-point` [R15](https://wiki.playvalorant.com/en-us/ZERO-point) | `null-cmd` [R42.5](https://wiki.playvalorant.com/en-us/NULL-cmd) |
| 奇乐 `killjoy` | `nanoswarm` [R4.5](https://wiki.playvalorant.com/en-us/Nanoswarm) | `alarmbot` [R5.5](https://wiki.playvalorant.com/en-us/Alarmbot) | `turret` | `lockdown` [R32.5](https://wiki.playvalorant.com/en-us/Lockdown) |
| 迷核 `miks` | `m-pulse` [R5.5](https://wiki.playvalorant.com/en-us/M-pulse) | `harmonize` | `waveform` [R4.72](https://wiki.playvalorant.com/en-us/Waveform) | `bassquake` [R40 · 60°](https://wiki.playvalorant.com/en-us/Bassquake) |
| 霓虹 `neon` | `fast-lane` [45×3.5](https://wiki.playvalorant.com/en-us/Fast_Lane) | `relay-bolt` [R5](https://wiki.playvalorant.com/en-us/Relay_Bolt) | `high-gear` | `overdrive` |
| 幽影 `omen` | `shrouded-step` | `paranoia` [25×8.6](https://wiki.playvalorant.com/en-us/Paranoia) | `dark-cover` [R4.1](https://wiki.playvalorant.com/en-us/Dark_Cover) | `from-the-shadows` |
| 不死鸟 `phoenix` | `blaze` [21](https://wiki.playvalorant.com/en-us/Blaze) | `hot-hands` [R4.5](https://wiki.playvalorant.com/en-us/Hot_Hands) | `curveball` | `run-it-back` |
| 雷兹 `raze` | `boom-bot` [R6](https://wiki.playvalorant.com/en-us/Boom_Bot) | `blast-pack` [R5](https://wiki.playvalorant.com/en-us/Blast_Pack) | `paint-shells` [R5.5](https://wiki.playvalorant.com/en-us/Paint_Shells) | `showstopper` [R7](https://wiki.playvalorant.com/en-us/Showstopper) |
| 芮娜 `reyna` | `leer` | `devour` | `dismiss` | `empress` |
| 贤者 `sage` | `barrier-orb` [10.4×1.5](https://wiki.playvalorant.com/en-us/Barrier_Orb) | `slow-orb` | `healing-orb` | `resurrection` |
| 斯凯 `skye` | `regrowth` [R18](https://wiki.playvalorant.com/en-us/Regrowth) | `trailblazer` [R3.5](https://wiki.playvalorant.com/en-us/Trailblazer) | `guiding-light` | `seekers` |
| 猎枭 `sova` | `owl-drone` | `shock-bolt` [R4](https://wiki.playvalorant.com/en-us/Shock_Bolt) | `recon-bolt` [R30](https://wiki.playvalorant.com/en-us/Recon_Bolt) | `hunter's-fury` [66×3.52](https://wiki.playvalorant.com/en-us/Hunter%27s_Fury) |
| 钛狐 `tejo` | `stealth-drone` [R16](https://wiki.playvalorant.com/en-us/Stealth_Drone) | `special-delivery` [R5.25](https://wiki.playvalorant.com/en-us/Special_Delivery) | `guided-salvo` [R4.5](https://wiki.playvalorant.com/en-us/Guided_Salvo) | `armageddon` [32×12](https://wiki.playvalorant.com/en-us/Armageddon) |
| 禁灭 `veto` | `crosscut` [R30](https://wiki.playvalorant.com/en-us/Crosscut) | `chokehold` [R6.58](https://wiki.playvalorant.com/en-us/Chokehold) | `interceptor` [R18](https://wiki.playvalorant.com/en-us/Interceptor) | `evolution` |
| 蝰蛇 `viper` | `snake-bite` [R4.5](https://wiki.playvalorant.com/en-us/Snake_Bite) | `poison-cloud` [R4.5](https://wiki.playvalorant.com/en-us/Poison_Cloud) | `toxic-screen` [60](https://wiki.playvalorant.com/en-us/Toxic_Screen) | `viper's-pit` [R9](https://wiki.playvalorant.com/en-us/Viper%27s_Pit) |
| 维斯 `vyse` | `razorvine` [R6.25](https://wiki.playvalorant.com/en-us/Razorvine) | `shear` [12×1](https://wiki.playvalorant.com/en-us/Shear) | `arc-rose` | `steel-garden` [R28](https://wiki.playvalorant.com/en-us/Steel_Garden) |
| 幻棱 `waylay` | `saturate` [R6](https://wiki.playvalorant.com/en-us/Saturate) | `light-speed` / `lightspeed` | `refract` | `convergent-paths` [36×13.5](https://wiki.playvalorant.com/en-us/Convergent_Paths) |
| 夜露 `yoru` | `fakeout` | `blindside` | `gatecrash` | `dimensional-drift` |

### 额外事件与版本差异

- [海神在 11.10 改版](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-11-10/)。旧版 `cascade` 为[瀑流](https://wiki.playvalorant.com/en-us/Cascade)，最长行进 35 米，墙宽 9.75 米，单独保留。新版 `storm-surge` 为乱涌。海盾和狂潮按名称匹配，按键随改版发生过变化。
- 同名的 [`reckoning`](https://wiki.playvalorant.com/en-us/Reckoning) 在 11.10 之前采用半径约 21.25 米的移动搜索水池，各个震荡点的区域更小。11.10 起展示推进水墙路径。历史事件缺少可解析版本时，返回版本未知提示。战术板按键 X 始终指新版。
- 星礈的 `stars` 表示星体布置，`astral-form` 表示星界形态，二者均不指向单一生效区域。盖可的 `globule` 对应球体回收。KAY/O 的英雄标识兼容 `kay/o`、`kayo` 与 `K/O`。技能名忽略大小写、空格、连字符、撇号和斜杠。

## 接口与验证

[共享查询](../web/ability-ranges.js)接受 `abilityRange(agent, ability, lang, patch)`。战术板传英雄与 C/Q/E/X，回放传英雄、技能事件名和原始补丁字符串，如 `'11.10'`。语言采用界面默认值，亦可传 `'en'`、`'zh'` 或表示是否为英文的布尔值。返回本地化名称、简短标签、说明和绘图参数。未知组合返回 `shape: 'none'` 和空尺寸。跨英雄同键不得用于猜测事件。

战术板的 30 名英雄共 120 项，含 54 个圆、19 条线或矩形、1 个扇形、46 项定性说明。只读核对本机 `build/arena.duckdb` 的 `casts` 表，版本 10.00 至 13.05，129 个有技能记录的系列赛，共 241,364 条事件。27 名英雄的 104 组英雄与技能标识均解析成功，其中 156,699 条可提供尺寸，84,665 条只提供机制说明。计数包含准备期等全部阶段，仅用于检查字典覆盖，不代表实战样本量或有效施放次数。

执行 `node --test tests/ability-ranges.test.mjs` 检查双语按键、词典标识、参数约束、海神版本边界及未知输入。测试使用静态词典，无需比赛数据。
