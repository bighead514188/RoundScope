import {avatar,bar,choose,empty,icon,num,pct,safe,zone} from './ui.js'
import {english,zh} from './lexicon.js'
import {plot,radar,zoomable} from './radar.js'

const t=(cn,en)=>english?en:cn
const windows=[['prep',t('准备阶段','Buy phase')],['early',t('前 10 秒','First 10s')],
  ['opening',t('前 20 秒','First 20s')],['round',t('整段交战','Entire live phase')]]
const roundsFor=(rounds,ids)=>{
  const selected=new Set(ids)
  return rounds.filter(r=>selected.has(r.rid))
}

function controls({heroes,abilities,casters},filters){
  const field=(key,label,choices)=>{
    const value=filters[key]||choices[0][0]
    if(!choices.some(([id])=>id===value))choices=[...choices,[value,value]]
    return `<div><small>${label}</small>${choose(key,value,choices,label)}</div>`
  }
  return `<div class="atlas-filters">
    ${field('window',t('时间段','Window'),windows)}
    ${field('hero',t('英雄','Agent'),[['',t('全部英雄','All agents')],...heroes.map(h=>[h,zh(h)])])}
    ${field('ability',t('技能','Ability'),[['',t('全部技能','All abilities')],
      ...abilities.filter(a=>!filters.hero||a.agent===filters.hero).map(a=>[a.ability,zh(a.ability)])])}
    ${field('caster',t('施法者','Caster'),[['',t('全部选手','All players')],...casters.map(p=>[p.id,p.name])])}
  </div>`
}

export function atlasMap(title,map,markers){
  return `<section class="atlas-panel atlas-map">
    <div class="atlas-head"><h2>${icon('map')}${safe(title)}</h2><div class="seg mini">
      <button data-atlas-mode="heat">${t('热力','Heat')}</button>
      <button data-atlas-mode="scatter">${t('散点','Points')}</button>
    </div></div>
    ${radar(map,markers)}
    <small>${t('点击图中热点或散点查看附近回合。热度仅在当前筛选内可比。','Select a hotspot or point for nearby rounds. Intensity scales to the current view.')}</small>
    <div id="tooltip" hidden></div>
  </section>`
}

export function mountAtlasMap(root,{events,rounds},evidence){
  const map=root.querySelector('.radar')
  const buttons=root.querySelectorAll('[data-atlas-mode]')
  const draw=mode=>{
    for(const b of buttons){
      const active=mode===b.dataset.atlasMode
      b.classList.toggle('active',active)
      b.setAttribute('aria-pressed',active)
    }
    plot(map,events,mode,points=>evidence(t('附近回合','Nearby rounds'),roundsFor(rounds,points.map(p=>p.rid))))
  }
  zoomable(map)
  for(const b of buttons)b.onclick=()=>draw(b.dataset.atlasMode)
  draw('heat')
}

const lists={
  zones:[t('区域排名','Zone ranking'),t('分母为所选技能有具名分区的回合。同一回合可进入多个分区。','Of rounds with a named zone for any selected cast. One round may cover several zones.')],
  hotspots:[t('高频布防','Repeated setups'),t('按该英雄技能有具名分区的回合计算。至少命中 2 回合。','Of rounds with a named zone for this agent and ability. At least two matching rounds.')],
  combos:[t('同回合组合','Same-round pairs'),t('按两种技能都能分区的回合计算。至少共同出现 2 回合。','Of rounds with named zones for both abilities. At least two matching rounds.')]
}

function place(p){
  if(!p.agent)return `<b>${zone(p.zone)}</b><small>${num(p.events)} ${t('次施法','casts')}</small>`
  return `<div class="atlas-skill">${avatar(p.agent,30)}<div><b>${zone(p.zone)}</b>
    <small>${safe(zh(p.agent))} · ${safe(zh(p.ability))}</small></div></div>`
}

function ranking(key,items){
  const [title,hint]=lists[key]
  const rows=items.map((item,i)=>{
    const proof=(mode,label,ids)=>`<button data-atlas="${key}" data-index="${i}" data-proof="${mode}"${ids.length?'':' disabled'}>${label} ${num(ids.length)}</button>`
    const rate=item.hits/item.n
    return `<article class="atlas-item">
      <strong>${String(i+1).padStart(2,'0')}</strong>
      <div>${item.a?place(item.a)+place(item.b):place(item)}</div>
      <div class="atlas-rate"><b>${pct(rate)}</b><small>${num(item.hits)} / ${num(item.n)} ${t('回合','rounds')}</small>${bar(rate)}</div>
      <div class="atlas-actions">
        <small>${num(item.series)} ${t('场系列赛','series')}</small>
        ${proof('hits',t('命中','Matches'),item.rids)}
        ${proof('exceptions',t('反例','Exceptions'),item.counter_rids)}
      </div>
    </article>`
  })
  return `<section class="atlas-panel atlas-list">
    <h2>${icon(key==='zones'?'target':key==='combos'?'brain':'cross')}${title}</h2>
    <p>${hint}</p>
    <div class="atlas-scroll">${rows.join('')||empty(t('当前筛选暂无符合条件的布防','No qualifying setups for these filters.'))}</div>
  </section>`
}

export function atlas(root,data,{scope,filters,change,evidence}){
  const stat=(label,value)=>`<div><small>${label}</small><b>${num(value)}</b></div>`
  root.innerHTML=`<div class="atlas">
    <div class="prep-info"><h2>${icon('defender')}${t('哨兵道具布防图','Sentinel setup atlas')}</h2>
      <p>${t('标记为敌方施法时的位置，无法确定装置落点。','Points show opposing caster positions. Actual device locations are unknown.')}</p></div>
    ${controls(data.options,filters)}
    <div class="atlas-stats">
      ${stat(t('技能施放','Casts'),data.total)}
      ${stat(t('可定位施法','Located casts'),data.located)}
      ${stat(t('缺少坐标','No coordinates'),data.unknown)}
      ${stat(t('可分区回合','Zoned rounds'),data.eligible)}
    </div>
    <div class="atlas-grid">
      ${atlasMap(t('施法位置','Caster positions'),scope.map,data.markers)}
      ${Object.keys(lists).map(key=>ranking(key,data[key])).join('')}
    </div>
  </div>`
  mountAtlasMap(root,data,evidence)
  const body=root.querySelector('.atlas')
  body.onchange=e=>{
    const {value,dataset:{choice}}=e.target
    if(choice==='window')change({window:value,hero:'',ability:'',caster:''})
    else if(choice==='hero')change({hero:value,ability:''})
    else change({[choice]:value})
  }
  body.onclick=e=>{
    const button=e.target.closest('[data-atlas]')
    if(!button)return
    const {atlas,index,proof}=button.dataset
    const item=data[atlas][index]
    const ids=proof==='hits'?item.rids:item.counter_rids
    evidence(lists[atlas][0]+' · '+(proof==='hits'?t('命中','Matches'):t('反例','Exceptions')),roundsFor(data.rounds,ids))
  }
}
