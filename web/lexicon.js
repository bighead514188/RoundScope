// GRID identifiers, with display names checked against Valorant-API zh-CN.
export const agentNames = {
  astra: "星礈", breach: "铁臂", brimstone: "炼狱", chamber: "尚勃勒",
  clove: "暮蝶", cypher: "零", deadlock: "钢锁", fade: "黑梦",
  gekko: "盖可", harbor: "海神", hush: "遐思", iso: "壹决", jett: "捷风",
  "kay/o": "K/O", kayo: "K/O", killjoy: "奇乐", miks: "迷核", neon: "霓虹",
  omen: "幽影", phoenix: "不死鸟", raze: "雷兹", reyna: "芮娜", sage: "贤者",
  skye: "斯凯", sova: "猎枭", tejo: "钛狐", veto: "禁灭", viper: "蝰蛇",
  vyse: "维斯", waylay: "幻棱", yoru: "夜露",
};

export const mapNames = {
  abyss: "幽邃地窟", ascent: "亚海悬城", bind: "源工重镇", breeze: "微风岛屿",
  corrode: "盐海矿镇", fracture: "裂变峡谷", haven: "隐世修所", icebox: "森寒冬港",
  lotus: "莲华古城", pearl: "深海明珠", split: "霓虹町", summit: "天枢云阙",
  sunset: "日落之城",
};

export const weaponNames = {
  classic: "标配", shorty: "短炮", frenzy: "狂怒", ghost: "鬼魅", sheriff: "正义",
  bandit: "追猎", stinger: "蜂刺", spectre: "骇灵", bucky: "雄鹿", judge: "判官",
  bulldog: "獠犬", guardian: "戍卫", phantom: "幻影", vandal: "狂徒", warden: "悍狼",
  marshal: "飞将", outlaw: "莽侠", operator: "冥驹", ares: "战神", odin: "奥丁",
  melee: "近战武器", knife: "近战武器",
};

// Single primary function for display. The event does not prove the effect occurred.
const groups = {
  烟雾: {
    "sky-smoke": "空投烟幕", "dark-cover": "黑瘴", "cyber-cage": "赛博囚笼",
    cloudburst: "瞬云", "poison-cloud": "瘴云", "toxic-screen": "毒幕",
    "viper's-pit": "蝰腹", "nebula-dissipate": "星云", nebula: "星云",
    "cosmic-divide": "宇宙分裂", ruse: "霞染", "high-tide": "狂潮", cove: "海盾",
    cascade: "瀑流",
    "fast-lane": "高速通道", blaze: "火冒三丈", waveform: "声波帷幕",
  },
  侦查: {
    spycam: "战术监控", "neural-theft": "神经取析", "owl-drone": "枭型无人机",
    "recon-bolt": "寻敌箭", "zero-point": "零点嗅探", "stealth-drone": "潜袭爬虫",
    haunt: "诡眼", prowler: "黯兽", "boom-bot": "花车巡游", trailblazer: "辟林之虎",
    seekers: "追猎之灵", wingman: "顽皮搭档",
  },
  陷阱: {
    trapwire: "震慑绊线", alarmbot: "自动哨兵", turret: "哨戒炮台", trademark: "贵宾限行",
    "sonic-sensor": "声感陷阱", shear: "裁断", razorvine: "剃刀藤蔓", chokehold: "裂变残片",
  },
  闪光: {
    "arc-rose": "弧光玫瑰", "flash-drive": "闪存过载", flashpoint: "闪点爆破",
    blindside: "攻其不备", curveball: "闪光曲球", "guiding-light": "引路之隼",
    dizzy: "炫晕光波", flashbulb: "灵光一念",
  },
  伤害: {
    incendiary: "燃烧榴弹", "orbital-strike": "天基光束", "snake-bite": "蛇吻",
    "paint-shells": "彩雷飞溅", showstopper: "晚安焰火", "shock-bolt": "雷击箭",
    "hunter's-fury": "狂猎之怒", "guided-salvo": "精准投放", armageddon: "末日审判",
    nanoswarm: "纳米蜂群", aftershock: "剧震余波", "frag-ment": "碎片溢出",
    headhunter: "金牌猎头", "tour-de-force": "孤高火力", "blade-storm": "飓刃",
    overdrive: "超限暴走", "hot-hands": "火热手感", "mosh-pit": "嗨爆全场",
  },
  位移: {
    rendezvous: "闪转自如", gatecrash: "不请自来", "dimensional-drift": "神鬼不觉",
    "high-gear": "充能疾驰", "blast-pack": "惊喜翻腾", tailwind: "逐风", updraft: "凌空",
    "light-speed": "光速飞跃", lightspeed: "光速飞跃", refract: "溯流回光",
    "from-the-shadows": "离魂", "shrouded-step": "践影", dismiss: "逐散",
    crosscut: "涡流折跃", flow: "身随念动",
  },
  控制: {
    "steel-garden": "铁棘禁园", "relay-bolt": "闪电弹球", meddle: "整蛊",
    "nova-pulse": "新星脉冲", "gravity-well": "重力之阱", "special-delivery": "特快专递",
    seize: "幽爪", nightfall: "夜临", lockdown: "全面封锁", "fault-line": "山崩地陷",
    "rolling-thunder": "惊雷卷地", "null-cmd": "无效命令", saturate: "光棱闪爆",
    "convergent-paths": "时光修罗场", paranoia: "暗魇", gravnet: "重力捕网",
    "barrier-mesh": "阻域屏障", annihilation: "断魂索道", "slow-orb": "薄冰",
    "barrier-orb": "玉城", leer: "睥睨", thrash: "无敌超鲨", reckoning: "怒涛",
    "storm-surge": "乱涌", undercut: "稳态剥离", "kill-contract": "决斗通牒",
    bassquake: "音脉强袭", displacement: "念落星移", suspension: "万念皆空",
  },
  支援: {
    "stim-beacon": "振奋信标", "pick-me-up": "虹吸", "not-dead-yet": "化蝶",
    "healing-orb": "逢春", resurrection: "再起", regrowth: "愈生之息", devour: "噬尽",
    empress: "女皇旨令", "run-it-back": "再火一回", "double-tap": "战斗心流",
    contingency: "绝对屏障", interceptor: "噬源体", evolution: "完全进化",
    "m-pulse": "电音脉冲", harmonize: "共振谐律",
  },
  其他: {
    stars: "星体", "astral-form": "星界形态", fakeout: "出其不意", globule: "球体回收",
  },
};

export const abilityNames = Object.assign({}, ...Object.values(groups));
export const abilityTypes = Object.fromEntries(
  Object.entries(groups).flatMap(([type, names]) => Object.keys(names).map(key => [key, type]))
);

const labels = { ...agentNames, ...mapNames, ...weaponNames, ...abilityNames };
export const english = new URLSearchParams(globalThis.location?.search).get('lang') === 'en'
const exceptions = {'kay/o':'KAY/O', kayo:'KAY/O', 'zero-point':'ZERO/point','flash-drive':'FLASH/drive',
  'null-cmd':'NULL/cmd','frag-ment':'FRAG/ment', 'viper\'s-pit':"Viper's Pit", 'hunter\'s-fury':"Hunter’s Fury"}
export function zh(key) {
  const raw = String(key ?? "").trim();
  if (!raw) return "—";
  const slug = raw.toLowerCase();
  if (!english && Object.hasOwn(labels, slug)) return labels[slug];
  if (english && Object.hasOwn(exceptions, slug)) return exceptions[slug];
  return raw.replace(/[-_]+/g, " ").replace(/\b[a-z]/g, c => c.toUpperCase());
}
