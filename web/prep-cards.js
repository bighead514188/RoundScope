import {english, zh} from './lexicon.js'
import {icon, num, pct, safe} from './ui.js'

const t = (cn,en) => english ? en : cn
const text = value => safe(t(value.zh, value.en))
const hitsLabel = t('典型回合','Key rounds')
const exceptionsLabel = t('反例','Exceptions')

function priorityLabel(priority){
  if(priority==='high') return t('高优先级','High priority')
  if(priority==='medium') return t('中优先级','Medium priority')
  return t('小样本 · 继续观察','Watch · limited sample')
}

function detail(params){
  const parts = [params.hero,params.ability].filter(Boolean).map(zh)
  if(params.patch) parts.push(t('版本 ','Patch ')+params.patch)
  return parts.length ? `<span class="prep-detail">${safe(parts.join(' · '))}</span>` : ''
}

function printExample(label,ids,rounds){
  const r = rounds.get(ids[0])
  if(!r) return ''
  const location = [r.live_start?.slice(0,10),r.opponent_name,zh(r.map_name),r.game_id,`R${r.round_no}`].filter(Boolean)
  return `<span>${label} · ${safe(location.join(' / '))}</span>`
}

function cardView(card,index,rounds){
  const {hits,n,series,rids,counter_rids,priority,map_params:params} = card
  const rate = n>0 ? hits/n : null
  const label = priorityLabel(priority)
  const coverage = t(`覆盖 ${num(series)} 场系列赛`, `Across ${num(series)} series`)
  const button = (type,symbol,title,enabled) =>
    `<button type="button" data-prep="${type}" data-index="${index}"${enabled?'':' disabled'}>${icon(symbol,16)}${title}</button>`
  return `<article class="prep-card" data-priority="${safe(priority)}">
    <div class="prep-card-head">
      <div class="prep-heading">
        <div class="prep-rank"><b>${String(index+1).padStart(2,'0')}</b>${label}</div>
        <h3>${text(card.title)}${detail(params)}</h3>
      </div>
      <div class="prep-rate">
        <strong>${pct(rate)}</strong>
        <div><b>${num(hits)} / ${num(n)} ${t('回合','rounds')}</b><small>${coverage}</small></div>
        <div class="prep-meter" aria-hidden="true"><i style="width:${pct(rate||0)}"></i></div>
      </div>
    </div>
    <div class="prep-notes">
      <div><b>${icon('cross',16)}${t('回合证据','Evidence')}</b><p>${text(card.finding)}</p></div>
      <div class="prep-counter"><b>${icon('defender',16)}${t('反制建议','Counterplay')}</b><p>${text(card.action)}</p></div>
    </div>
    ${series===1?`<small class="prep-caution">${icon('info',14)}${t('仅在一场系列赛中出现，建议结合更多比赛复核。','Seen in one series. Check more matches before committing.')}</small>`:''}
    <div class="prep-card-actions">
      ${button('map','map',t('查看地图','View map'),Object.keys(params).length)}
      ${card.kind==='operator'?button('sniper','cross',t('查狙击手','Inspect Operator'),true):''}
      ${card.kind==='setup'?button('atlas','cross',t('查布防','Inspect setup'),true):''}
      ${button('counter','brain',t('制定反制','Counterplay'),true)}
      ${button('clips','play',t('精选片段','Clips'),true)}
      ${button('hits','replay',hitsLabel,rids.length)}
      ${button('exceptions','list',exceptionsLabel,counter_rids.length)}
    </div>
    <div class="prep-print-links">${printExample(hitsLabel,rids,rounds)}${printExample(exceptionsLabel,counter_rids,rounds)}</div>
  </article>`
}

export function prepCards(data){
  if(!data.cards.length){
    const title = data.n ? t('暂无可复核的战术倾向','No clear patterns yet') : t('未找到匹配回合','No matching rounds')
    return `<div class="prep-empty">${icon('radar',36)}<h3>${title}</h3>
      <p>${t('放宽筛选条件或切换地图，查看更多对手回合。','Broaden the filters or change maps to include more opponent rounds.')}</p></div>`
  }
  const rounds = new Map(data.rounds.map(r=>[r.rid,r]))
  return `<div class="prep-cards">${data.cards.map((card,i)=>cardView(card,i,rounds)).join('')}</div>`
}
