import {safe, icon, zone, pct} from './ui.js'
import {english, zh} from './lexicon.js'
import {newPlan,savePlan} from './board-store.js'

const t=(zh,en)=>english?en:zh
const colors={A:'#55efc4',B:'#6ebaff'}
const layers={setup:t('准备期哨兵','Pre-round setups'),utility:t('交战技能','Live utility'),operator:t('开局持狙者','Starting holders')}
const periods={early:'0–10s',opening:'0–20s',middle:'20–40s'}
const rate=r=>r.n?pct(r.hits/r.n):'—'
const count=r=>r.n?`${r.hits} / ${r.n}`:t('无样本','No sample')
const busiest=r=>r.segments.reduce((best,s,i,all)=>s.hits>all[best].hits?i:best,0)
const topLayer=r=>Object.keys(layers).sort((a,b)=>r.layers[b].hits-r.layers[a].hits)[0]

function advice(r){
  if(!r.n)return t('暂无可定位样本，请换一组条件再评估。','Change filters to find eligible rounds.')
  if(!r.hits)return t('未发现邻近记录，仍需侦查视野盲区。','No nearby observations. Check blind spots before advancing.')
  return {
    setup:t('先从掩体后排查入口装置，安排队友架住反拉。','Check entry traps from cover with a teammate watching for a swing.'),
    utility:t('保留一轮技能，等对方第一波释放后再双人推进。','Keep a utility charge in reserve. Advance together after the first wave.'),
    operator:t('先封长枪线并确认持狙者动向，再交替探身。','Block the long angle and check the holder’s movement before peeking in pairs.')
  }[topLayer(r)]
}

export function routePlan(scope,letter,path,r,radius,window){
  const name=`${t('路线','Route')} ${letter} · ${zh(scope.map)}`
  const plan=newPlan(scope.map,name)
  const [[x,y],...points]=path.map(p=>p.map(v=>Math.round(v*1000)))
  const items=[{kind:'arrow',x,y,points,color:colors[letter],width:6}]
  const index=busiest(r)
  if(r.hits>0){
    const [a,b]=path.slice(index,index+2)
    items.push({kind:'pin',x:Math.round((a[0]+b[0])*500),y:Math.round((a[1]+b[1])*500),width:3,color:'#ffb267'})
  }
  const side=scope.side==='attacker'?t('进攻','Attack'):t('防守','Defense')
  const note=[`${side} · ${periods[window]} · ±${radius}m · ${r.length_m.toFixed(1)}m`,
    `${t('邻近回合','Nearby rounds')} ${count(r)} · ${rate(r)}`,
    r.hits&&`${t('重点复查路段','Review segment')} ${index+1} · ${count(r.segments[index])}`,
    advice(r),t('标记表示路段中点。频率不代表死亡概率。','Pin marks a segment midpoint. Frequency is not a death probability.')].filter(Boolean).join('\n')
  plan.steps=[{title:name,note,items}]
  return plan
}

function proof(r){
  return `<div class="route-proof">
    <button data-proof="hits" ${r.hits?'':'disabled'}>${t('命中','Hits')} ${r.hits}</button>
    <button data-proof="exceptions" ${r.counter_rids.length?'':'disabled'}>${t('反例','Exceptions')} ${r.counter_rids.length}</button>
  </div>`
}
function panel(letter,r){
  const segment=busiest(r)
  return `<article data-route="${letter}" style="--route:${colors[letter]}">
    <div class="route-line"><h2>${t('路线','Route')} ${letter}</h2>
      <small>${r.length_m.toFixed(1)} m · ${r.series} ${t('场命中系列赛','series with hits')}</small></div>
    <div class="route-line"><strong>${rate(r)}</strong><span>${count(r)} ${t('回合','rounds')}</span>${proof(r)}</div>
    <div class="route-meter"><i style="width:${pct(r.n?r.hits/r.n:0)}"></i></div>
    ${Object.entries(layers).map(([key,label])=>{
      const item=r.layers[key]
      return `<div class="route-line" data-layer-row="${key}"><span>${label}</span><b>${count(item)}</b>${proof(item)}</div>`
    }).join('')}
    <p>${advice(r)}</p>
    <details open><summary>${t('逐段复查','Review by segment')}</summary>
    ${r.segments.map((s,i)=>`<div class="route-line" data-section="${i}">
      <button data-segment="${i}" class="${i===segment&&r.hits?'route-peak':''}">${i+1} · ${s.zone?zone(s.zone):s.length_m.toFixed(1)+' m'} ${icon('cross',13)}</button>
      <b>${count(s)}</b>${proof(s)}</div>`).join('')}</details>
    <button class="btn" data-route-board>${t('发送到战术板','Send to board')} ${icon('arrow',14)}</button>
    <small role="alert"></small>
  </article>`
}
function compare({A,B}){
  if(!A||!B||!A.n)return ''
  const delta=A.hits-B.hits
  const label=delta>0?'B':'A'
  const value=Math.abs(delta)
  return `<div class="route-delta">${delta?
    t(`路线 ${label} 少遇到 ${value} 个邻近回合，差 ${(value/A.n*100).toFixed(1)} 个百分点。`,
      `Route ${label} has ${value} fewer nearby rounds, a ${(value/A.n*100).toFixed(1)} point difference.`):
    t('两条路线的邻近回合数相同。','Both routes have the same nearby round count.')}
    <small>${t(`仅 A 命中 ${A.rids.filter(id=>!B.rids.includes(id)).length} · 仅 B 命中 ${B.rids.filter(id=>!A.rids.includes(id)).length}`,
       `A only ${A.rids.filter(id=>!B.rids.includes(id)).length} · B only ${B.rids.filter(id=>!A.rids.includes(id)).length}`)}</small></div>`
}

// Cancel old requests without retaining detached maps or registering a listener per edit.
const pending=new WeakMap()
export async function assess(root,ctx,data,paths,radius,onSegment){
  pending.get(root)?.abort()
  root.onclick=null
  const routes=Object.fromEntries(Object.entries(paths).filter(([,p])=>p.length>=2).map(([k,p])=>[k,p.map(xy=>[...xy])]))
  if(!Object.keys(routes).length){
    root.innerHTML=`<div class="route-tip">${icon('map',28)}<h2>${t('画出第一条路线','Draw your first route')}</h2>
      <p>${t('在地图点出起点、转角和终点。至少两点即可查看沿途记录，画出 B 线可比较两条路线。','Mark a start, turns and destination. Use at least two points. Draw route B for a comparison.')}</p></div>`
    return
  }
  const controller=new AbortController()
  pending.set(root,controller)
  const cancel=()=>controller.abort()
  ctx.signal.addEventListener('abort',cancel,{once:true})
  root.innerHTML=`<p>${t('正在核对沿途回合…','Checking nearby rounds…')}</p>`
  const scope={...ctx.scope,window:data.window}
  try{
    const resp=await fetch('/api/routes/evaluate',{method:'POST',signal:controller.signal,
      headers:{'Content-Type':'application/json'},body:JSON.stringify({scope,paths:routes,radius})})
    if(!resp.ok)throw new Error()
    const {results}=await resp.json()
    if(controller.signal.aborted)return
    root.innerHTML=`<div class="route-explain"><h2>${t('沿途历史记录','Nearby observations')}</h2>
      <p>${t(`对手 ${data.n} 回合中 ${data.eligible} 回合有定位。统计距路线 ${radius} 米内的独立回合，各类分母独立。`,
        `${data.eligible} of ${data.n} rounds have locations. Unique rounds within ${radius} m, with separate samples per layer.`)}</p>
      <small>${t('只反映历史位置重合，不代表死亡概率。未考虑墙体、高低差和视线。','Historical overlap only. No death probability, wall, height or sightline modeling.')}</small>
      ${data.eligible<10?`<small class="route-peak">${t('定位样本不足 10 回合，请谨慎解读。','Fewer than 10 located rounds. Review carefully.')}</small>`:''}</div>`+
      compare(results)+Object.keys(routes).map(k=>panel(k,results[k])).join('')
    root.onclick=e=>{
      const button=e.target.closest('button')
      if(!button)return
      const article=button.closest('[data-route]')
      const letter=article.dataset.route,r=results[letter]
      const key=button.closest('[data-layer-row]')?.dataset.layerRow
      const i=button.closest('[data-section]')?.dataset.section
      if(button.dataset.proof){
        const item=key?r.layers[key]:i!=null?r.segments[i]:r
        const ids=new Set(button.dataset.proof==='hits'?item.rids:item.counter_rids)
        ctx.evidence(`${letter} · ${key?layers[key]:i!=null?'#'+(+i+1):''} ${button.textContent.trim()}`,data.rounds.filter(r=>ids.has(r.rid)))
      }else if(i!=null)onSegment?.(letter,+i)
      else if(button.hasAttribute('data-route-board')){
        try{
          const plan=routePlan(scope,letter,routes[letter],r,radius,data.window)
          savePlan(plan)
          const q=new URLSearchParams({map:scope.map,id:plan.id,back:location.pathname+location.search})
          if(english)q.set('lang','en')
          location.href='/board.html?'+q
        }catch{
          article.querySelector('[role=alert]').textContent=t('保存失败，请检查浏览器存储。','Check browser storage and try again.')
        }
      }
    }
  }catch{
    if(!controller.signal.aborted)root.innerHTML=`<p>${t('无法评估，请检查路线是否有重复点，或稍后重试。','Check for repeated points or retry later.')}</p>`
  }finally{
    ctx.signal.removeEventListener('abort',cancel)
  }
}
