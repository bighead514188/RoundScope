import {avatar,bar,buyNames,choose,empty,icon,num,pct,safe,zone} from './ui.js'
import {english,zh} from './lexicon.js'
import {atlasMap,mountAtlasMap} from './atlas.js'

const t=(cn,en)=>english?en:cn
const buy=key=>english?zh(key):buyNames[key]
const windows={opening:'0 – 20s',middle:'20 – 40s'}
const ratio=({hits,n})=>pct(n?hits/n:null)
const titles={
  overall:t('开局冥驹','Starting Operator'),
  switches:t('单狙责任换人','Operator role changes'),
  movement:t('前 20 秒位移','First 20s displacement'),
  zones:t('区域风险','Zone exposure'),
  owners:t('开局持狙选手','Starting holders'),
  economy:t('经济倾向','Buy tendencies')
}

function controls({heroes,casters,buys,times},filters){
  const select=(key,label,choices)=>{
    const current=filters[key]||choices[0][0]
    if(!choices.some(([k])=>k===current))choices.push([current,current])
    return `<div><small>${label}</small>${choose(key,current,choices,label)}</div>`
  }
  return `<div class="atlas-filters">
    ${select('window',t('观察时间','Time window'),[...Object.entries(windows),...times.map(sec=>[String(sec),sec+'s'])])}
    ${select('hero',t('英雄','Agent'),[['',t('全部英雄','All agents')],...heroes.map(h=>[h,zh(h)])])}
    ${select('caster',t('选手','Player'),[['',t('全部选手','All players')],...casters.map(p=>[p.id,p.name])])}
    ${select('buy',t('敌方装备','Opponent buy'),[['',t('全部装备档','All buys')],...buys.map(b=>[b,buy(b)])])}
  </div>`
}

function actions(key,index,item){
  const button=(type,label,ids)=>`<button data-sniper="${key}" data-index="${index}" data-proof="${type}"${ids.length?'':' disabled'}>${label} ${num(ids.length)}</button>`
  return `<div class="atlas-actions">${key==='switches'?
    button('before',t('换人前','Before'),item.before)+button('after',t('换人后','After'),item.after):
    button('hits',t('命中','Matches'),item.rids)+(item.counter_rids?button('exceptions',t('反例','Exceptions'),item.counter_rids):'')}</div>`
}

function summary(key,item,hint){
  return `<section class="atlas-panel sniper-summary">
    <h2>${icon(key==='overall'?'cross':'profiles')}${titles[key]}</h2>
    <div><strong>${ratio(item)}</strong>${num(item.hits)} / ${num(item.n)}</div>
    ${actions(key,0,item)}
    <p>${hint}</p>
  </section>`
}

function periods(data){
  return `<div class="sniper-periods">${data.periods.map(p=>{
    const lead=p.zones[0]
    return `<button data-period="${safe(p.window)}" aria-pressed="${data.window===p.window}">
      <b>${windows[p.window]} ${icon('arrow',15)}</b>
      <span>${lead?zone(lead.zone):t('暂无具名区域','No named zone')}</span>
      <small>${lead?`${lead.hits}/${lead.n} ${t('回合','rounds')} · ${ratio(lead)}`:'—'}</small>
    </button>`
  }).join('')}</div>`
}

function displacement(m){
  const directions={forward:t('前移','Forward'),back:t('后撤','Back'),steady:t('变化较小','Small shift')}
  return `<section class="atlas-panel sniper-move">
    <h2>${icon('arrow')}${titles.movement} · ${num(m.n)} ${t('人次','holder samples')}</h2>
    <div class="atlas-actions">${Object.entries(directions).map(([key,label])=>
      `<button data-sniper="movement" data-proof="${key}_rids" data-index="0"${m[key]?'':' disabled'}>
        ${label} ${num(m[key])} · ${pct(m.n?m[key]/m.n:null)} ${icon('replay',14)}
      </button>`).join('')}</div>
    <p>${t('仅比较同一开局持狙选手在 0 秒和 20 秒都存活且可定位的回合。沿敌方出生点到我方出生点的轴线，前后位移达到 5 米计为前移或后撤。位移无法表明战术意图。',
      'Requires a live, located holder at both 0s and 20s. A shift of at least 5 m along the axis from their spawn to ours counts as forward or back. Movement alone cannot establish intent.')}</p>
  </section>`
}

function label(key,row){
  if(key==='owners')return `<div class="atlas-skill">${avatar(row.agent,32)}<div><b>${safe(row.name)}</b><small>${safe(zh(row.agent))}</small></div></div>`
  return `<b>${key==='zones'?zone(row.zone):safe(buy(row.buy))}</b>`
}

function table(key,items,hint,extra=''){
  const rows=items.map((row,index)=>`<article class="sniper-row">
    ${label(key,row)}
    <div class="atlas-rate"><b>${ratio(row)}</b> <small>${num(row.hits)} / ${num(row.n)}</small>${bar(row.n?row.hits/row.n:0)}</div>
    ${actions(key,index,row)}
  </article>`)
  return `<section class="atlas-panel atlas-list">
    <h2>${icon(key==='zones'?'target':key==='owners'?'profiles':'data')}${titles[key]}</h2>
    <p>${hint}</p>${extra}
    <div class="atlas-scroll">${rows.join('')||empty(t('无符合条件的记录','No matching records'))}</div>
  </section>`
}

export function sniper(root,data,{scope,filters,change,evidence}){
  const overall={...data,n:data.known}
  const summaryFields={overall,switches:data.switches,movement:data.movement}
  const stats=[[t('持有人切片','Holder samples'),data.total],[t('可定位','Located'),data.located],
    [t('已阵亡','Dead'),data.dead],[t('位置未知','Unknown'),data.unknown]]
  root.innerHTML=`<div class="sniper">
    <div class="prep-info"><h2>${icon('cross')}${t('狙击手威胁地图','Sniper threat map')}</h2>
      <p>${t('仅追踪开局持狙选手的位置，无法确认视角、架枪方向或后续持枪状态。','Tracks starting holders only. Sightlines, aim and later weapon possession are unknown.')}</p></div>
    ${controls(data.options,filters)}
    <div class="atlas-grid">
      ${summary('overall',overall,t('按全队背包已知的回合计算，排除背包缺失回合 ','Among rounds with complete team inventories. Excluded rounds · ')+num(data.n-data.known))}
      ${summary('switches',data.switches,t('同一地图局同阵营、连续两回合均为单狙时，开局持有人发生变化。','Holder changed between consecutive single-Operator rounds in the same game and side.'))}
    </div>
    ${!data.hits||!data.sampled?`<div class="sniper-empty">${empty(!data.hits?
      t('当前筛选暂无已确认的开局持狙回合。','No confirmed starting Operator in these rounds.'):
      t('当前数据未采集此时段的位置。','Position samples are unavailable for this time window.'))}</div>`:''}
    <div class="atlas-stats">${stats.map(([k,v])=>`<div><small>${k}</small><b>${num(v)}</b></div>`).join('')}</div>
    <div class="atlas-grid">
      ${atlasMap(t('持有人位置','Holder positions'),scope.map,data.markers)}
      ${table('zones',data.zones,t('比较两个时段最常出现的区域。下表按所选时段有具名区域的回合计算，每区每回合计一次。','Compare the leading zone in each window. The list counts each zone once per round with a named location in the selected window.'),periods(data))}
      ${table('owners',data.owners,t('按开局持狙人次计算。多人持狙时分别计入。','Share of starting holders. Multiple holders count separately.'))}
      ${table('economy',data.economy,t('各装备档中，已知全员背包的回合有多少以冥驹开局。','Starting Operator frequency by buy tier among rounds with complete team inventories.'))}
    </div>
    ${displacement(data.movement)}
  </div>`
  mountAtlasMap(root,data,evidence)
  const body=root.querySelector('.sniper')
  body.onchange=e=>change({[e.target.dataset.choice]:e.target.value})
  body.onclick=e=>{
    const button=e.target.closest('[data-sniper],[data-period]')
    if(!button)return
    const {sniper:key,index,proof,period}=button.dataset
    if(period)return change({window:period})
    const item=summaryFields[key]||data[key][index]
    const ids=new Set(item[{hits:'rids',exceptions:'counter_rids'}[proof]||proof])
    evidence(titles[key]+' · '+button.textContent.trim(),data.rounds.filter(r=>ids.has(r.rid)))
  }
}
