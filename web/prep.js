import {$, choose, empty, icon, logo, safe} from './ui.js'
import {english, zh} from './lexicon.js'
import {prepCards} from './prep-cards.js'

const t=(cn,en)=>english?en:cn
const lang=english?{lang:'en'}:{}
const role=side=>side==='attacker'?t('进攻','Attack'):t('防守','Defense')
const link=(path,params)=>path+'?'+new URLSearchParams({...lang,...params})
const dialog=$('proof')
const results=$('results')
const title=t('赛前情报中心','Match preparation')
document.documentElement.lang=english?'en':'zh-CN'
document.title='RoundScope · '+title
const views={
  prep:{label:t('赛前简报','Brief'),keys:[]},
  atlas:{label:t('哨兵道具布防图','Sentinel setups'),keys:['window','hero','ability','caster']},
  sniper:{label:t('狙击手威胁地图','Sniper threats'),keys:['window','hero','caster','buy']},
  exposure:{label:t('己方战术暴露检测','Self-scouting'),keys:['composition']},
  counter:{label:t('AI 反制战术','Counterplay'),keys:['card','composition']},
  clips:{label:t('智能录像精选','Smart clips'),keys:['card']},
  routes:{label:t('战术路线风险评估','Route risk'),keys:['window']},
}
let catalog,scope,controller,view,options
const state=()=>({...scope,...(view==='prep'?{}:{view}),...options})
function navigation(){
  $('views').innerHTML=Object.entries(views).map(([id,v])=>
    `<a data-view="${id}" aria-current="${view===id?'page':'false'}" href="${safe(link('/prep.html',{...scope,view:id}))}">${v.label}</a>`
  ).join('')
}
$('views').onclick=e=>{
  const a=e.target.closest('[data-view]')
  if(!a||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return
  e.preventDefault()
  if(view!==a.dataset.view)render({...scope,view:a.dataset.view},true)
}
const team=id=>catalog.teams.find(a=>a.id===id)

async function api(path,params,signal){
  const response=await fetch('/api/'+path+'?'+new URLSearchParams(params),{signal})
  if(!response.ok)throw new Error(String(response.status))
  return response.json()
}

function normalize(q){
  const own=team(q.team)||team('79')||catalog.teams.find(a=>a.id!==q.opponent)||catalog.teams[0]
  const enemy=team(q.opponent)&&q.opponent!==own.id?team(q.opponent):catalog.teams.find(a=>a.id!==own.id)
  const [subject,other]=q.view==='exposure'?[own,enemy]:[enemy,own]
  const map=subject.maps.find(m=>m.id===q.map)||subject.maps.find(m=>other.maps.some(v=>v.id===m.id))||subject.maps[0]
  const patch=map.games.some(g=>g.patch===q.patch)?q.patch:''
  return {team:own.id,opponent:enemy.id,map:map.id,side:q.side==='defender'?'defender':'attacker',patch}
}

function filters(){
  const {team:own,opponent,map,side,patch}=scope
  const self=view==='exposure'
  const subject=team(self?own:opponent)
  const teams=catalog.teams.map(v=>[v.id,v.name])
  const patches=new Set(subject.maps.find(m=>m.id===map).games.map(g=>g.patch).filter(Boolean))
  const field=(key,label,options)=>`<div><small>${label}</small>${choose(key,scope[key],options,label)}</div>`
  $('filters').innerHTML=field('team',t('我方','Our team'),teams)+
    `<button id="swap" class="btn" aria-label="${t('互换战队','Swap teams')}">⇄</button>`+
    field('opponent',self?t('备战对手（不参与自查）','Opponent (context only)'):t('侦察对手','Opponent'),teams)+
    field('map',t('地图','Map'),subject.maps.map(m=>[m.id,zh(m.id)]))+
    field('side',t('我方阵营','Our side'),['attacker','defender'].map(s=>[s,role(s)]))+
    field('patch',t('游戏版本','Patch'),[['',t('全部版本','All patches')],...Array.from(patches,p=>[p,p])])
  $('home').textContent=t('分析工作台','Workspace')
  $('home').href=link('/',self?{page:'brain',team:own,map,patch,side}:{team:opponent,map,patch,side:side==='attacker'?'defender':'attacker'})
  $('board').textContent=t('战术板','Board')
  $('board').href=link('/board.html',{map,back:location.pathname+location.search})
  $('lang').textContent=english?'中文':'EN'
  $('lang').href=link('/prep.html',{...state(),lang:english?'zh':'en'})
}

function banner(d){
  const own=team(scope.team),enemy=team(scope.opponent)
  const identity=(v,side,n)=>`<div class="prep-team">${logo(v)}<div><b>${safe(v.name)}</b>
     <small>${role(side)} · ${n} ${t('回合','rounds')}</small></div></div>`
  $('match').style.setProperty('--terrain',`url("/art/banners/${encodeURIComponent(scope.map)}.png")`)
  $('match').innerHTML=`<div><small class="mint">MATCH PREP　/　${safe(zh(scope.map))}　${safe(scope.patch)}</small>
    <h1>${title}</h1></div>
    <div class="prep-duel">${identity(own,scope.side,d.own_n)}${view==='exposure'?`<b class="mint">${t('对阵全部队伍','vs all opponents')}</b>`:`<i>VS</i>${identity(enemy,d.side,d.n)}`}</div>
    <button id="pdf" class="btn">${icon('export',15)}${t('打印简报','Print brief')}</button>`
  $('pdf').onclick=()=>window.print()
}

function evidence(label,rows){
  dialog.innerHTML=`<div class="line"><h2 id="proof-title">${safe(label)} · ${rows.length}</h2>
    <button class="btn" autofocus>${t('关闭','Close')}</button></div>
    ${rows.map(r=>{
      const href=link('/',{page:'replay',team:r.team_id,map:r.map_name,side:r.side,rid:r.rid})
      return `<a data-rid="${safe(r.rid)}" href="${safe(href)}">
        <b class="${r.won?'mint':'red'}">${r.won?t('胜','W'):t('负','L')}</b>
        <span>${safe(r.team_name)} vs ${safe(r.opponent_name)}
        <small>${safe(r.live_start.slice(0,10))} · ${safe(zh(r.map_name))} · ${role(r.side)} · ${safe(r.patch)} · #${safe(r.series_id)}</small></span>
        <b>R${r.round_no}　${r.score_before}–${r.opp_score_before}</b>${icon('play',16)}</a>`
    }).join('')}`
  dialog.querySelector('button').onclick=()=>dialog.close()
  dialog.showModal()
  dialog.scrollTop=0
}

function brief(d){
  results.innerHTML=`<div class="prep-info"><h2>${t('对手习惯与应对','Opponent tendencies & responses')}</h2>
    <p>${t('对手对阵所有队伍','Opponent vs all teams')} · ${d.series} ${t('场系列赛','series')} / ${d.games} ${t('个地图局','games')} / ${d.n} ${t('回合','rounds')}</p></div>`+prepCards(d)
  results.onclick=e=>{
    const button=e.target.closest('[data-prep]')
    if(!button)return
    const card=d.cards[Number(button.dataset.index)]
    if(['counter','clips'].includes(button.dataset.prep)){
      render({...scope,view:button.dataset.prep,card:card.id},true)
      return
    }
    if(button.dataset.prep==='sniper'){
      render({...scope,view:'sniper'},true)
      return
    }
    if(button.dataset.prep==='atlas'){
      const {window,hero,ability}=card.map_params
      render({...scope,view:'atlas',window:window==='prep'?'prep':'early',hero,ability},true)
      return
    }
    if(button.dataset.prep==='map'){
      location.href=link('/',{page:'map',team:scope.opponent,map:scope.map,side:d.side,patch:scope.patch,...card.map_params})
      return
    }
    const ids=new Set(button.dataset.prep==='hits'?card.rids:card.counter_rids)
    evidence(button.textContent.trim(),d.rounds.filter(r=>ids.has(r.rid)))
  }
}

async function render(q,push=false){
  controller?.abort()
  controller=new AbortController()
  const {signal}=controller
  scope=normalize(q)
  view=Object.hasOwn(views,q.view)?q.view:'prep'
  options=Object.fromEntries(views[view].keys.filter(k=>q[k]).map(k=>[k,q[k]]))
  history[push?'pushState':'replaceState'](null,'',link('/prep.html',state()))
  navigation()
  dialog.close()
  filters()
  $('match').replaceChildren()
  results.onclick=null
  results.innerHTML=empty(t('正在核对回合…','Checking rounds…'))
  try{
    const [data,module]=await Promise.all([
      api(view,{...scope,...options},signal),
      view==='prep'?null:import(`./${view}.js`)
    ])
    if(signal.aborted)return
    banner(data)
    if(view==='prep')return brief(data)
    const root=document.createElement('div')
    results.replaceChildren(root)
    const change=patch=>{if(!signal.aborted)render({...state(),...patch},true)}
    module[view](root,data,{scope,filters:options,evidence,change,catalog,signal})
  }catch(error){
    if(!signal.aborted)failure(error)
  }
}

function failure(error){
  console.error(error)
  results.innerHTML=empty(t('载入失败，请检查服务或重置筛选。','Check the server or reset filters.'))+
    `<a class="btn" href="${safe(link('/prep.html',{...scope,view}))}">${t('重置筛选','Reset filters')}</a>`
}
const query=()=>Object.fromEntries(new URLSearchParams(location.search))
$('filters').onchange=e=>{
  const key=e.target.dataset.choice,value=e.target.value
  const q={...scope,view,[key]:value}
  if(view==='exposure'&&key==='opponent'&&value!==scope.team)Object.assign(q,options)
  if(q.team===q.opponent)q[key==='team'?'opponent':'team']=scope[key]
  const subject=view==='exposure'?'team':'opponent'
  if(key==='map'||q[subject]!==scope[subject])q.patch=''
  render(q,true)
}
$('filters').onclick=e=>{
  if(e.target.closest('#swap'))render({...scope,view,team:scope.opponent,opponent:scope.team,
    side:scope.side==='attacker'?'defender':'attacker'},true)
}
window.onpopstate=()=>{
  if((query().lang==='en')!==english)location.reload()
  else render(query())
}
try{
  catalog=await api('catalog',{})
  if(catalog.teams.length<2)results.innerHTML=empty(t('需要至少两支战队的比赛数据。','Add matches for at least two teams.'))
  else await render(query())
}catch(error){failure(error)}
