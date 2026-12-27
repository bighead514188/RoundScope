// Run these on complete text nodes and decoded attributes before matching terms.
export const rules = [
  [/^(\d+) 秒 · 未采样$/, '$1s · Not sampled'],
  [/近 (\d+) 个有样本的地图局，按时间升序/g, 'Last $1 maps with data, oldest first'],
  [/涉及 (\d+) 场系列赛/g, 'Across $1 series'],
  [/本队 (\d+) 场系列赛。/g, 'Team sample of $1 series. '],
  [/命中回合首次释放中位时间 ([\d.]+) 秒。/g, 'The median first cast came at $1s. '],
  [/其中 (\d+\/\d+) 个已分区回合从(.+?)附近释放。/g, 'Cast near $2 in $1 rounds with a known zone.'],
  [/其他 (\d+) 队/g, '$1 peer teams'],
  [/(\d+(?:\.\d+)+) 版本/g, 'Patch $1'],
  [/涉及 (\d+) \/ (\d+) 回合/g, '$1 / $2 rounds'],
  [/(\d[\d,]*) 次(?=\s*$)/g, '$1 casts'],
  [/(\d+) 局(?=\s*$)/g, '$1 rds'],
  [/(\d+) 胜(?=\s*$)/g, '$1 won'],
  [/· 胜 ·/g, '· Win ·'],
  [/· 负 ·/g, '· Loss ·'],
  [/^(\s*)(\d+) 秒(\s*)$/g, '$1$2s$3'],
];

export const terms = {
  '进攻': 'Attack', '防守': 'Defense', '全阵营': 'Both sides', '攻防双方': 'Both sides',
  '手枪局': 'Pistol', '节省': 'Eco', '轻装': 'Light', '混装': 'Mixed', '全装': 'Full', '未知': 'Unknown',
  '前 20 秒': 'First 20s', '0 – 10 秒': '0–10s', '10 – 20 秒': '10–20s',
  '前 10 秒 · 排除短回合': 'First 10s · Full window',
  '主副武器分别计数，同一回合可以同时持有两种武器。': 'Primaries and sidearms count separately. A round can include both.',
  '仅统计时长达到 10 秒的回合': 'Only rounds lasting at least 10s',
  '该时刻未采样，请选择其他时刻': 'No sample at this time. Select another time.',
  '20 – 40 秒': '20–40s', '40 秒后': '40s+', '整回合': 'Full round', '准备阶段': 'Buy phase',
  '当前范围无可用样本': 'No data in this range',
  '查看回合证据': 'Review rounds', '全部样本': 'All rounds', '查看样本与分母': 'See hits and eligible rounds',
  '开局首发': 'Opening cast', '出场后前 10 秒使用': '· Cast in first 10s',
  '开局双人接续': 'Opening duo', '开局 10 秒内相邻施法间隔 ≤ 3 秒': 'Consecutive casts ≤ 3s apart in first 10s',
  '拿下首杀后获胜': 'Rounds won after first kill', '首杀转化': 'First kill conversion',
  '拿到首杀后赢下回合': 'Win rate after first kill', '首杀样本': 'First kill rounds',
  '暂时没有足够的事件': 'Not enough events',
  '战术洞察': 'Tactical insights', '战术分析': 'Patterns', '选手表现': 'Player stats',
  '完整数据': 'All stats', '最近地图局': 'Recent maps', '回合档案': 'Round archive',
  '按出场回合及击杀排序，展示前五位。均伤为 GRID 记录的交战期每回合对敌伤害。':
    'Top five by rounds played, then kills. ADR uses live enemy damage recorded by GRID.',

  '全部英雄': 'All agents', '英雄': 'Agent', '全部技能': 'All abilities', '技能': 'Ability',
  '全部选手': 'All players', '选手': 'Player', '热力': 'Heat', '散点': 'Dots',
  '开局大狙持有者位置': 'Starting Op holders', '技能释放散点图': 'Cast locations', '技能释放热图': 'Cast heatmap',
  '开局记录到持有 Operator 的选手在指定时刻的位置。可能已经换枪，不能据此认定架枪。':
    'Locations at the selected time for players who started with an Operator. They may have switched weapons. Positions alone cannot confirm a held angle.',
  '位置为技能释放者的插值位置，并非技能落点。颜色反映当前视图内的相对密度，点击热点查看回合。':
    'Dots estimate the caster’s position. Landing spots are unknown. Colors show relative density in this view. Select a hotspot to review rounds.',
  '打开技能地图': 'Open utility map', '时间范围': 'Time range', '区域': 'Zone',
  '当前范围内缺少可定位事件': 'No events with locations in this range',
  '大狙开局持有者': 'Starting Op holders', '高频技能': 'Top abilities', '开局持有大狙': 'Started with Op',
  '其他': 'Other', '可定位': 'located', '重复释放': 'Repeat casts', '其他区域': 'Other zones',
  '未分区': 'Unassigned', '烟雾': 'Smoke', '侦查': 'Recon', '陷阱': 'Trap', '闪光': 'Flash',
  '伤害': 'Damage', '位移': 'Mobility', '控制': 'Control', '支援': 'Support',
  '相邻回合单狙换人': 'Single Op holder changes across rounds', '相邻回合换人': 'Holder changes',
  '换人前': 'Previous rounds', '全部可比': 'All eligible rounds', '开局持狙': ' · Started with Op',
  '全队开局持有率': 'Team Op start rate', '全部已知': 'Known loadouts',
  '换人只比较同图同攻防且都只有一把大狙的相邻回合，不能确认枪支转交。选手和秒数只影响地图与对应分布。':
    'Compares consecutive rounds on the same map and side with one Op each. A change of holder does not prove a handoff. Player and time filters affect only the map and its distribution.',
  '全队持狙人次占比': 'Share of Op starts',
  '分母为开局所有大狙持有人次，同回合两人各记一次。按选手和英雄组合统计。':
    'Share of all Op starts by player and agent. Two holders in one round count as two starts.',
  '没有持有记录': 'No Op starts recorded', '重复释放区域': 'Recurring cast zones',
  '按攻防与英雄技能分组，统计有分区的使用回合，优先展示可布置技能。至少 3 个回合。重复释放按回合去重。':
    'Grouped by side, agent and ability. Requires at least 3 rounds with a known zone. Each round counts once. Placeable utility appears first.',
  '暂无重复出现 3 个回合的分区': 'No zone repeats in 3 rounds',
  '按能划分区域的使用回合去重。位置指施法者所在区域，技能落点未知。':
    'Each round with a known zone counts once. Zones show caster positions. Landing spots are unknown.',
  '区域分布': 'Zone breakdown',
  '按最近地图点位归属，超过 18 米计入未分区。以可定位事件为分母，展示频次最高的七个区域。':
    'Top seven zones as a share of all located events. Each event uses the nearest callout within 18 m. Others remain unassigned.',
  '筛选条件下没有相关记录': 'No matches for these filters',
  '个持有者快照': 'holder snapshots', '次释放': 'casts', '地图事件 · 涉及回合': 'Map events · Rounds',
  '技能释放': 'Utility', '大狙持有者': 'Op holders', '技能与空间': 'Utility map',
  '追踪开局持有 Operator 的选手。后续位置不代表此时仍在持枪。':
    'Tracks players who started with an Operator. They may have switched weapons since then.',
  '点击地图热点查看回合。颜色按当前视图的释放密度归一化，位置表示施法者所在处。':
    'Select a hotspot to review rounds. Color shows relative cast density in this view. Locations mark the caster.',

  '查看': 'View', '胜负': 'Results', '阵容': 'Comp', '平均装备': 'Avg. loadout',
  '我方 ↓ 对手 →': 'Us ↓ Opp →', '回合': 'Rounds', '击杀': 'K', '死亡': 'D', '助攻': 'A',
  '回合均伤': 'ADR', '交战均伤': 'Live ADR', '均伤': 'ADR', '首杀': 'FK', '首死': 'FD',
  '大狙': 'Op', '下包': 'Plants', '拆包': 'Defuses', '常用英雄': 'Agents', '选手与经济': 'Players & economy',
  '点击选手查看武器、英雄和参战回合，点击列名切换排序。':
    'Select a player for weapons, agents and rounds. Select a column to sort.',
  '指标口径': 'Definitions',
  '交战期只计判胜前的对敌击杀和伤害。死亡包含友伤与自杀。均伤按 GRID 记录，含异常高额伤害，与官方 ADR 不一定相同。持有大狙以开局物品记录为准。':
    'Kills and damage count only against enemies before the round decision. Deaths include friendly fire and suicides. GRID damage includes outliers, so ADR may differ from official stats. Op starts use opening inventories.',
  '装备对位胜率': 'Win rate by matchup',
  '按开局团队装备总价值分档，第 1、13 回合为手枪局。节省 < 7500，轻装 < 15000，混装 < 19000，其余全装。分档不推断购买意图。':
    'Rounds 1 and 13 are pistols. Other rounds use team loadout value: eco < 7,500, light < 15,000, mixed < 19,000, then full. Buy intent is unknown.',
  '纵轴为本队，横轴为对手。点击色块复核样本。': 'Rows show your team, columns show opponents. Select a cell to review rounds.',
  '装备档位胜率': 'Win rate by loadout', '开局武器与胜率': 'Win rate by starting weapon',
  '每种武器在一个回合内最多计一次，优先主武器，无主武器取副武器。同一回合可有多种武器。':
    'Counts each weapon once per round. Uses the sidearm if no primary is known. One round can include several weapons.',
  '阵容胜率': 'Win rate by comp', '选手出场': 'Rounds played', '出场': 'Played',
  '拿下首杀': 'First kills', '大狙持有': 'Op starts', '持有大狙': 'Op starts', '开局持有武器': 'Starting weapons',

  '没有符合条件的可比样本': 'No comparable rounds',
  '反例': 'Exceptions', '对照队': 'Peers', '训练回合': 'Training rounds', '历史样本': 'History',
  '战术模式': 'Tactical patterns', '以回合为单位检验开局规律。点开重复序列也能查看反例。':
    'Review openers round by round. Select a repeated sequence to see exceptions.',
  '空间地图': 'Utility map', '补枪与开局衔接': 'Trades & opening combos', '双人施法顺序': 'Duo cast order',
  '重复开局序列': 'Repeated openers', '开局同伴间距': 'Opening pair spacing',
  '首次使用技能的时间分布': 'First cast timing',
  '分母为该选手使用此英雄的回合，包括未释放的回合。每回合只计第一次交战期使用。':
    'Includes all rounds played on this agent, even without a cast. Only the first live cast per round counts.',
  '使用回合': 'Used', '首次中位数': 'Median first cast', '40 s 以后': '40s+',

  '个百分点': 'pp', '本队': 'Team', '查看样本与反例': 'Review rounds', '未使用': 'No cast', '查看分布': 'View map',
  '适应性与对照': 'Adaptation & benchmarks',
  '先找出明显不同的开局技能，再核对回合和对手。下方的衔接率关注前 10 秒相邻两人施法间隔不超过 3 秒。':
    'Check standout openers against rounds and opponents. Combo rate tracks consecutive casts by different players within 3s of each other in the first 10s.',
  '前 10 秒技能偏好': 'Utility in the first 10s',
  '筛选本队至少 10 回合、对照至少 20 回合且至少两队各有 5 回合的样本。差异至少 15 个百分点，剔除任一对照队后方向不变。按 Wilson 区间排序，最多 4 条。仅供复查。':
    'Requires 10 team rounds and 20 peer rounds, with at least 5 each from two peers. Gap ≥ 15 pp and direction holds when any one peer is removed. Up to four leads for review, ranked by Wilson intervals.',
  '没有满足样本量和差异阈值的独立对照': 'No independent comparison meets both sample and gap thresholds',
  '同图、同版本、同攻防、同英雄出场回合。对照排除直接交手，未控制经济、队友阵容与赛区。点击分布查看施法者所在区域。':
    'Same map, patch, side and agent. Peers exclude head-to-head rounds. Economy, composition and region may differ. Select View map for caster locations.',
  '历史条件估计': 'Historical estimates',
  '以解冻时地图、版本、阵营、装备档为条件，向历史总体平滑 8 个回合。最近一场系列赛单独留出，Brier 为平均平方概率误差。':
    'Uses map, patch, side and starting loadout tier, with 8 rounds of weight on the historical average. The latest series is held out. Brier measures mean squared probability error.',
  '本次留出验证中条件模型误差较小。': 'The model beat the baseline on this holdout.',
  '本次留出验证未超过基线，优先参考历史频率。': 'The model did not beat the baseline. Prefer historical rates.',
  '独立历史不足，无法验证模型。': 'Insufficient independent history for validation.',
  '估计仅适用于最近一次观察条件。': 'Estimates apply only to the latest observed conditions.',
  '输赢之后与近期变化': 'After wins and losses · Recent form',
  '不同版本回合胜率': 'Round win rate by patch', '同条件跨队基准': 'Matched peer benchmarks',
  '对照池来自本地其它队伍，排除直接交手，控制地图、阵营、版本与装备档。展示数值为本队开局衔接率。':
    'Local peers match map, side, patch and loadout tier. Head-to-head rounds are excluded. Values show the selected team’s opening combo rate.',
  '对阵胜率': 'Win rate by opponent', '攻防胜率': 'Win rate by side',
};
