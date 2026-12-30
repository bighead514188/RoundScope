import {zh,abilityTypes,english} from './lexicon.js'
import {icon,safe,num,bar,pct,fixed,ms,avatar,btn,choose,empty,side,buyNames,windows,title,heroes,storyText,zone} from './ui.js'
import {radar} from './radar.js'

export const registry=[]
export function evidence(label,rids,html,cls='',others=[],tip=''){
  if(!rids?.length && !others.some(t=>t[1]?.length))return `<div class="disabled ${cls}">${html}</div>`
  const index=registry.push({label,rids,others})-1
  return btn('evidence',html,cls,index,tip||'查看回合证据')
}
export const more=(text,page)=>btn('tab',text+icon('arrow',15),'more',page)
const heading=(text,caption,action='')=>`<div class="heading"><div><h1>${text}</h1><p>${caption}</p></div>${action}</div>`
const nums=(item)=>`<b class="number">${pct(item.value)}</b> <small>${item.hits??0} / ${item.n}</small>`
const trend=(vs,i)=>{
  const pts=vs.map((v,x)=>v==null?null:[vs.length<2?52:4+x*101/(vs.length-1),42-37*v]).filter(Boolean)
  if(pts.length<2)return ''
  const end=pts.at(-1)
  return `<svg class="spark" viewBox="0 0 110 52" aria-label="近 ${pts.length} 个有样本的地图局，按时间升序" role="img">
    <defs><linearGradient x1="0" x2="0" y1="0" y2="1" id="fill${i}"><stop stop-color="currentColor" stop-opacity=".26"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <path d="M${pts[0][0]} 51 L${pts.join(' L')} L${end[0]} 51 Z" fill="url(#fill${i})"/>
    <path d="M${pts.join(' L')}" stroke="currentColor" stroke-width="1.9" fill="none" stroke-linejoin="round"/>
    <circle fill="currentColor" cx="${end[0]}" cy="${end[1]}" r="3"/></svg>`
}
export function kpis(items,offset=0){
  const glyph=['trophy','cross','bolt','gun','reset','diamond','check','defender','target']
  return `<div class="kpis">${items.map((k,i)=>evidence(k.label,k.rids,`<div class="kpi-name">${icon(glyph[i+offset],16)}${k.label}</div>
      <div class="statval">${k.value==null?'—':fixed(100*k.value)+'<em>%</em>'}</div>
      <span class="fraction">${k.hits} / ${k.n} 回合</span>${trend(k.trend,i)}`,'kpi tone'+i,[['全部样本',k.sample]],k.label+' · 查看样本与分母')).join('')}</div>`
}
export function intelFeed(data){
  const a=data.openings[0], pair=data.intelligence.pairs[0], fk=data.kpis[2]
  const wrap=(symbol,name,phrase,value,sub)=>`<div class="badgeIcon">${symbol}</div><div class="insight-text"><b>${name}</b><span>${phrase}</span></div><div class="insight-stat"><strong>${value}</strong><small>${sub}</small></div>${icon('next',15)}`
  const out=[]
  if(a)out.push(evidence('开局首发 · '+a.name+' / '+zh(a.ability),a.windows[0],
    wrap(avatar(a.agent,38),safe(a.name)+' · '+safe(zh(a.ability)),`${safe(zh(a.agent))} 出场后前 10 秒使用`,pct(a.value),a.windows[0].length+' / '+a.n+' 回合'),'insight'))
  if(pair)out.push(evidence('开局双人接续 · '+pair.label,pair.rids,
    wrap(icon('link',21),safe(pair.label),'开局 10 秒内相邻施法间隔 ≤ 3 秒',pct(pair.value),pair.hits+' / '+pair.n+' 回合'),'insight purple'))
  if(fk.n)out.push(evidence('拿下首杀后获胜',fk.rids,wrap(icon('target',22),'首杀转化','拿到首杀后赢下回合',pct(fk.value),fk.hits+' / '+fk.n+' 回合'),'insight orange',[['首杀样本',fk.sample]]))
  return out.join('')||empty('暂时没有足够的事件')
}
function shortRoster(d){
  return `<div class="miniRoster"><div class="rosterrow small"><span>选手 / 常用英雄</span><span>K/D</span><span>均伤</span><span>首杀</span></div>
    ${d.players.slice(0,5).map(p=>evidence(p.name+' · 出场',p.rids,`<span>${avatar(p.agents[0][0])}${safe(p.name)}</span><b class="${p.kd>=1?'mint':''}">${fixed(p.kd,2)}</b><b>${fixed(p.damage,0)}</b><b>${p.first_kill}</b>`,'rosterrow')).join('')}</div>`
}
export function mapPanel(s,d,large){
  const op=s.layer==='op', view=s.view
  const allSkills=d.skills.filter(([a])=>!s.hero||s.hero===a)
  const agents=[...new Set(d.skills.map(x=>x[0]))]
  const heroSelect=choose('hero',s.hero,[['','全部英雄'],...agents.map(a=>[a,zh(a)])],'英雄')
  const skills=choose('skill',s.ability?s.hero+'|'+s.ability:'',[['','全部技能'],...allSkills.map(([a,k])=>[a+'|'+k,zh(k)+' · '+zh(a)])],'技能')
  const ply=choose('caster',s.caster,[['','全部选手'],...d.players.map(p=>[p.id,p.name])],'选手')
  const tabs=`<div class="seg mini">${[['heat','热力'],['dot','散点']].map(([k,v])=>btn('display',icon(k,15)+v,view===k?'active':'',k)).join('')}</div>`
  const mode=op?'开局大狙持有者位置':view==='dot'?'技能释放散点图':'技能释放热图'
  const t=op?'开局记录到持有 Operator 的选手在指定时刻的位置。可能已经换枪，不能据此认定架枪。':'位置为技能释放者的插值位置，并非技能落点。颜色反映当前视图内的相对密度，点击热点查看回合。'
  const timeOpts=op?s.cat.settings.op_times.map(v=>[String(v),v+' 秒']):Object.entries(windows)
  if(op&&d.spatial.sampled===false)timeOpts.unshift([s.at,s.at+' 秒 · 未采样'])
  return `<section class="box mapbox ${large?'large':''}">${title(mode,'map',`<div class="row">${tabs}${large?'':btn('tab',icon('focus'),'quiet','map','打开技能地图')}</div>`,t)}
    <div class="mapfilters">${op?'':heroSelect+skills}${large?ply:''}${choose(op?'at':'window',op?s.at:s.window,timeOpts,'时间范围')}</div>
    <div class="mapwrap">${radar(s.map,s.cat.maps[s.map])}
      <span class="map-label"><b>${safe(s.map.toUpperCase())}</b>${s.side?side(s.side):'攻防双方'}</span>
      <div id="map-empty"></div>
    </div><div class="mapfoot" id="mapfoot"></div></section>`
}
export function spatialDetails(s){
  const d=s.report.spatial,op=s.layer==='op'
  const detail=`<div class="blocklist">${d.zones.slice(0,7).map((z,i)=>evidence('区域 · '+zone(z.zone),z.rids,
    `<span class="rank">${String(i+1).padStart(2,'0')}</span><div class="grow"><strong>${zone(z.zone)}</strong>${bar(z.n/(d.zones[0].n||1))}</div>
    <span class="region-count"><b>${z.n}</b><small>${pct(z.n/d.located)}</small></span>`,'region')).join('')||empty(d.sampled===false?'该时刻未采样，请选择其他时刻':'当前范围内缺少可定位事件')}</div>`
  const titleText=op?'大狙开局持有者':'高频技能'
  const list=op?s.report.players.filter(p=>p.start_operator&&(!s.caster||p.id===s.caster)).map(p=>evidence(p.name+' · 开局持有大狙',p.op_rids,`${heroes(p.op_agents.map(([agent])=>agent).join('+'))}<span class="grow">${safe(p.name)}</span>${p.start_operator} / ${p.n} 回合${icon('next',14)}`,'abilityrow')).join(''):
    d.abilities.map(a=>evidence(zh(a.agent)+' / '+zh(a.ability),a.rids,`${avatar(a.agent)}<span class="grow">${safe(zh(a.ability))}<small>${abilityTypes[a.ability]||'其他'}</small></span><b>${a.n} 次</b><small>${a.located} 可定位</small>${icon('next',14)}`,'abilityrow')).join('')
  const repeats=d.setups.map(m=>evidence('重复释放 · '+zh(m.ability)+' / '+zone(m.zone),m.rids,
    `${avatar(m.agent,34)}<div class="insight-text"><b>${safe(zh(m.ability))} · ${zone(m.zone)}</b><span>${side(m.side)} · 涉及 ${m.series} 场系列赛</span></div><div class="insight-stat"><strong>${pct(m.value)}</strong><small>${m.hits} / ${m.n} 回合</small></div>${icon('next',14)}`,
    'insight',[['其他区域',m.counter_rids]])).join('')
  const opKpi=s.report.kpis[8],opData=s.report.operators
  const turn=opData.n?evidence('相邻回合单狙换人',opData.after,`<span class="grow">相邻回合换人</span>${nums(opData)}${icon('next',14)}`,'abilityrow',[['换人前',opData.before],['全部可比',opData.sample]]):''
  const owners=opData.owners.map(p=>evidence(p.name+' · '+zh(p.agent)+'开局持狙',p.rids,
    `${avatar(p.agent)}<span class="grow">${safe(p.name)} · ${safe(zh(p.agent))}</span>${nums(p)}${icon('next',14)}`,'abilityrow')).join('')
  return (op?`<section class="box">${title('全队开局持有率','cross')}<div class="blocklist">${evidence(opKpi.label,opKpi.rids,`<span class="grow">${nums(opKpi)} 回合</span>${icon('next',15)}`,'abilityrow',[['全部已知',opKpi.sample]])}${turn}</div><p class="note">换人只比较同图同攻防且都只有一把大狙的相邻回合，不能确认枪支转交。选手和秒数只影响地图与对应分布。</p></section>
    <section class="box">${title('全队持狙人次占比','users','','分母为开局所有大狙持有人次，同回合两人各记一次。按选手和英雄组合统计。')}<div class="blocklist">${owners||empty('没有持有记录')}</div></section>`:
    `<section class="box">${title('重复释放区域','radar','','按攻防与英雄技能分组，统计有分区的使用回合，优先展示可布置技能。至少 3 个回合。重复释放按回合去重。')}
     <div class="blocklist">${repeats||empty('暂无重复出现 3 个回合的分区')}</div><p class="note">按能划分区域的使用回合去重。位置指施法者所在区域，技能落点未知。</p></section>`)
  +`<section class="box">${title('区域分布','pin','','按最近地图点位归属，超过 18 米计入未分区。以可定位事件为分母，展示频次最高的七个区域。')}${detail}</section>
  <section class="box">${title(titleText,op?'cross':'bolt')}<div class="blocklist abilitylist">${list||empty('筛选条件下没有相关记录')}</div></section>`
}
export function mapFoot(s){
  let d=s.report.spatial,op=s.layer==='op'
  if(d.sampled===false)return '<span>该时刻未采样，请选择其他时刻</span>'
  const text=op?'个持有者快照':'次释放'
  const cohort=!op&&s.window==='early_full'?'<small>仅统计时长达到 10 秒的回合</small>':''
  return `<span class="row"><i class="beacon"></i><b>${num(d.events.length)}</b> ${text} <i class="sep"></i> 可定位 ${num(d.located)} </span>${cohort}${evidence('地图事件 · 涉及回合',d.rids,`涉及 ${d.rids.length} / ${d.eligible} 回合${icon('next',14)}`,'more')}`
}
export function overview(s,d){
  return kpis(d.kpis.slice(0,4))+`<div class="split overview">
    ${mapPanel(s,d,false)}<aside>
      <section class="box insightbox">${title('战术洞察','radar',more('战术分析','brain'))}<div class="insights">${intelFeed(d)}</div></section>
      <section class="box">${title('选手表现','users',more('完整数据','users'),'按出场回合及击杀排序，展示前五位。均伤为 GRID 记录的交战期每回合对敌伤害。')}${shortRoster(d)}</section>
    </aside></div>
    <section class="box below">${title('最近地图局','list',more('回合档案','replay'))}${games(d.rounds,4)}</section>`
}
export function mapView(s,d){
  const layer=`<div class="seg">${btn('layer',icon('bolt')+'技能释放',s.layer==='op'?'':'active','utility')}${btn('layer',icon('cross')+'大狙持有者',s.layer==='op'?'active':'','op')}</div>`
  return heading('技能与空间',s.layer==='op'?'追踪开局持有 Operator 的选手。后续位置不代表此时仍在持枪。':'点击地图热点查看回合。颜色按当前视图的释放密度归一化，位置表示施法者所在处。',layer)
  +`<div class="split explore">${mapPanel(s,d,true)}<aside id="spatial-details">${spatialDetails(s)}</aside></div>`
}
export function games(rows,limit=Infinity){
  const items=new Map()
  for(const r of rows){
    if(!items.has(r.game_id))items.set(r.game_id,[])
    items.get(r.game_id).unshift(r)
  }
  return `<div class="games">${[...items.values()].slice(0,limit).map(rr=>{
    const a=rr[0],won=rr.filter(r=>r.won).length
    return `<div class="game"><div class="match"><b>vs. ${safe(a.opponent_name)}</b><small>${a.live_start.slice(0,10)} · ${a.patch}</small></div>
      <div class="game-score"><b>${won}</b><span> / ${rr.length} 胜</span></div>
      <div class="chips">${rr.map(r=>btn('round',r.round_no,r.won?'won':'lost',r.rid,`R${r.round_no} · ${side(r.side)} · ${r.won?'胜':'负'} · ${buyNames[r.buy]}`)).join('')}</div>
      ${evidence(a.team_name+' vs. '+a.opponent_name,rr.map(r=>r.rid),'查看'+icon('next',14),'more')}</div>`
  }).join('')||empty()}</div>`
}
function splitList(items,kind=''){
  return `<div class="blocklist">${items.map(g=>{
    const label=kind==='comp'?heroes(g.key):kind==='buy'?buyNames[g.key]:kind==='weapon'?safe(zh(g.key)):kind==='side'?side(g.key):safe(g.key)
    return evidence('胜负 · '+(kind==='comp'?'阵容':kind==='buy'?buyNames[g.key]:g.key),g.rids,
      `<div class="grow"><strong>${label}</strong><small>${g.n} 回合${g.loadout!=null?' · 平均装备 '+num(g.loadout):''}</small></div>
      <div class="track">${bar(g.value)}</div><b class="number">${pct(g.value)}</b>${icon('next',15)}`,'splititem')}).join('')||empty()}</div>`
}
function matchMatrix(d){
  let levels=Object.keys(buyNames).filter(k=>k!=='unknown'||d.some(g=>g.buy===k||g.opp===k))
  return `<div class="matrix" style="--levels:${levels.length}"><small>我方 ↓ 对手 →</small>${levels.map(k=>`<span>${buyNames[k]}</span>`).join('')}
   ${levels.map(key=>`<span>${buyNames[key]}</span>`+levels.map(opp=>{
    const cell=d.find(g=>g.buy===key&&g.opp===opp)
    return cell?evidence(buyNames[key]+' vs '+buyNames[opp],cell.rids,`<i style="background:${cell.value>=.5?'#3ef5c6':'#ff657b'};opacity:${.06+Math.abs(cell.value-.5)*.4}"></i><b>${pct(cell.value,0)}</b><small>${cell.n} 局</small>`,'cell'):'<span class="cell dim">—</span>'
  }).join('')).join('')}</div>`
}
export function roster(s,d){
  const sort=s.sort||'n'
  const columns={n:'回合',kills:'击杀',deaths:'死亡',assists:'助攻',kd:'K/D',damage:'回合均伤',first_kill:'首杀',first_death:'首死',start_operator:'大狙',planted:'下包',defused:'拆包'}
  return heading('选手与经济','点击选手查看武器、英雄和参战回合，点击列名切换排序。',btn('hint',icon('info',15)+'指标口径','btn','交战期只计判胜前的对敌击杀和伤害。死亡包含友伤与自杀。均伤按 GRID 记录，含异常高额伤害，与官方 ADR 不一定相同。持有大狙以开局物品记录为准。'))+
    `<section class="box tablebox"><table><thead><tr><th>选手</th><th>常用英雄</th>${Object.entries(columns).map(([k,v])=>`<th>${btn('sort',v+(k===sort?s.asc?' ↑':' ↓':''),k===sort?'mint':'',k)}</th>`).join('')}</tr></thead>
    <tbody>${[...d.players].sort((a,b)=>((b[sort]??-1)-(a[sort]??-1))*(s.asc?-1:1)).map(p=>`<tr data-act="player" data-v="${safe(p.id)}"><td>${btn('player',avatar(p.agents[0][0],35)+safe(p.name),'row',p.id)}</td><td>${heroes(p.agents.map(a=>a[0]).slice(0,3).join('+'))}</td>
    ${Object.keys(columns).map(k=>`<td class="${k==='kd'&&p.kd>=1?'mint':''}">${k==='kd'?fixed(p.kd,2):k==='damage'?fixed(p.damage):num(p[k])}</td>`).join('')}</tr>`).join('')}</tbody></table></section>
    <div class="below">${kpis(d.kpis.slice(4,8),4)}</div>
    <div class="twocol"><section class="box">${title('装备对位胜率','overview','','按开局团队装备总价值分档，第 1、13 回合为手枪局。节省 < 7500，轻装 < 15000，混装 < 19000，其余全装。分档不推断购买意图。')}${matchMatrix(d.economy.matrix)}<p class="note">纵轴为本队，横轴为对手。点击色块复核样本。</p></section>
    <section class="box">${title('装备档位胜率','bars')}${splitList(d.economy.buys,'buy')}</section>
    <section class="box">${title('开局武器与胜率','gun','','每种武器在一个回合内最多计一次，优先主武器，无主武器取副武器。同一回合可有多种武器。')}${splitList(d.economy.weapons,'weapon')}</section>
    <section class="box">${title('阵容胜率','users')}${splitList(d.economy.comps,'comp')}</section></div>`
}
export function playerInfo(p,showProfile=true){
  return `<div class="playerinfo">${avatar(p.agents[0][0],74)}<div><h2>${safe(p.name)}</h2><p>${p.n} 回合 · K/D ${fixed(p.kd,2)} · 交战均伤 ${fixed(p.damage)}</p></div></div>
    <div class="row">${showProfile?btn('profile',icon('profiles',16)+'选手画像','btn solid',p.id):''}${evidence('选手出场',p.rids,'出场 '+p.n,'btn') }${evidence('拿下首杀',p.fk_rids,'首杀 '+p.first_kill,'btn')}${evidence('大狙持有',p.op_rids,'持有大狙 '+p.start_operator,'btn')}</div>
    ${[['常用英雄',p.agents],['开局持有武器',p.weapons]].map(([name,items],i)=>`<h3>${name}</h3>${i?'<p class="note">主副武器分别计数，同一回合可以同时持有两种武器。</p>':''}${items.map(([k,n])=>`<div class="abilityrow">${!i?avatar(k):icon('gun')}<span class="grow">${safe(zh(k))}</span><div class="track">${bar(n/p.n)}</div>${n} 回合</div>`).join('')}`).join('')}`
}
export function cards(list){
  if(!list.length)return empty('没有符合条件的可比样本')
  return `<div class="cards">${list.map(item=>{
    const isLoss=item.label.includes('Brier')
    const links=[['反例', item.counter_rids],['对照队',item.peer_rids],['训练回合',item.train_rids],['历史样本',item.prior_rids]].filter(([,ids])=>ids?.length)
    return evidence(storyText(item.label),item.rids,`<div class="line"><strong>${storyText(item.label)}</strong>
      <span>${item.hits!=null?item.hits+' / ':''}${item.n} <b class="number">${isLoss?fixed(item.value,3):pct(item.value)}</b>${icon('next',14)}</span></div>
      ${!isLoss&&item.value!=null?bar(item.value):''}<small>${storyText(item.detail)}</small>`,'analysis-card',links)
  }).join('')}</div>`
}
export function tactics(s,d){
  const a=d.intelligence
  const list=(text,ico,items)=>`<section class="box">${title(text,ico)}${cards(items)}</section>`
  const q=new URLSearchParams({team:s.team,map:s.map,side:s.side||'attacker',view:'exposure'})
  if(english)q.set('lang','en')
  for(const k of ['composition','patch'])if(s[k])q.set(k,s[k])
  if(s.against)q.set('opponent',s.against)
  const self=`<a class="btn self-link" href="/prep.html?${safe(q)}">${icon('cross',16)}${english?'Self-scout':'己方暴露检测'}</a>`
  return heading('战术模式','以回合为单位检验开局规律。点开重复序列也能查看反例。',
    `<div class="row">${self}${btn('tab',icon('map',16)+'空间地图','btn','map')}</div>`)+
    `<div class="twocol first"><aside>${list('补枪与开局衔接','target',a.metrics)}${list('双人施法顺序','link',a.pairs)}</aside>
    <aside>${list('重复开局序列','brain',a.sequences)}${list('开局同伴间距','users',a.spacing)}</aside></div>
    <section class="box below">${title('首次使用技能的时间分布','time','','分母为该选手使用此英雄的回合，包括未释放的回合。每回合只计第一次交战期使用。')}
    <div class="tablebox"><table><thead><tr><th>选手 / 技能</th><th>出场</th><th>使用回合</th><th>首次中位数</th><th>0–10 s</th><th>10–20 s</th><th>20–40 s</th><th>40 s 以后</th></tr></thead><tbody>
    ${d.openings.map(p=>`<tr><td><span class="row">${avatar(p.agent)}${safe(p.name)} · ${safe(zh(p.ability))}</span></td><td>${p.n}</td><td>${p.hits}</td><td>${fixed(p.median/1000)} s</td>
    ${p.windows.map(ids=>`<td>${evidence(zh(p.ability),ids,pct(ids.length/p.n),'time-cell')}</td>`).join('')}</tr>`).join('')}</tbody></table></div></section>`
}
export function followUp(x){
  const place=x.lead_zone?`其中 ${x.zone_hits}/${x.zone_n} 个已分区回合从${zone(x.lead_zone)}附近释放。`:''
  return `本队 ${x.series} 场系列赛。${x.median_ms!=null?'命中回合首次释放中位时间 '+fixed(x.median_ms/1000)+' 秒。':''}${place}`
}
export function compare(s,d){
  const a=d.intelligence
  const preference=a.tendencies.map((x,i)=>{
    const skill=safe(zh(x.agent)+' · '+zh(x.ability))
    const stat=(label,v,n,hits,accent)=>`<div class="line"><small>${label}</small>${bar(v,accent)}<small>${hits} / ${n}</small><b>${pct(v)}</b></div>`
    return `<article class="preference"><div class="line"><span class="row">${avatar(x.agent,38)}<span><strong>${skill}</strong><small>${side(x.side)} · ${safe(x.patch)} 版本</small></span></span>
      <b class="${x.delta_pp>0?'mint':'red'}">${x.delta_pp>0?'+':''}${fixed(x.delta_pp)} 个百分点</b></div>
      ${stat('本队',x.value,x.n,x.hits,'var(--mint)')}${stat('其他 '+x.peer_teams+' 队',x.peer_value,x.peer_n,x.peer_hits,'#889dbe')}
      <p>${followUp(x)}</p>
      <div class="line">${evidence(zh(x.agent)+' · '+zh(x.ability)+' · '+side(x.side)+' '+x.patch,x.rids,'查看样本与反例'+icon('next',14),'more',[['未使用',x.counter_rids],['对照队',x.peer_rids]])}
        ${btn('locate',icon('map',15)+'查看分布','more',i)}</div></article>`
  }).join('')
  return heading('适应性与对照','先找出明显不同的开局技能，再核对回合和对手。下方的衔接率关注前 10 秒相邻两人施法间隔不超过 3 秒。')+
  `<section class="box">${title('前 10 秒技能偏好','bolt','','筛选本队至少 10 回合、对照至少 20 回合且至少两队各有 5 回合的样本。差异至少 15 个百分点，剔除任一对照队后方向不变。按 Wilson 区间排序，最多 4 条。仅供复查。')}
    ${preference?`<div class="preferences">${preference}</div>`:empty('没有满足样本量和差异阈值的独立对照')}
    <p class="note">同图、同版本、同攻防、同英雄出场回合。对照排除直接交手，未控制经济、队友阵容与赛区。点击分布查看施法者所在区域。</p></section>
  <div class="twocol"><aside>
    <section class="box">${title('历史条件估计','pulse','','以解冻时地图、版本、阵营、装备档为条件，向历史总体平滑 8 个回合。最近一场系列赛单独留出，Brier 为平均平方概率误差。')}${cards(a.prediction)}
    <p class="note">${a.prediction.length>2?(a.prediction[1].value<a.prediction[2].value?'本次留出验证中条件模型误差较小。':'本次留出验证未超过基线，优先参考历史频率。'):'独立历史不足，无法验证模型。'} 估计仅适用于最近一次观察条件。</p></section>
    <section class="box">${title('输赢之后与近期变化','chart')}${cards(a.adaptation)}</section>
    <section class="box">${title('不同版本回合胜率','bars')}${splitList(d.patches)}</section>
    </aside><aside><section class="box">${title('同条件跨队基准','all','','对照池来自本地其它队伍，排除直接交手，控制地图、阵营、版本与装备档。展示数值为本队开局衔接率。')}${cards(a.benchmarks)}</section>
    <section class="box">${title('对阵胜率','attacker')}${splitList(d.opponents)}</section>
    <section class="box">${title('攻防胜率','defender')}${splitList(d.economy.sides,'side')}</section></aside></div>`
}
