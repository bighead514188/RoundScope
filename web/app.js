import {$,icon,safe,side,pct,num,buyNames,logo,btn,choose,empty,ms,zone,eventTime,filterLabels} from './ui.js'
import {zh,english} from './lexicon.js'
import {overview,mapView,compare,tactics,roster,spatialDetails,mapFoot,registry,playerInfo,games,followUp} from './views.js'
import {readMark,editor,saveMark} from './notes.js'
import {zoomable,plot} from './radar.js'
import {reviewMarkup,activate,playAction,stop,snapshotPlan} from './replay.js'
import {mountCoach} from './coach.js'
import {glyph} from './board-icons.js'
import {profiles,revealPlayer,profileAxis} from './profiles.js'
import {comparison} from './profile-compare.js'
import {advanced,comparisonScope,writeComparison,reportParams,sameScope} from './report-scope.js'

const tabs={overview:'战术总览',map:'技能地图',profiles:english?'Profiles':'能力画像',users:'选手与经济',brain:'战术模式',chart:'对照分析',replay:'回合档案'}
const mapDefaults={hero:'',caster:'',ability:'',window:'opening',layer:'utility',at:'0',view:'heat'}
const defaults={team:'79',map:'lotus',side:'',page:'overview',...mapDefaults,...advanced}
const s={...defaults,sort:'n',asc:false,player:'',face:'card'}
const dialog=$('panel')
let request=0,replayId=0,timeout,stack=[],evIndex,archiveMode='',archiveQ=''
let rowsById=new Map()
let coach
function endReplay(){
  coach?.dispose()
  coach=null
  stop()
}
const currentTeam=(scope=s)=>s.cat.teams.find(t=>t.id===scope.team)
const currentMap=(scope=s)=>currentTeam(scope).maps.find(m=>m.id===scope.map)
const filterScope=slot=>slot==='b'?s.right:s
const allOptions=(label,pairs)=>[['',label],...new Map(pairs)]
const resetMap=()=>Object.assign(s,mapDefaults)
const archiveState=()=>s.page==='replay'?{mode:archiveMode,query:archiveQ}:null
// Keep private searches out of shared links. Each history entry owns its filters.
function rememberArchive(){
  history.replaceState(archiveState(),'')
}
function restoreArchive(){
  const saved=s.page==='replay'?history.state:null
  archiveMode=['win','loss','saved'].includes(saved?.mode)?saved.mode:''
  archiveQ=typeof saved?.query==='string'?saved.query:''
}
function notify(text){
  clearTimeout(timeout)
  $('alert').hidden=false;$('alert').textContent=text
  timeout=setTimeout(()=>$('alert').hidden=true,3700)
}
async function api(path,params={},signal){
  const resp=await fetch('/api/'+path+'?'+new URLSearchParams(params),{signal})
  if(!resp.ok)throw new Error((await resp.json()).error||'请求失败，请重试')
  return resp.json()
}
function stateUrl(){
  const q=new URLSearchParams()
  if(english)q.set('lang','en')
  for(const k of Object.keys(defaults))if(s[k]&&s[k]!==defaults[k])q.set(k,s[k])
  if(s.page==='profiles'){
    if(s.subject==='team')q.set('subject','team')
    else if(s.player)q.set('player',s.player)
    if(s.face==='radar')q.set('face','radar')
    if(s.axis!=='kpr')q.set('axis',s.axis)
    if(s.compare){
      writeComparison(q,s.right,s.subject)
      if(s.face==='radar'&&s.overlay)q.set('overlay','1')
    }
  }
  return location.pathname+(q.size?'?'+q:'')
}
function restore(){
  const query=new URLSearchParams(location.search)
  for(const k of Object.keys(defaults))s[k]=query.get(k)||defaults[k]
  if(!Object.hasOwn(tabs,s.page))s.page='overview'
  s.player=s.page==='profiles'?query.get('player')||'':''
  s.face=s.page==='profiles'&&query.get('face')==='radar'?'radar':'card'
  s.subject=s.page==='profiles'&&query.get('subject')==='team'?'team':'player'
  s.axis=profileAxis(s.page==='profiles'?query.get('axis'):null)
  s.compare=s.page==='profiles'&&query.get('compare')==='1'
  s.overlay=s.compare&&s.face==='radar'&&query.get('overlay')==='1'
  if(!currentTeam())s.team=s.cat.teams[0].id
  if(!currentMap())s.map=currentTeam().maps[0].id
  if(!['','defender','attacker'].includes(s.side))s.side=''
  s.right=s.compare?comparisonScope(s,query):null
  if(s.page!=='map'){s.layer='utility';s.caster=''}
  if(!['heat','dot'].includes(s.view))s.view='heat'
  restoreArchive()
}
function params(){
  return Object.fromEntries(Object.keys(defaults).filter(k=>s[k]&&k!=='page'&&k!=='view').map(k=>[k,s[k]]))
}
function header(){
  const d=s.report
  const prep=new URLSearchParams({map:s.map,patch:s.patch})
  if(english)prep.set('lang','en')
  if(s.against)prep.set('opponent',s.against)
  const own=!!s.against||['79','3429'].includes(s.team)
  prep.set(own?'team':'opponent',s.team)
  if(s.side)prep.set('side',own?s.side:s.side==='attacker'?'defender':'attacker')
  $('top').innerHTML=`<div class="top-inner">${btn('home','<img src="/mark.svg" alt=""><span>ROUND<em>SCOPE</em></span>','brand','','回到首页')}
    <nav><a class="prep-link" href="/prep.html?${safe(prep)}">${english?'Match prep':'赛前情报'}</a>${Object.keys(tabs).map(k=>btn('tab',icon(k,17)+tabs[k],s.page===k?'current':'',k)).join('')}</nav>
    ${btn('board',glyph('board',17)+(english?'Board':'战术板'),'open-board')}
    <div class="actions">${btn('data','<i class="beacon"></i><span>数据中心</span>'+icon('data',17),'data','','数据中心')}
    ${btn('language',english?'中文':'EN','locale','',english?'切换为中文':'English')}${btn('help',icon('help',19),'quiet','','帮助与分析口径')}${btn('export',icon('export',16)+'<span>导出简报</span>','btn solid','','导出简报')}</div></div>`
  $('scope').hidden=s.compare
  if(s.compare)$('scope').replaceChildren()
  else scopeBar(d)
  $('footer').innerHTML=`<span>ROUNDSCOPE <em>1.7</em>　 /　GRID 赛事数据 · ${s.cat.stats.series} 场系列赛</span>${btn('help','统计口径与来源 '+icon('info',14),'quiet')}`
  document.querySelector('[data-act="export"]').disabled=!d?.n
}
function scopeBar(d){
  const t=currentTeam(),g=currentMap(),n=d?.n??'…'
  const labels=filterLabels(s,g),count=labels.length
  $('scope').innerHTML=`<div class="scope-main"><div class="scope-id">
    <div class="picker teampick">${logo(t)}<div><b>${safe(t.name)} ${icon('down',17)}</b><small>${d?.games??'…'} 个地图局<span>·</span>${n} 个回合</small></div>
      ${choose('team',t.id,s.cat.teams.map(m=>[m.id,m.name+' · '+m.n+' 回合']),'分析战队')}</div>
    <i class="divider"></i>
    <div class="picker mappick"><div class="terrain" style="background-image:url('/art/banners/${safe(s.map)}.png')"></div><div><b>${safe(zh(s.map))} ${icon('down',15)}</b><small>${safe(s.map.toUpperCase())}</small></div>
      ${choose('map',s.map,t.maps.map(m=>[m.id,zh(m.id)+' · '+m.n+' 回合']),'地图')}</div></div>
    <div class="filters"><div class="seg side">${[['','全部'],['attacker','进攻'],['defender','防守']].map(([k,v])=>btn('side',(k?icon(k,15):'')+v,k===s.side?'active':'',k)).join('')}</div>
    ${choose('against',s.against,allOptions('全部对手',g.games.map(m=>[m.opponent,m.name])),'对手','opp')}
    ${btn('filters',icon('filter',16)+'筛选'+(count?`<b>${count}</b>`:''),'btn '+(count?'mint':''))}
    ${btn('reset',icon('reset',17),'quiet','','重置筛选')}</div></div>`
  if(count){
    $('scope').innerHTML+=`<div class="active-filters">${labels.map(([k,label])=>btn('clear',safe(label)+icon('close',12),'tag',k)).join('')}</div>`
  }
}
function paint(){
  const el=$('main-map')
  if(!el)return
  plot(el,s.report.spatial.events,s.view,points=>{
    const rids=[...new Set(points.map(p=>p.rid))]
    evidenceDialog({label:'附近释放与位置 · '+zone(points[0].zone),rids,others:[],points})
  })
  $('mapfoot').innerHTML=mapFoot(s)
  const spatial=s.report.spatial
  $('map-empty').innerHTML=spatial.located?'':empty(spatial.sampled===false?'该时刻未采样，请选择其他时刻':'此范围暂无可定位事件')
  if($('spatial-details'))$('spatial-details').innerHTML=spatialDetails(s)
}
function content(){
  registry.length=0;header()
  const d=s.report
  rowsById=new Map([...d.rounds,...d.peers].map(r=>[r.rid,r]))
  const comparing=s.page==='profiles'&&s.compare
  if(s.page==='profiles'){
    // Filtering a comparison must not silently substitute a different player.
    if(!s.player||(!comparing&&d.n&&!d.players.some(p=>p.id===s.player))){
      s.player=d.players[0]?.id||''
    }
    if(comparing&&s.other?.n){
      if(!s.right.player){
        const players=s.other.players
        s.right.player=players.find(p=>p.id!==s.player)?.id||players[0]?.id||''
      }
      for(const row of s.other.rounds)rowsById.set(row.rid,row)
    }
    history.replaceState(null,'',stateUrl())
  }
  $('workspace').innerHTML=comparing?comparison(s,d):d.n?({overview,map:mapView,profiles,users:roster,brain:tactics,chart:compare,replay:archive}[s.page])(s,d)
    :`<div class="box zero">${icon('filter',32)}<h2>当前条件没有匹配回合</h2><p>试试移除版本、对手或装备限制。</p>${btn('reset','清除筛选','btn solid')}</div>`
  if($('main-map')){zoomable($('main-map'));paint()}
  if(s.page==='profiles')revealPlayer()
}
window.addEventListener('resize',()=>{if(s.page==='profiles')revealPlayer()})
async function load(push=true,mapOnly=false){
  const id=++request
  const comparing=s.page==='profiles'&&s.compare
  if(push)history.pushState(archiveState(),'',stateUrl())
  // A partial response may only enrich a completed report with exactly the same cohort.
  const prior=s.report
  const reuseMain=sameScope(prior?.scope,s)
  const partial=mapOnly&&reuseMain
  const workspace=$('workspace')
  const choice=comparing&&document.activeElement?.dataset.choice
  workspace.setAttribute('aria-busy','true')
  workspace.inert=true
  $('print').replaceChildren()
  $('tooltip').hidden=true
  s.report=null
  header()
  try{
    // Fetch the two sides under the same request id. Local view changes need no new report.
    const separate=comparing&&!sameScope(s,s.right)
    const reuseOther=separate&&sameScope(s.other?.scope,s.right)
    const [data,other]=await Promise.all([
      s.page==='profiles'&&reuseMain?prior:api('report',{...params(),mode:partial?'spatial':'full'}),
      reuseOther?s.other:separate?api('report',{...reportParams(s.right),mode:'profiles'}).catch(()=>null):null
    ])
    if(id!==request)return
    s.report=partial?{...prior,spatial:data}:data
    s.other=separate?other:comparing?s.report:null
    content()
  }catch(e){
    if(id!==request)return
    s.report=null
    header()
    workspace.innerHTML=`<div class="zero box"><p>${safe(e.message)}</p>${btn('retry','重新载入','btn')}</div>`
  }finally{
    if(id===request){
      workspace.inert=false;workspace.removeAttribute('aria-busy')
      if(choice&&document.activeElement===document.body)document.querySelector(`[data-choice="${choice}"]`)?.focus({preventScroll:true})
    }
  }
}
function modal(name,body,cls='',back=false){
  if(!back)stack=[]
  else if(dialog.open)stack.push({html:dialog.innerHTML,cls:dialog.className,scroll:dialog.scrollTop,index:evIndex})
  endReplay()
  dialog.className=cls
  dialog.innerHTML=`<div class="modal-top">${stack.length?btn('back',icon('back'),'quiet','','返回'):''}<h2 id="modal-title">${safe(name)}</h2>${btn('close',icon('close',21),'quiet','','关闭')}</div><div class="body">${body}</div>`
  if(!dialog.open)dialog.showModal()
  dialog.scrollTop=0
}
function back(){
  if(coach?.back())return
  endReplay();replayId++
  const prev=stack.pop()
  if(!prev){dialog.close();return}
  dialog.innerHTML=prev.html;dialog.className=prev.cls;dialog.scrollTop=prev.scroll;evIndex=prev.index
}
dialog.addEventListener('close',()=>{endReplay();stack=[];replayId++})
dialog.addEventListener('cancel',e=>{
  if(coach?.back())e.preventDefault()
  else if(stack.length){e.preventDefault();back()}
})
dialog.addEventListener('click',e=>{if(e.target===dialog&&e.clientX<dialog.getBoundingClientRect().left)dialog.close()})
function filters(slot=''){
  const scope=filterScope(slot)
  const map=currentMap(scope),matches=map.games
  const defs=[
    ['against','对手',allOptions('全部对手',matches.map(m=>[m.opponent,m.name]))],
    ['patch','比赛版本',allOptions('全部版本',matches.map(m=>[m.patch,m.patch]))],
    ['buy','开局装备',allOptions('全部装备档',Object.entries(buyNames))],
    ['weapon','开局持有',allOptions('全队任意主副武器',map.weapons.map(k=>[k,zh(k)]))],
    ['composition','本队阵容',allOptions('全部阵容',matches.map(m=>[m.composition,m.composition.split('+').map(zh).join(' · ')]))],
    ['series','系列赛',allOptions('全部系列赛',matches.map(m=>[m.series,m.date+' · vs '+m.name]))]]
  const title=slot==='b'?(english?'Right filters':'右侧筛选'):slot==='a'?(english?'Left filters':'左侧筛选'):'筛选样本'
  const reset=slot?btn('compareReset',english?'Reset this side':'重置本侧','btn',slot):btn('reset','重置全部','btn')
  modal(title,`<p>${safe(currentTeam(scope).name)} · ${safe(zh(scope.map))} · ${side(scope.side)}</p>
    ${defs.map(([k,l,opts])=>`<div class="filterfield"><b>${l}</b>${choose('draft-'+k,scope[k],opts,l)}</div>`).join('')}
    <div class="line form-actions">${reset}${btn('apply','应用筛选','btn solid',slot)}</div>`,'narrow')
}
function rowList(rows,points=[]){
  return rows.map(r=>{
    const point=points.find(p=>p.rid===r.rid)
    return btn('round',`<div class="outcome ${r.won?'yes':'no'}">${r.won?'胜':'负'}</div>
    <div class="grow"><b>${safe(r.team_name)} <em>vs</em> ${safe(r.opponent_name)}</b><small>${safe(r.live_start.slice(0,10))} · ${safe(zh(r.map_name))} · ${side(r.side)} · ${buyNames[r.buy]}</small></div>
    <div><b>R${r.round_no}</b><small>${r.score_before} : ${r.opp_score_before}</small></div>
    <div class="duration">${point?eventTime(point):ms(r.duration_ms)}</div>${icon('replay',19)}`,'roundrow',r.rid)
  }).join('')||empty('暂无回合')
}
function evidenceDialog(ev,which=0){
  const sets=[['相关回合',ev.rids],...ev.others].filter(([,ids])=>ids?.length)
  if(!sets.length)return
  const chosen=sets[which]||sets[0]
  const rows=chosen[1].map(r=>rowsById.get(r)).filter(Boolean).sort((a,b)=>b.live_start.localeCompare(a.live_start))
  const html=`<div class="seg evidence-tabs">${sets.map(([label,ids],i)=>btn('subset',safe(label)+' '+ids.length,chosen===sets[i]?'active':'',i)).join('')}</div>
    <p class="muted">${rows.length} 个回合 · 按时间倒序 · 比分为回合开始前比分${ev.points?' · 点击跳至附近事件':''}</p>${rowList(rows,ev.points)}`
  if(!which&&which!==0)return
  if(ev!==evIndex||!dialog.open||!dialog.classList.contains('evidence'))modal(ev.label,html,'evidence',dialog.open)
  else{dialog.querySelector('.body').innerHTML=html;dialog.scrollTop=0}
  evIndex=ev
}
async function showRound(rid,at=null){
  const id=++replayId
  const point=dialog.open&&dialog.classList.contains('evidence')?evIndex?.points?.find(p=>p.rid===rid):null
  modal('回合复盘',empty('载入回合时间切片…'),'replaydialog',dialog.open)
  try{
    const data=await api('replay',{rid})
    if(id!==replayId||!dialog.open)return
    const render=(record,key,position)=>{
      dialog.querySelector('.body').innerHTML=reviewMarkup(record,s.cat)+editor(key)
      activate(record,position)
    }
    let target=point
    if(Number.isSafeInteger(at)){
      const query=new URLSearchParams(location.search)
      const event=data.events.find(e=>e.kind==='player-used-ability'&&e.phase===query.get('phase')&&
        e.elapsed_ms===at&&e.target_id===query.get('event')&&data.players.some(p=>
          p.player_id===e.actor_id&&p.team_id===data.round.team_id&&p.agent===query.get('agent')))
      if(event){
        const actor=data.players.find(p=>p.player_id===event.actor_id)
        target={t:at,name:actor.player_name,phase:event.phase,ability:event.target_id}
      }else target={t:Math.max(0,Math.min(data.round.duration_ms,at))}
    }
    render(data,rid,target)
    coach=mountCoach(dialog,rid,data,render,(rid,signal)=>api('replay',{rid},signal))
  }catch(e){if(id===replayId)dialog.querySelector('.body').innerHTML=empty(e.message)}
}
function archive(s,d){
  const searched=d.rounds.filter(r=>(!archiveMode||(archiveMode==='saved'?readMark(r.rid)!=null:archiveMode==='win'?r.won:!r.won))&&
    [r.opponent_name,r.series_id,'R'+r.round_no,r.live_start.slice(0,10),readMark(r.rid)??''].some(v=>String(v).toLowerCase().includes(archiveQ.toLowerCase())))
  const saved=archiveMode==='saved'
  const list=saved?searched.map(r=>`<div class="blocklist">${rowList([r])}<p class="memo">${safe(readMark(r.rid)||'已收藏')}</p></div>`).join('')||empty('此范围内暂无收藏，在回合复盘中添加。'):games(searched)
  return `<div class="heading"><div><h1>回合档案</h1><p>点击回合编号复盘并记笔记。青色为胜，珊瑚色为负。</p></div>
    <div class="archiveFilter">${choose('result',archiveMode,[['','全部结果'],['win','获胜'],['loss','失利'],['saved','我的收藏']],'回合结果')}<input id="search" placeholder="对手 / 日期 / R12 / 笔记" aria-label="查找回合" value="${safe(archiveQ)}"></div></div>
    <section class="box">${titleBar(saved?'收藏回合':'匹配回合',searched.length)}${list}</section>`
}
function titleBar(t,v){return `<div class="title"><h2>${icon('list')}${t}</h2><span>${v}</span></div>`}
function dataPanel(){
  const {stats,settings,sessions}=s.cat
  modal('数据中心',`<div class="db-head"><span class="beacon"></span> GRID 赛事快照 · ${s.cat.start} 至 ${s.cat.end}</div>
  <div class="dbgrid">${[['系列赛',stats.series],['战队',s.cat.teams.length],['地图局',stats.games],['回合',stats.rounds],['选手切片',stats.slices],['技能事件',stats.casts]].map(([k,n])=>`<div><small>${k}</small><b>${num(n)}</b></div>`).join('')}</div>
  <p>切片间隔 ${settings.step_ms} ms，坐标有效期 ${settings.max_age_ms} ms。技能事件中 ${num(stats.located)} 次具备通过筛选的插值坐标。当前数据仅覆盖所选赛事。</p>
  <h3>会话校验 · ${sessions.filter(m=>m.excluded_reason).length} 段隔离</h3>
  <div class="tablebox"><table><thead><tr><th>系列赛</th><th>分段</th><th>事件</th><th>时间倒退</th><th>状态</th></tr></thead>
  <tbody>${sessions.map(m=>`<tr><td>${safe(m.series_id)}</td><td>${m.session_no}</td><td>${num(m.events)}</td><td>${m.clock_regressions}</td><td class="${m.excluded_reason?'red':'mint'}" title="${safe(m.excluded_reason)}">${m.excluded_reason?(m.excluded_reason.includes('rollback')?'事件回滚':'边界异常'):'通过'}</td></tr>`).join('')}</tbody></table></div>`)
}
function help(){
  modal('分析口径与使用说明',`<h3>01　选择研究对象</h3><p>当前战队即分析主体。切换战队和地图后可选攻防、对手、版本、装备档、阵容和系列赛。点击指标查看证据回合。图中的趋势线对应近期最多 12 个有相关样本的地图局。</p>
    <h3>02　解读地图</h3><p>热图是施法者释放位置密度，无法直接确定技能落点。区域取 18 米内最近地图标注，跨墙和高低差可能造成偏差。开局从屏障落下计时。时间窗左闭右开，分母为进入该时段的匹配出场回合，缺少坐标的事件也参与次数统计。</p>
    <h3>03　回合证据</h3><p>首杀率以发生敌我击杀的回合为分母。开局持有武器不等于购买。有效位置来自片首可用的最近坐标，重复坐标不会重置时间。复盘中 ≈ 表示参考前后观测推算的站位，可关闭。估算不参与统计。死亡或缺乏可靠依据时隐藏。</p>
    <h3>04　使用范围</h3><p>RoundScope 1.7 · 仅用于 Sky's The Limit 赛事项目与授权评审。比赛数据 © GRID eSports GmbH、Riot Games, Inc.。补充及索引 © Cloud9 Esports, Inc.。地图与英雄素材来自 Valorant-API，队标用于标识参赛队伍。</p>
    <p>RoundScope was created under Riot Games’ “Legal Jibber Jabber” policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project.</p>`)
}
function briefMarkup(){
  const d=s.report
  if(!d?.n)return ''
  const line=(k,v)=>`<div class="line"><span>${k}</span><b>${v}</b></div>`
  const a=d.openings[0],b=d.intelligence.pairs[0],x=d.intelligence.tendencies[0]
  const saved=d.rounds.filter(r=>readMark(r.rid)!=null)
  const ref=(ids=[])=>[...ids].reverse().slice(0,3).map(id=>{const r=rowsById.get(id);return safe(r.series_id+' · '+r.opponent_name+' · R'+r.round_no)}).join('　/　')||'—'
  const html=`<div class="brief"><small class="brief-title">ROUNDSCOPE　/　SCOUTING REPORT　1.7</small>
   <h2>${safe(currentTeam().name)} · ${zh(s.map)} · ${side(s.side)}</h2>
   <p>${d.rounds.at(-1).live_start.slice(0,10)} 至 ${d.rounds[0].live_start.slice(0,10)} · ${d.series} 场系列赛 · ${d.n} 回合</p>
   <p>${safe([s.against&&d.rounds[0].opponent_name,s.patch,s.buy&&buyNames[s.buy],s.weapon&&zh(s.weapon),s.series,s.composition&&s.composition.split('+').map(zh).join(' + ')].filter(Boolean).join(' / '))}</p>
   <div class="brief-kpis">${d.kpis.filter(k=>k.n).map(k=>line(k.label,pct(k.value)+'　'+k.hits+'/'+k.n)).join('')}</div>
   <h3>观察与复核</h3>
   ${x?`<p>${safe(x.patch)} · ${side(x.side)} · ${safe(zh(x.agent))}前 10 秒使用${safe(zh(x.ability))}的比例为 ${pct(x.value)}（${x.hits}/${x.n}），独立对照 ${x.peer_teams} 队为 ${pct(x.peer_value)}（${x.peer_hits}/${x.peer_n}）。未控制经济和阵容，建议同时复查未使用回合。</p>`:''}
   ${x?`<p>${followUp(x)} 备战建议　${safe(x.action)}</p>`:''}
   ${a?`<p>${safe(a.name)} 使用${zh(a.agent)}时，在 ${a.n} 个出场回合中有 ${a.windows[0].length} 个回合在前 10 秒交出${safe(zh(a.ability))}。</p>`:''}
   ${b?`<p>${safe(b.label)} 在 ${b.hits}/${b.n} 个同场回合出现开局相邻施法，间隔不超过 3 秒。</p>`:''}
   <h3>选手记录　/　K · D · A</h3>${d.players.map(p=>line(safe(p.name),`${p.n} 回合　${p.kills} / ${p.deaths} / ${p.assists??'—'}　首杀 ${p.first_kill}`)).join('')}
   <h3>回看索引 · ${safe(zh(x?.ability||a?.ability))}</h3><p>命中样本　${ref(x?.rids||a?.windows[0])}</p>
   ${x?.counter_rids.length?`<p>未使用样本　${ref(x.counter_rids)}</p>`:''}
   ${saved.length?`<h3>已收藏回合 · 仅含当前筛选范围</h3>${saved.map(r=>`<p class="memo">${safe(r.series_id+' · '+r.opponent_name+' · R'+r.round_no+'　'+readMark(r.rid))}</p>`).join('')}`:''}
   <small>历史样本只代表所选范围。数据源 GRID / Cloud9 · 仅限授权使用。</small></div>`
  return html
}
function briefing(){
  const html=briefMarkup()
  if(!html)return notify('当前没有可导出的样本')
  $('print').innerHTML=html
  modal('赛前简报',`<div class="row">${btn('print',icon('print',16)+'打印 / PDF','btn solid')}${btn('save',icon('export',16)+'下载文本','btn')}${btn('share',icon('link',16)+'复制视图链接','btn')}</div>`+html)
}
window.addEventListener('beforeprint',()=>{$('print').innerHTML=briefMarkup()})
window.addEventListener('afterprint',()=>$('print').replaceChildren())
function changePage(k){
  if(k!=='profiles')s.compare=false
  s.page=k
  if(k==='replay'){archiveMode='';archiveQ=''}
  if(!['map','overview'].includes(k)||s.layer==='op'&&k!=='map')resetMap()
  if(k==='overview')s.caster=''
  load();window.scrollTo(0,0)
}
document.addEventListener('click',async ev=>{
  const b=ev.target.closest('[data-act]');if(!b)return
  const {act,v}=b.dataset
  switch(act){
    case 'home':location.href=english?'/?lang=en':'/';break
    case 'retry':load(false);break
    case 'language':{
      const next=new URL(location.href)
      if(english)next.searchParams.delete('lang')
      else next.searchParams.set('lang','en')
      history.replaceState(archiveState(),'',next.href)
      location.reload();break}
    case 'tab':changePage(v);break
    case 'fromReplay':
    case 'board':{
      const q=new URLSearchParams({map:s.map,back:stateUrl()})
      if(act==='fromReplay'){
        try{
          const id=await snapshotPlan()
          if(!id)return
          q.set('id',id)
        }catch{
          return window.alert(english?'Could not save the snapshot. Check browser storage.':'无法创建推演，请检查浏览器本地存储空间。')
        }
      }
      if(english)q.set('lang','en')
      const target='/board.html?'+q
      if(s.page==='replay'){
        history.pushState({archiveReturn:archiveState()},'',target)
        location.reload()
      }else location.href=target
      break}
    case 'side':s.side=v;resetMap();load();break
    case 'filters':case 'compareFilters':filters(v);break
    case 'compareReset':
      dialog.close()
      Object.assign(filterScope(v),advanced,{side:''})
      load();break
    case 'compareClear':{
      const [slot,field]=v.split('.')
      filterScope(slot)[field]=''
      load();break}
    case 'reset':dialog.close();Object.assign(s,advanced,mapDefaults,{side:''});archiveQ=archiveMode='';load();break
    case 'clear':s[v]='';resetMap();load();break
    case 'apply':{
      const scope=filterScope(v)
      for(const k of Object.keys(advanced))scope[k]=dialog.querySelector(`[data-choice="draft-${k}"]`).value
      dialog.close()
      if(!v)resetMap()
      load();break}
    case 'close':dialog.close();break
    case 'back':back();break
    case 'player':modal(english?'Player details':'选手详情',playerInfo(s.report.players.find(p=>p.id===v),s.page!=='profiles'));break
    case 'profile':{
      dialog.close()
      s.player=v;s.subject='player';s.face='card';changePage('profiles');break}
    case 'profileCompare':
      s.compare=!s.compare
      s.face='card';s.overlay=false
      s.right=s.compare?comparisonScope(s):null
      await load()
      document.querySelector('[data-act=profileCompare]')?.focus({preventScroll:true})
      break
    case 'pickPlayer':case 'profileView':case 'profileSubject':case 'profileAxis':case 'radarLayout':{
      if(act==='pickPlayer'){s.player=v;s.subject='player'}
      if(act==='profileView')s.face=v
      if(act==='radarLayout')s.overlay=v==='overlay'
      if(act==='profileSubject'&&s.subject!==v){
        s.subject=v
        if(s.compare){
          s.face='card';s.overlay=false
          await load(false)
          document.querySelector('[data-act=profileSubject][aria-pressed=true]')?.focus({preventScroll:true})
          break
        }
      }
      if(act==='profileAxis')s.axis=s.axis===v?'none':v
      history.replaceState(null,'',stateUrl())
      content()
      const active=act==='profileAxis'?document.querySelector(`[data-act=profileAxis][data-v="${v}"]`)
        :document.querySelector(`[data-act="${act}"][aria-pressed="true"]`)
      active?.focus({preventScroll:true})
      if(act==='profileAxis')active?.parentElement.scrollIntoView({block:'nearest'})
      break}
    case 'evidence':evidenceDialog(registry[+v]);break
    case 'subset':evidenceDialog(evIndex,+v);break
    case 'round':showRound(v);break
    case 'mark':case 'unmark':
      if(saveMark(v,act==='unmark')){
        $('print').replaceChildren()
        if(s.page==='replay')content()
      }
      break
    case 'locate':{
      const x=s.report.intelligence.tendencies[Number(v)]
      Object.assign(s,mapDefaults,{side:x.side,patch:x.patch,hero:x.agent,ability:x.ability,window:'early_full'})
      changePage('map');break}
    case 'sort':s.asc=s.sort===v?!s.asc:false;s.sort=v;content();break
    case 'layer':resetMap();s.layer=v;load(true,true);break
    case 'display':s.view=v;history.replaceState(archiveState(),'',stateUrl());content();break
    case 'play':case 'seek':case 'step':playAction(act,v);break
    case 'hint':modal('指标说明',`<p>${safe(v)}</p>`,'narrow');break
    case 'data':dataPanel();break
    case 'help':help();break
    case 'export':briefing();break
    case 'print':window.print();break
    case 'save':{
      const url=URL.createObjectURL(new Blob(['\ufeff'+dialog.querySelector('.brief').innerText],{type:'text/plain;charset=utf-8'}))
      const a=document.createElement('a');a.download='RoundScope-'+s.map+'.txt';a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);break}
    case 'share':try{await navigator.clipboard.writeText(location.href);b.textContent='链接已复制'}catch{b.textContent='请复制地址栏链接'}break
  }
})
document.addEventListener('change',ev=>{
  const k=ev.target.dataset.choice,v=ev.target.value
  if(!k||dialog.open||ev.target.closest('[inert]'))return
  if(k==='result'){archiveMode=v;rememberArchive();content();return}
  const choice=/^(left|compare)(Team|Player|Map|Side)$/.exec(k)
  if(choice&&s.compare){
    const scope=choice[1]==='left'?s:s.right
    const field=choice[2].toLowerCase()
    scope[field]=v
    if(field==='player'){
      content()
      document.querySelector(`[data-choice="${k}"]`)?.focus({preventScroll:true})
      return
    }
    if(field==='team'){
      scope.player=''
      if(!currentMap(scope))scope.map=currentTeam(scope).maps[0].id
    }
    if(field!=='side')Object.assign(scope,advanced)
    load()
    return
  }
  if(k==='team'||k==='map'){
    if(k==='team')s.player=''
    s[k]=v
    if(!currentMap())s.map=currentTeam().maps[0].id
    Object.assign(s,advanced,mapDefaults);archiveMode=archiveQ='';load()
  }else if(k==='against'){s.against=v;s.series='';resetMap();load()}
  else{
    if(k==='skill'){
      if(v)[s.hero,s.ability]=v.split('|')
      else s.ability=''
    }else{s[k]=v;if(k==='hero')s.ability=''}
    load(true,true)
  }
})
document.addEventListener('input',e=>{
  if(e.target.id==='search'){
    archiveQ=e.target.value
    rememberArchive()
    const tmp=document.createElement('div')
    tmp.innerHTML=archive(s,s.report)
    $('workspace').querySelector('.box').replaceWith(tmp.querySelector('.box'))
  }
})
window.addEventListener('popstate',()=>{
  if((new URLSearchParams(location.search).get('lang')==='en')!==english){location.reload();return}
  dialog.close();restore();load(false)
})
async function start(){
  try{
    s.cat=await api('catalog')
    const deepLink=new URLSearchParams(location.search)
    const rid=deepLink.get('rid')
    restore();header();await load(false)
    if(s.page==='replay'&&s.report?.rounds.some(r=>r.rid===rid))showRound(rid,Number(deepLink.get('at_ms')))
  }catch{ $('workspace').innerHTML=`<div class="zero box">比赛索引载入失败，请检查服务。${btn('home','重新载入','btn')}</div>` }
}
if(english)await import('./english.js')
start()
