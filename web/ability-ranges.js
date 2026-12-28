// Planning references only. Cast coordinates do not describe impact points.
// See docs/ability-ranges.md for units, provenance and limitations.
import { abilities } from './abilities.js'
import { agentNames, english } from './lexicon.js'

const circle = (radius, zh, en, anchor = 'target') => ({ shape: 'circle', radius, zh, en, anchor })
const line = (length, width, zh, en, anchor = 'forward') => ({ shape: 'line', length, width, zh, en, anchor })
const cone = (radius, angle, zh, en) => ({ shape: 'cone', radius, angle, zh, en, anchor: 'forward' })
const note = (zh, en, zhLabel, enLabel) => ({ shape: 'none', zh, en, zhLabel, enLabel })
const flash = note('看向爆点且视线未被遮挡时受影响。', 'Exposure depends on sightlines and facing.', '视线相关', 'Line of sight')
const weapon = note('按实际瞄准与命中判断。', 'Check aim and individual hits.', '武器命中', 'Weapon hits')
const self = note('效果跟随使用者。', 'The effect follows the caster.', '自身效果', 'Self only')
const unknown = note('缺少可核实的范围数据。', 'No verified dimensions available.', '范围未知', 'Unknown range')

const ranges = {
  astra: {
    C: circle(4.75, '星体周围先吸引，随后使仍在圈内的目标易伤。', 'Pulls toward the star, then makes remaining targets vulnerable.'),
    Q: circle(4.75, '在星体周围延迟震荡。', 'Concusses the area around the star after a delay.'),
    E: circle(4.75, '星体为烟幕中心。回收星体也会短暂遮挡视野。', 'Smoke centers on a star. Recalling it also briefly blocks sight.'),
    X: note('由两个选点确定方向，屏障延伸至地图边界。', 'Two selected points orient a barrier spanning the map.', '全图分割', 'Map-wide wall'),
  },
  breach: {
    C: line(10, 6, '从墙面另一侧沿瞄准方向爆破，宽度取圆柱直径。', 'Blast starts beyond the wall. Width is the cylinder diameter.'),
    Q: flash,
    E: line(56, 8, '从身前约 8 米处开始。蓄力决定长度，图示为最大范围。', 'Starts about 8 m ahead. Charge controls length. Full charge shown.'),
    X: line(32, 18, '从身前约 8 米处开始，沿地面逐段震荡。', 'Starts about 8 m ahead and rolls forward in stages.'),
  },
  brimstone: {
    C: circle(6, '信标为中心，队友进入后获得增益。', 'Allies gain a buff when they enter the beacon zone.'),
    Q: circle(4.5, '以最终落地点为中心，火焰沿地面扩散。', 'Fire spreads along the ground at the final landing point.'),
    E: circle(4.15, '每个选点各形成一团浓烟。', 'One dense smoke cloud per selected point.'),
    X: circle(9, '选点上方形成持续伤害柱，圆圈为水平截面。', 'Horizontal footprint of the strike column at the selected point.'),
  },
  chamber: {
    C: circle(10, '示意陷阱的搜索范围。触发后的减速区更小。', 'Trap search area. The slow zone after activation is smaller.'),
    Q: weapon,
    E: circle(18, '以锚点为中心，范围内可传送回锚点。', 'Recall to the anchor from inside this area.'),
    X: circle(6, '击杀位置生成减速区，圆圈只表示减速效果。', 'Slow zone at the kill location. The shot itself follows aim.'),
  },
  clove: {
    C: note('参与击杀后可强化自身。', 'A takedown enables a personal buff.', '自身增益', 'Self buff'),
    Q: circle(4, '碎片落地后影响视线内的目标。', 'Affects targets in sight of the landed fragment.'),
    E: circle(4, '每个选点各形成一团烟雾。', 'One smoke cloud per selected point.'),
    X: note('在倒下处复活，需满足后续击杀或助攻条件。', 'Revive where you fell and secure a takedown to stay alive.', '原地复活', 'Self revive'),
  },
  cypher: {
    C: line(15, null, '绊线连接两个表面，图示为最大跨度。', 'The wire spans two surfaces. Maximum span shown.', 'center'),
    Q: circle(3.72, '以装置为中心展开柱形遮挡。', 'The device creates a cylindrical vision blocker.'),
    E: note('视野取决于安装位置、镜头朝向与遮挡。', 'Coverage depends on mounting, camera aim and obstructions.', '镜头视野', 'Camera view'),
    X: note('对阵亡敌人施放，揭示存活敌人的位置。', 'Target a fallen opponent to reveal living enemies.', '全图侦查', 'Map-wide reveal'),
  },
  deadlock: {
    C: note('多道屏障从中心向外展开，每道最长约 10 米，遇地形截断。', 'Multiple barriers extend up to 10 m from the center, stopping at terrain.', '多向屏障', 'Radial barriers'),
    Q: line(9, 8, '从墙面装置向外感知声音并触发震荡。', 'Monitors sound and triggers a concuss zone in front of the sensor.'),
    E: circle(6.5, '以手雷落点为中心展开捕网。', 'The net spreads from the grenade landing point.'),
    X: circle(6.5, '仅示意路径终点的捕获区。弹道可反弹，沿途也可捕获。', 'End zone only. The pulse can bounce and catch a target en route.'),
  },
  fade: {
    C: note('可控制方向，发现目标或追踪痕迹后改变路线。', 'Steer the prowler until it locks on to a target or trail.', '移动追踪', 'Mobile tracking'),
    Q: circle(6.58, '落点周围形成束缚区，受视线限制。', 'Tethers targets in sight around the impact point.'),
    E: circle(30, '从诡眼所在处侦查，墙体遮挡视线。', 'Scans from the watcher. Walls block sight.'),
    X: line(40, 20, '沿瞄准方向推进，穿墙标记敌人。', 'The wave moves forward and marks enemies through walls.'),
  },
  gekko: {
    C: circle(6.2, '图示为爆炸外圈，内圈伤害更高。', 'Outer blast area. The inner zone deals more damage.'),
    Q: note('沿途搜索前方敌人，也可前往指定位置安拆爆能器。', 'Tracks enemies ahead or travels to plant or defuse the Spike.', '路径相关', 'Path dependent'),
    E: circle(2.5, '单次等离子爆炸范围，搜索范围另计。', 'One plasma splash at the target. Detection extends farther.'),
    X: circle(5, '以扑击终点为中心，拘束附近目标。', 'Detains targets around the end of the lunge.'),
  },
  harbor: {
    C: circle(6, '落点周围产生近视与减速效果。', 'Nearsight and slow around the impact point.'),
    Q: line(60, null, '水墙可转向或提前停止，按最长直线示意。', 'The wall can curve or stop early. Maximum straight path shown.'),
    E: circle(4.6, '以水球为中心遮挡视野，护盾会被击破。', 'The water orb blocks vision. Its shield can break.'),
    X: line(34, 21, '改版后水墙从身前约 8 米处推进，可提早停止。', 'The reworked wave starts about 8 m ahead and can stop early.'),
  },
  hush: {
    C: note('短暂停留后向锚点移动。', 'Move toward the anchor after a short delay.', '锚点位移', 'Anchor movement'),
    Q: flash,
    E: note('爆点将周围目标拉向中心，碰撞时造成震荡。', 'Pulls nearby targets inward. Collisions cause concuss.', '爆点牵引', 'Pull at impact'),
    X: note('可控制前进方向，在引爆位置使附近目标浮空。', 'Steer the projectile and detonate to lift nearby targets.', '爆点浮空', 'Lift at burst'),
  },
  iso: {
    C: note('屏障向前移动，两种施放模式的行进距离不同。', 'A moving shield travels different distances in its two cast modes.', '移动屏障', 'Moving wall'),
    Q: line(34.875, 6, '弹体沿瞄准方向穿墙，宽度为弹体直径。', 'The projectile pierces walls. Width is its diameter.'),
    E: self,
    X: line(36, 15, '前方区域内优先捕获首个敌方目标。', 'Captures the first enemy in the forward area.'),
  },
  jett: {
    C: circle(3.35, '弹体可转向，以碰撞位置为烟幕中心。', 'Steer the projectile. Smoke forms at impact.'),
    Q: note('向上跃起，俯视图无法表示高度变化。', 'Vertical movement cannot be shown on a flat map.', '垂直位移', 'Vertical movement'),
    E: note('沿移动方向冲刺，受障碍物限制。', 'Dash direction follows movement. Obstacles can stop it.', '定向冲刺', 'Directional dash'),
    X: weapon,
  },
  kayo: {
    C: circle(4, '碎片爆炸外圈，中心伤害更高。', 'Outer blast area. Damage is higher near the center.'),
    Q: flash,
    E: circle(15, '以匕首附着点为中心，压制可穿墙。', 'Suppression reaches through walls from the knife.'),
    X: circle(42.5, '压制脉冲以每次脉冲发出时的位置为中心。', 'Each suppression pulse centers on the current caster position.', 'self'),
  },
  killjoy: {
    C: circle(4.5, '装置激活后在周围持续造成伤害。', 'The activated device deals damage around its location.'),
    Q: circle(5.5, '图示为探测范围。追击后在目标附近爆炸。', 'Detection zone. The bot pursues a target before exploding.'),
    E: note('炮台搜索前方约 100° 视野，实际覆盖受遮挡影响。', 'The turret scans roughly 100° ahead. Terrain blocks sight.', '约 100° 视野', '≈ 100° field of view'),
    X: circle(32.5, '装置启动后延迟拘束圈内敌人，期间可被击破。', 'Detains enemies after a delay if the device survives.'),
  },
  miks: {
    C: circle(5.5, '装置落地后发出震荡或治疗脉冲。', 'The device emits concuss or healing pulses after landing.'),
    Q: note('强化自己和选定队友，也可只对自己施放。', 'Buff yourself and a targeted ally, or cast on yourself alone.', '目标增益', 'Targeted buff'),
    E: circle(4.72, '每个选点各形成一团烟雾。', 'One smoke cloud per selected point.'),
    X: cone(40, 60, '向前方扇形区域发出击退声波。', 'Sends a knockback wave through a forward sector.'),
  },
  neon: {
    C: line(45, 3.5, '示意前方双墙长度和间距。通道内部可通行。', 'Forward length and gap between the walls. The lane is passable.'),
    Q: circle(5, '每次碰撞下方各产生一个震荡区。', 'A concuss zone forms below each impact.'),
    E: self,
    X: weapon,
  },
  omen: {
    C: note('以选定的可站立位置为传送终点。', 'Teleport to the chosen walkable surface.', '定点传送', 'Teleport'),
    Q: line(25, 8.6, '暗影球沿瞄准方向穿墙，按球体直径示意。', 'The orb crosses walls. Width represents its diameter.'),
    E: circle(4.1, '烟雾下沉至可站立表面，截面随高度变化。', 'Smoke settles on walkable terrain. Coverage varies by height.'),
    X: note('选择地图上的传送目标。', 'Select a teleport destination on the map.', '全图选点', 'Map-wide target'),
  },
  phoenix: {
    C: line(21, null, '火墙可弯曲，示意无障碍时的最长直线。', 'The fire wall can curve. Maximum unobstructed straight path shown.'),
    Q: circle(4.5, '火焰在落点周围铺开，受地形限制。', 'Fire spreads over the terrain where the orb lands.'),
    E: flash,
    X: note('结束或被击倒后回到起始标记。', 'Return to the starting mark on expiry or death.', '回到起点', 'Return to start'),
  },
  raze: {
    C: circle(6, '只表示机器人爆炸外圈。追击路径取决于地形与目标。', 'Explosion only. Terrain and target movement affect pursuit.'),
    Q: circle(5, '爆炸外圈。位移方向取决于相对位置。', 'Outer blast radius. Relative position determines knockback.'),
    E: circle(5.5, '只示意主雷爆炸，子雷散落后各自引爆。', 'Initial grenade only. Submunitions scatter and explode separately.'),
    X: circle(7, '火箭命中后的爆炸外圈，边缘伤害较低。', 'Outer blast at impact. Damage falls off toward the edge.'),
  },
  reyna: {
    C: note('只有能看到魔眼的敌人才受近视影响。', 'Only enemies who see the eye are nearsighted.', '视线相关', 'Line of sight'),
    Q: note('消耗灵魂球治疗自身，连接受视线影响。', 'Consume a soul orb to heal. Sightlines affect the tether.', '灵魂球治疗', 'Soul orb heal'),
    E: note('消耗灵魂球短暂进入无敌状态。', 'Consume a soul orb to become briefly intangible.', '自身无敌', 'Self protection'),
    X: self,
  },
  sage: {
    C: line(10.4, 1.5, '四段冰墙的完整占地，部分墙段可能受地形阻挡。', 'Full four-segment footprint. Terrain can block individual segments.', 'center'),
    Q: note('落地后沿地面展开，进入冰面会被减速。', 'Spreads over the ground on landing and slows those who enter.', '地面减速', 'Ground slow'),
    E: note('选择队友或自己进行治疗。', 'Select an ally or yourself to heal.', '单体治疗', 'Single-target heal'),
    X: note('在目标队友倒下的位置复活。', 'Revive one ally where they fell.', '单体复活', 'Single revive'),
  },
  skye: {
    C: circle(18, '治疗视线内的队友，范围随施法者移动。', 'Heals allies in sight as the caster moves.', 'self'),
    Q: circle(3.5, '示意扑击终点的爆炸区，侦查视野另计。', 'Blast at the end of the leap. Scouting vision extends farther.'),
    E: flash,
    X: note('追猎之灵沿可通行路线追踪敌人。', 'Seekers pursue enemies along available paths.', '移动追踪', 'Mobile tracking'),
  },
  sova: {
    C: note('标记取决于无人机的飞行路径、视野和飞镖命中。', 'Tags depend on the flight path, sightlines and dart hits.', '飞行侦查', 'Drone vision'),
    Q: circle(4, '箭矢爆炸外圈，伤害向外衰减。', 'Outer blast radius. Damage falls off toward the edge.'),
    E: circle(30, '从箭矢附着点扫描，只能揭示视线内的敌人。', 'Scans from the impact point and requires line of sight.'),
    X: line(66, 3.52, '沿瞄准方向穿墙，每次射击可调整方向。', 'Each shot pierces walls and can be aimed independently.'),
  },
  tejo: {
    C: circle(16, '从无人机引爆位置发出侦测和压制脉冲。', 'A reveal and suppression pulse originates at drone detonation.'),
    Q: circle(5.25, '单枚手雷的震荡外圈，弹道可反弹。', 'Outer concuss zone of one grenade. The grenade can bounce.'),
    E: circle(4.5, '每个落点单独计算，内圈伤害更高。', 'One area per impact. Damage is higher near the center.'),
    X: line(32, 12, '从指定起点沿选定方向逐段轰击。', 'Strikes successive segments from the selected starting point.'),
  },
  veto: {
    C: circle(30, '以涡流为中心，范围内可传送至涡流。', 'Teleport to the vortex from within this area.'),
    Q: circle(6.58, '装置感知视线内的敌人，并束缚范围内的目标。', 'Detects visible opponents and tethers nearby targets.'),
    E: circle(18, '激活后拦截视线内符合条件的敌方技能。', 'When active, intercepts eligible enemy utility in sight.'),
    X: self,
  },
  viper: {
    C: circle(4.5, '落地后在地面扩散，接触者受到伤害。', 'Spreads across the ground and damages those who enter.'),
    Q: circle(4.5, '以发射器为中心，开启时形成毒云。', 'A toxic cloud surrounds the active emitter.'),
    E: line(60, null, '按最长直线示意。实际烟墙由沿途落下的发射器形成。', 'Maximum length shown. Deployed emitters determine the actual wall.'),
    X: circle(9, '示意最大扩散半径，烟雾沿地形蔓延。', 'Maximum spread. Actual coverage follows terrain.'),
  },
  vyse: {
    C: circle(6.25, '激活后藤蔓铺开，移动时受到伤害。', 'Vines spread on activation and damage moving targets.'),
    Q: line(12, 1, '示意最长墙体。跨度随两端地形变化。', 'Maximum wall size. Actual span depends on the two surfaces.', 'center'),
    E: flash,
    X: circle(28, '从施法位置展开，延迟干扰圈内敌人的主武器。', 'Jams enemy primary weapons after a delay around the cast point.', 'self'),
  },
  waylay: {
    C: circle(6, '落点周围视线内的目标受到阻滞。', 'Hinders targets in sight of the impact point.'),
    Q: note('可连续冲刺，首段可改变高度。', 'Chain dashes. The first can change height.', '连续冲刺', 'Chained dashes'),
    E: note('再次施放后返回预先设置的信标。', 'Reactivate to return to the placed beacon.', '信标返回', 'Beacon return'),
    X: line(36, 13.5, '从身前约 3 米处开始，延迟阻滞区域内的目标。', 'Starts about 3 m ahead and hinders targets after a delay.'),
  },
  yoru: {
    C: note('分身沿路径移动，被击中后朝攻击方向闪光。', 'The decoy moves forward and flashes toward its attacker when hit.', '分身路径', 'Decoy path'),
    Q: flash,
    E: note('传送至锚点，锚点位置随移动和碰撞变化。', 'Teleport to the tether. Movement and collisions change its position.', '锚点传送', 'Tether teleport'),
    X: note('异次元中自由移动，侦查依赖实际行进路线。', 'Scouting depends on the path taken while drifting.', '移动侦查', 'Mobile scouting'),
  },
}

// Additional GRID events have no equivalent in the current four-slot board.
const extras = {
  astra: [
    {zh: '星体', en: 'Stars', spec: note('放置星体后再选择效果，无法仅凭放置事件判断范围。', 'A star can turn into several abilities. Placement alone gives no effect area.', '星体布置', 'Star placement')},
    {zh: '星界形态', en: 'Astral Form', spec: note('进入全图选点界面。', 'Enter the map-wide targeting view.', '全图选点', 'Map-wide target')},
  ],
  gekko: [
    {zh: '球体回收', en: 'Globule', spec: note('回收球体可再次使用对应技能。', 'Reclaim the globule to reuse its ability.', '回收技能', 'Reclaim utility')},
  ],
  harbor: [
    {zh: '瀑流', en: 'Cascade', spec: line(35, 9.75, '旧版水墙向前推进，可提前停止。图示最长路径。', 'Legacy moving wall. Maximum path shown. Can stop early.')},
  ],
}
const token = value => String(value ?? '').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
const agents = new Map(Object.entries(agentNames).map(([id, name]) => [token(name), token(id)]))
const aliases = new Map()
for (const [agent, entries] of Object.entries(abilities)) {
  for (const entry of [...entries, ...(extras[agent] ?? [])]) {
    for (const id of [entry.key, entry.zh, entry.en]) {
      if (id) aliases.set(agent + '/' + token(id), entry)
    }
  }
}
aliases.set('astra/nebuladissipate', aliases.get('astra/e'))

// A GRID id persisted across the Harbor rework. Older Reckoning was a moving pool.
const pool = circle(21.25, '旧版移动水池的搜索范围，仅对探测到的目标逐个震荡。', 'Legacy moving search pool. Each detected enemy triggers a separate strike.')
const ambiguous = note('旧版侦测水池与新版推进水墙的形状不同。', 'The old detection pool and the reworked wave have different shapes.', '版本未知', 'Unknown patch')
function lookup(id, slot, patch) {
  if (id !== 'harbor' || slot !== 'X') return ranges[id]?.[slot] ?? unknown
  const version = /^(\d+)\.(\d+)/.exec(patch)
  if (!version) return ambiguous
  const [, major, minor] = version.map(Number)
  return major < 11 || (major === 11 && minor < 10) ? pool : ranges.harbor.X
}

export function abilityRange(agent, ability, lang = english, patch) {
  const en = lang === true || lang === 'en'
  const id = agents.get(token(agent)) || token(agent)
  const event = token(ability)
  const entry = aliases.get(id + '/' + event)
  // Slots always refer to the current board. Match events resolve by name, never by historic slot.
  const spec = entry?.spec ?? (event === entry?.key?.toLowerCase()
    ? ranges[id][entry.key]
    : lookup(id, entry?.key, patch))
  const {shape, radius = null, width = null, length = null, angle = null, anchor = 'target'} = spec
  let label = en ? spec.enLabel : spec.zhLabel
  if (shape === 'circle') label = en ? `Radius ≈ ${radius} m` : `半径约 ${radius} 米`
  if (shape === 'cone') label = en ? `≈ ${radius} m · ${angle}°` : `约 ${radius} 米 · ${angle}°`
  if (shape === 'line') {
    const size = width ? `${length} × ${width}` : length
    label = en ? `≈ ${size} m` : `约 ${size} 米`
  }
  const name = entry ? (en ? entry.en : entry.zh) : (en ? 'Unknown ability' : '未知技能')
  return {name, label, description: en ? spec.en : spec.zh, shape, radius, width, length, angle, anchor, estimated: shape !== 'none'}
}
