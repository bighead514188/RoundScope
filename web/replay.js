import {$,icon,ms,avatar,num,btn,zone,side,safe,empty,buyNames,choose} from './ui.js'
import {zh,english} from './lexicon.js'
import {glyph} from './board-icons.js'
import {radar,zoomable} from './radar.js'
import {abilityRange} from './ability-ranges.js'
import {replayRanges} from './ranges.js'
const labels={
  'round-ended-freezetime':'屏障降下','team-won-round':'回合判胜',
  'player-completed-plantBomb':'完成安包','player-completed-defuseBomb':'完成拆包',
  'team-completed-plantBomb':'团队完成安包','team-completed-explodeBomb':'爆能器引爆',
  'player-teamdamaged-player':'友伤','player-selfdamaged-player':'自伤',
  'player-completed-beginDefuseBomb':'开始拆包','player-completed-stopDefuseBomb':'停止拆包',
  'player-completed-reachDefuseBombCheckpoint':'半拆','player-completed-explodeBomb':'爆能器引爆',
  'player-completed-captureUltimateOrb':'拾取终极球','player-pickedUp-item':'拾取',
  'player-dropped-item':'丢下','player-selfrevived-player':'自我复活','player-revived-player':'复活',
  'player-killed-player':'击杀','player-teamkilled-player':'误杀','player-selfkilled-player':'自杀',
  'player-damaged-player':'伤害'
}
let timer,active
export function stop(){clearInterval(timer);timer=null;active=null}
// The original replay DOM stays detached during evidence review. Keep its bindings
// and exact event selection, but never run two playback clocks at once.
export function suspendReplay(){
  pause()
  const state=active
  return ()=>{stop();active=state}
}
export function reviewMarkup(data,cat){
  const r=data.round
  return `<div class="match-head"><strong>${safe(r.team_name)} <span>${r.score_before} – ${r.opp_score_before}</span> ${safe(r.opponent_name)}</strong>
    <span class="${r.won?'mint':'red'}">${r.won?'胜':'负'} · R${r.round_no}</span><small>${r.live_start.slice(0,10)} · ${safe(zh(r.map_name))} · ${side(r.side)} · ${buyNames[r.buy]} · ${r.patch}</small>
    <small class="push">系列赛 ${safe(r.series_id)}</small></div>
    <div class="review">
    <div class="playback">
      ${radar(r.map_name,cat.maps[r.map_name],true)}
      <div id="frame-status"></div><div class="controls">
      ${btn('play',icon('play'),'btn solid','','播放或暂停')}${btn('step',icon('back',14),'quiet',-1,'上一时间片')}
      <input type="range" id="seek" min="0" max="${r.duration_ms}" step="1" value="0" aria-label="回合时刻">
      ${btn('step',icon('arrow',14),'quiet',1,'下一时间片')}
      <b id="clock"></b>${choose('speed','2',['1','2','4','8'].map(x=>[x,x+'×']),'播放倍速')}</div>
      <div class="replay-note"><span class="mint">● ${safe(r.team_name)}</span><span class="red">● ${safe(r.opponent_name)}</span>
        <label class="estimates"><input id="show-estimates" type="checkbox" checked> ≈ 显示估算站位</label>
        <label class="estimates ability-toggle"><input id="show-ranges" type="checkbox" checked> ${english?'Ability ranges':'技能范围'}</label>
        ${btn('fromReplay',glyph('board',15)+(english?'Open positions in board':'在战术板推演'),'to-board push')}</div>
      <div id="range-info"></div>
      <div id="lineups"></div>
    </div>
    <div class="event-panel">
      <div class="row">${choose('etype','focus',[['focus','关键事件'],['casts','技能使用'],['kills','击杀事件'],['damage','伤害事件'],['prep','准备阶段'],['post','判胜后'],['all','全部事件']],'事件类型')}
        ${choose('owner','',[['','双方选手'],...data.players.map(p=>[p.player_id,p.player_name])],'记录选手')}</div>
      <div id="eventlog"></div></div></div>
      <details class="evidence-details"><summary>数据证据与回合标识</summary><p>地图局 ${safe(r.game_id)} · 数据流 ${r.session_no} · 开局 ${safe(r.live_start)}。实线为有效切片位置，虚线和 ≈ 为根据前后位置估算的站位。估算仅用于回顾，不参与统计。蓝白色十字表示施法者的插值位置。生命值 ? 表示未通过范围核验。准备期及判胜后仅展示事件。</p></details>`
}
function position(state,estimates){
  if(!state||state.alive===false)return null
  return state.xy??(estimates?state.estimate_xy:null)
}
function timeline(){
  const {data,names}=active
  const kind=document.querySelector('[data-choice=etype]').value
  const owner=document.querySelector('[data-choice=owner]').value
  const rows=[]
  data.events.forEach((e,i)=>{
    const k=e.kind,a=k.startsWith('player-')?names[e.actor_id]:null,b=names[e.target_id]
    if(owner&&owner!==e.actor_id&&owner!==e.target_id)return
    if(kind==='prep'&&e.phase!=='buy'||kind==='post'&&e.phase!=='post')return
    if(!['prep','post','all'].includes(kind)&&e.phase!=='live'&&k!=='team-won-round')return
    if(kind==='focus'&&!(/killed|revived|used-ability|plantBomb|completed-defuseBomb|won-round|ended-freezetime|explodeBomb/.test(k)))return
    if(kind==='kills'&&!k.includes('killed'))return
    if(kind==='casts'&&k!=='player-used-ability'||kind==='damage'&&!k.includes('damaged'))return
    const ability=k==='player-used-ability'
    const label=ability?zh(e.target_id):(labels[k]||k)
    const team=a?a.team_id===data.round.team_id:data.round.team_id===e.actor_id
    const actor=a?.player_name||(k.startsWith('team-')?(team?data.round.team_name:data.round.opponent_name):'')
    const thumb=a?avatar(a.agent,25):icon('diamond',17)
    rows.push(btn('seek',`<small>${e.phase==='buy'?'准备':(e.elapsed_ms/1000).toFixed(1)+'s'}</small>${thumb}
      <span class="logtext"><b class="${team?'mint':'red'}">${safe(actor)}</b> ${safe(label)} ${safe(b?.player_name||(k.endsWith('item')?zh(e.target_id):''))} ${e.enemy_damage??''}
      ${e.zone?`<small>${zone(e.zone)} 附近</small>`:''}
      ${ability?`<small class="range-label">${safe(abilityRange(a?.agent,e.target_id,english,data.round.patch).label)}</small>`:''}</span>`,'logline',i,`${e.event_id} · ${e.seq}/${e.event_index}`))
  })
  $('eventlog').innerHTML=rows.join('')||empty('此范围无事件')
  active.logs=[...$('eventlog').children].filter(n=>n.dataset.act)
  active.liveCasts=active.logs.map(n=>data.events[n.dataset.v]).filter(e=>e.phase==='live'&&e.kind==='player-used-ability')
  active.highlight=-1
}
function draw(at,selected=null,scroll=true){
  const {data,logs}=active
  const r=data.round
  const t=Math.max(0,Math.min(at,r.duration_ms))
  active.t=t
  active.selected=selected
  $('seek').value=t
  $('clock').textContent=ms(t)+' / '+ms(r.duration_ms)
  const relevant=selected!=null?data.events[selected]:null
  const outside=relevant&&(relevant.phase==='buy'||(relevant.phase==='post'&&relevant.kind!=='team-won-round'))
  const frame=data.frames.findLast(f=>f.t<=t)
  active.frame=outside?null:frame
  const estimates=$('show-estimates').checked
  document.querySelector('[data-act=fromReplay]').disabled=!active.frame?.players.some(p=>position(p,estimates))
  const index=selected??Number(logs.findLast(n=>data.events[n.dataset.v].elapsed_ms<=t&&data.events[n.dataset.v].phase!=='buy')?.dataset.v??-1)
  if(active.highlight!==index){
    const item=logs.find(n=>Number(n.dataset.v)===index)
    logs.forEach(n=>n.classList.toggle('selected',n===item))
    if(scroll&&item)$('eventlog').scrollTop=item.offsetTop-$('eventlog').clientHeight*.37
    active.highlight=index
  }
  const points=[],lines=[[],[]],alive=[0,0]
  let estimatedCount=0
  data.players.forEach((p,i)=>{
    const state=frame?.players.find(f=>f.player_id===p.player_id)
    const group=p.team_id===r.team_id?0:1
    if(state?.alive&&!outside)alive[group]++
    const xy=!outside&&position(state,estimates)
    if(xy){
      const estimated=!state.xy
      if(estimated)estimatedCount++
      const source=estimated?`估算站位 · ${state.estimate_from_ms}–${state.estimate_to_ms} ms`:`坐标距变化 ${state.position_age_ms} ms`
      points.push(`<span class="piece${group?' enemy':''}${estimated?' estimated':''}" title="${safe(p.player_name)} · ${source}" style="left:${xy[0]*100}%;top:${xy[1]*100}%">${avatar(p.agent,26)}<span>${estimated?'≈ ':''}${safe(p.player_name)}</span></span>`)
    }
    lines[group].push(`<div class="fighter ${!outside&&state?.alive===false?'out':''}">${avatar(p.agent,23)}<b>${safe(p.player_name)}</b>
      <span>${safe(zh(p.primary_weapon||p.sidearm))}</span><strong>${outside?'—':state?.alive===false?'阵亡':state?.health??'?'}</strong></div>`)
  })
  // Keep the last visible cast readable through playback. Three seconds is UI time
  // on the replay clock, never an estimate of the ability's in-game duration.
  const cast=relevant?(relevant.kind==='player-used-ability'?relevant:null):
    active.liveCasts.findLast(e=>e.elapsed_ms<=t&&e.elapsed_ms>t-3000)??null
  active.ranges(cast,active.names[cast?.actor_id],$('show-ranges').checked)
  if(cast?.xy)points.push(`<span class="cast-marker" style="left:${cast.xy[0]*100}%;top:${cast.xy[1]*100}%">${icon('cross',29)}</span>`)
  $('replay-map').querySelector('.pieces').innerHTML=points.join('')
  $('lineups').innerHTML=lines.map((a,i)=>`<div><div class="line"><b class="${i?'red':'mint'}">${safe(i?r.opponent_name:r.team_name)}</b><small>开局装备 ${num(i?r.opp_loadout:r.loadout)}</small></div>${a.join('')}</div>`).join('')
  const planted=r.plant_ms!=null&&r.plant_ms<=t
  const count=estimatedCount?` · ${estimatedCount} 个估算站位`:''
  $('frame-status').innerHTML=outside?'非交战阶段 · 无常规时间片':`<span class="mint">${alive[0]}</span> VS <span class="red">${alive[1]}</span> · ${t===r.duration_ms?'回合结束':planted?'已安包':'交战中'} · ${frame?(frame.t/1000).toFixed(1)+'s 切片':'无切片'}${count}`
}
export function activate(data,point){
  stop()
  active={data,t:0,names:Object.fromEntries(data.players.map(p=>[p.player_id,p]))}
  zoomable($('replay-map'))
  active.ranges=replayRanges(data.round,pause)
  const event=point?.ability&&point.ability!=='operator'?data.events.findIndex(e=>e.kind==='player-used-ability'&&
    (!point.phase||point.phase===e.phase)&&e.elapsed_ms===point.t&&e.target_id===point.ability&&active.names[e.actor_id]?.player_name===point.name):-1
  if(event>=0&&data.events[event].phase==='buy')document.querySelector('[data-choice=etype]').value='prep'
  timeline(); draw(point?.t??0,event>=0?event:null)
  $('show-estimates').onchange=()=>draw(active.t,active.selected,false)
  $('show-ranges').onchange=()=>{active.highlight=-1;draw(active.t,active.selected)}
  $('seek').oninput=e=>{pause();draw(+e.target.value)}
  for(const k of ['etype','owner'])document.querySelector(`[data-choice="${k}"]`).onchange=()=>{
    pause()
    const {selected,t}=active
    timeline()
    // Keep the exact event even if several share the same timestamp (including 0 ms).
    draw(t,active.logs.some(n=>Number(n.dataset.v)===selected)?selected:null)
  }
}
export async function snapshotPlan(){
  if(!active?.frame)return
  pause()
  const {data,frame}=active,r=data.round
  const estimates=$('show-estimates').checked
  const {newPlan,savePlan}=await import('./board-store.js')
  const {abilities}=await import('./abilities.js')
  const plan=newPlan(r.map_name,`${zh(r.map_name)} · ${r.team_name} vs ${r.opponent_name} · R${r.round_no}`.slice(0,64))
  const step=plan.steps[0]
  for(const p of data.players){
    const pos=frame.players.find(s=>s.player_id===p.player_id)
    const agent=p.agent?.toLowerCase().replace(/[^a-z]/g,'')
    const xy=position(pos,estimates)
    if(!xy||!Object.hasOwn(abilities,agent))continue
    const [x,y]=xy.map(n=>n*1000)
    step.items.push({kind:'agent',x,y,agent,width:5,color:p.side==='attacker'?'#55efc4':'#ff697d',...(!pos.xy?{estimated:true}:{})})
  }
  if(!step.items.length)return
  step.title=(english?'Snapshot · ':'复盘切片 · ')+(frame.t/1000).toFixed(1)+'s'
  const count=step.items.filter(item=>item.estimated).length
  step.note=`GRID · ${r.series_id} / ${r.session_no} / ${r.game_id} / R${r.round_no} · ${r.patch} · ${frame.t} ms · ${step.items.length}/${data.players.length} `+
    (english?`positions at import, ${count} estimated (≈). Mint attacks, red defends. Facing unknown.`:`个导入站位，含 ${count} 个估算站位（≈）。青色进攻，红色防守。未记录朝向。`)
  savePlan(plan)
  return plan.id
}
function pause(){
  clearInterval(timer);timer=null
  const b=document.querySelector('[data-act=play]')
  if(b)b.innerHTML=icon('play')
}
export function playAction(act,v){
  if(!active)return
  if(act==='play'){
    if(timer)return pause()
    if(active.t>=active.data.round.duration_ms)draw(0)
    document.querySelector('[data-act=play]').innerHTML=icon('pause')
    timer=setInterval(()=>{
      draw(active.t+200*Number(document.querySelector('[data-choice=speed]').value))
      if(active.t>=active.data.round.duration_ms)pause()
    },200)
  }else if(act==='seek'){
    pause();draw(active.data.events[+v].elapsed_ms,+v,false)
  }else if(act==='step'){
    pause()
    const frames=active.data.frames
    const t=+v>0?frames.find(f=>f.t>active.t)?.t??active.data.round.duration_ms:frames.findLast(f=>f.t<active.t)?.t??0
    draw(t)
  }
}
