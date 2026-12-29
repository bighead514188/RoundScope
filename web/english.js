// English mode renders labels and hints only. Never modify data attributes, selectors, or coach notes.
import * as views from './en-views.js'
import * as model from './en-model.js'
import * as replay from './en-replay.js'

const terms={
  ...views.terms,...replay.terms,...model.terms,
  '战术总览':'Overview','技能地图':'Utility','选手与经济':'Players','战术模式':'Patterns','对照分析':'Compare','回合档案':'Rounds',
  '请求失败，请重试':'Request failed. Try again.','回到首页':'Home','数据中心':'Data','帮助与分析口径':'Help & definitions',
  '导出简报':'Export','分析战队':'Team','地图':'Map','全部':'All','进攻':'Attack','防守':'Defense',
  '全部对手':'All opponents','对手':'Opponent','筛选':'Filter','重置筛选':'Reset filters',
  '版本':'Patch','对阵':'vs.','系列赛':'Series','持有':'Holding','赛事数据':'match data',
  '统计口径与来源':'Definitions & credits','附近释放与位置':'Nearby events','此范围暂无可定位事件':'No locations for these filters',
  '当前条件没有匹配回合':'No matching rounds','试试移除版本、对手或装备限制。':'Try clearing the patch, opponent or weapon filter.',
  '清除筛选':'Clear filters','回到默认视图':'Return to overview','返回':'Back','关闭':'Close',
  '比赛版本':'Patch','全部版本':'All patches','开局装备':'Loadout','全部装备档':'All loadouts','开局持有':'Weapon',
  '全队任意主副武器':'Any primary or sidearm','本队阵容':'Lineup','全部阵容':'All lineups','全部系列赛':'All series','筛选样本':'Filter rounds',
  '重置全部':'Reset','应用筛选':'Apply','暂无回合':'No rounds','相关回合':'Rounds','按时间倒序':'Newest first',
  '比分为回合开始前比分':'Score before each round','点击跳至附近事件':'Select a round to jump to the event',
  '回合复盘':'Round review','载入回合时间切片…':'Loading timeline…',
  '此范围内暂无收藏，在回合复盘中添加。':'No bookmarks here. Save a round from the replay.',
  '点击回合编号复盘并记笔记。青色为胜，珊瑚色为负。':'Select a round to replay it or add notes. Teal marks wins, coral marks losses.',
  '全部结果':'All results','获胜':'Wins','失利':'Losses','我的收藏':'My bookmarks','回合结果':'Result','对手 / 日期 / R12 / 笔记':'Opponent / R12 / Notes',
  '查找回合':'Search rounds','收藏回合':'Bookmark round','匹配回合':'Matching rounds','赛事快照':'match snapshot','战队':'Teams',
  '选手切片':'Player snapshots','技能事件':'Ability events','地图局':'Maps','会话校验':'Feed validation','段隔离':'excluded',
  '分段':'Feed','事件':'Events','时间倒退':'Clock regressions','状态':'Status','事件回滚':'Rollback',
  '边界异常':'Invalid feed or boundaries','通过':'Accepted',
  '分析口径与使用说明':'Scouting guide','选择研究对象':'Choose a team','解读地图':'Read the map','回合证据':'Review the evidence','使用范围':'Use & credits',
  '当前战队即分析主体。切换战队和地图后可选攻防、对手、版本、装备档、阵容和系列赛。点击指标查看证据回合。图中的趋势线对应近期最多 12 个有相关样本的地图局。':
    'Pick a team and map, then narrow by side, opponent, patch, loadout, weapon, lineup or series. Select a metric to see its rounds. Sparklines cover up to 12 recent maps.',
  '热图是施法者释放位置密度，无法直接确定技能落点。区域取 18 米内最近地图标注，跨墙和高低差可能造成偏差。开局从屏障落下计时。时间窗左闭右开，分母为进入该时段的匹配出场回合，缺少坐标的事件也参与次数统计。':
    'Heat indicates where the caster stood. The landing spot is unknown. Zones use the nearest callout within 18 m and may cross walls or floors. Time starts at barrier drop. Each window includes its start and excludes its end. Counts include casts without reliable coordinates.',
  '首杀率以发生敌我击杀的回合为分母。开局持有武器不等于购买。有效位置来自片首可用的最近坐标，重复坐标不会重置时间。复盘中 ≈ 表示参考前后观测推算的站位，可关闭。估算不参与统计。死亡或缺乏可靠依据时隐藏。':
    'First kill rate uses rounds with an enemy kill. Opening inventory cannot confirm a purchase. Snapshots use the last changed coordinates available at frame start. In replays, ≈ marks optional estimates between observations. Estimates are excluded from statistics. Dead players and unreliable positions are hidden.',
  "仅用于 Sky's The Limit 赛事项目与授权评审。比赛数据 © GRID eSports GmbH、Riot Games, Inc.。补充及索引 © Cloud9 Esports, Inc.。地图与英雄素材来自 Valorant-API，队标用于标识参赛队伍。":
    "For the Sky’s The Limit project and authorized judging only. Match data © GRID eSports GmbH and Riot Games, Inc. Supplements and indexes © Cloud9 Esports, Inc. Maps and agent icons via Valorant-API. Team logos identify the teams.",
  '当前没有可导出的样本':'No rounds to export','观察与复核':'Scouting notes','备战建议':'Practice idea',
  '选手记录':'Players','回看索引':'Review queue','命中样本':'Cast in first 10s','未使用样本':'No cast in first 10s','已收藏回合':'Bookmarks',
  '仅含当前筛选范围':'Current filters only','历史样本只代表所选范围。数据源 GRID / Cloud9 · 仅限授权使用。':'Historical sample, filtered as shown. GRID / Cloud9 · Authorized use only.',
  '赛前简报':'Scouting report','打印 / PDF':'Print / PDF','下载文本':'Save text','复制视图链接':'Copy view link',
  '选手画像':'Player profile','指标说明':'Definition','链接已复制':'Link copied','请复制地址栏链接':'Copy the URL from your address bar',
  '比赛索引载入失败，请检查服务。':'Could not load the match catalog. Check the server.','重新载入':'Reload',
  '烟雾':'Smoke','侦查':'Recon','陷阱':'Trap','闪光':'Flash','伤害':'Damage','位移':'Movement','控制':'Control','支援':'Support',
  '场系列赛':'series','个地图局':'maps','个回合':'rounds','回合':'rounds','已收藏':'Saved','个出场回合':'rounds played',
}
const rules=[
  [/切片间隔 (\d+) ms，坐标有效期 (\d+) ms。技能事件中 ([\d,]+) 次具备通过筛选的插值坐标。当前数据仅覆盖所选赛事。/g,
    'Snapshots every $1 ms. Positions expire after $2 ms. $3 casts have validated interpolated positions. Coverage is limited to the selected events.'],
  [/前 10 秒使用(.+?)的比例为 ([\d.]+%)（(\d+\/\d+)），独立对照 (\d+) 队为 ([\d.]+%)（(\d+\/\d+)）。未控制经济和阵容，建议同时复查未使用回合。/g,
    ' used $1 within 10s in $2 of rounds ($3). Across $4 independent peers the rate was $5 ($6). Check exceptions and differences in economy and lineup.'],
  [/^(.+?) 使用(.+?)时，在 (\d+) 个出场回合中有 (\d+) 个回合在前 10 秒交出(.+?)。/g,
    '$1 on $2 used $5 within 10s in $4 of $3 rounds.'],
  [/ 在 (\d+\/\d+) 个同场回合出现开局相邻施法，间隔不超过 3 秒。/g,' cast within 3s of each other in $1 rounds played together.'],
  [/ 至 /g,' to '],[/^胜$/g,'W'],[/^负$/g,'L'],[/^胜 · /g,'Win · '],[/^负 · /g,'Loss · '],
  [/^(\d+) 回合$/g,'$1 rounds'],[/^回合$/g,'Rounds'],
  ...(model.rules||[]),...(views.rules||[]),...(replay.rules||[])
]
const pattern=new RegExp(Object.keys(terms).sort((a,b)=>b.length-a.length).map(t=>t.replace(/[.*+?^$()|[\]\\]/g,'\\$&')).join('|'),'g')
function translate(value){
  if(!/[\u3400-\u9fff]/.test(value))return value
  for(const [match,replace] of rules)value=value.replace(match,replace)
  return value.replace(pattern,phrase=>terms[phrase])
}
function visit(node){
  if(node.nodeType===3){
    const text=node.data==='收藏回合'&&node.parentElement?.tagName==='H2'?'Bookmarked rounds':translate(node.data)
    if(text!==node.data)node.data=text
  }else if(node.nodeType===1){
    if(node.matches('script,style,.locale,.memo,.ico,#coach'))return
    for(const key of ['aria-label','alt','title','placeholder']){
      const text=node.getAttribute(key)
      if(text)node.setAttribute(key,translate(text))
    }
    for(const child of node.childNodes)visit(child)
  }
}
document.documentElement.lang='en'
document.title='RoundScope · VALORANT Tactical Scouting'
visit(document.body)
new MutationObserver(records=>{
  for(const {addedNodes,target} of records){
    if(target.nodeType===1&&target.closest('.memo,.locale,#coach'))continue
    for(const child of addedNodes)visit(child)
  }
}).observe(document.body,{childList:true,subtree:true})
