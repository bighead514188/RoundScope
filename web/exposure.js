import {choose,icon,num,pct,safe} from './ui.js'
import {english,zh} from './lexicon.js'

const t=(cn,en)=>english?en:cn
const text=v=>safe(t(v.zh,v.en))
const split={train:t('历史发现','Discovery'),test:t('最近一场验证','Latest series')}
const priority={high:t('高优先级','High priority'),medium:t('中优先级','Medium priority'),watch:t('继续观察','Watch')}
const evidenceLabels={hits:t('命中','Matches'),exceptions:t('反例','Exceptions')}

function overview(data,{scope,filters,catalog}){
  const team=catalog.teams.find(team=>team.id===scope.team)
  const side=scope.side==='attacker'?t('进攻','Attack'):t('防守','Defense')
  const title=t('我方阵容','Our lineup')
  const value=filters.composition||''
  const choices=new Set(data.options.compositions)
  if(value)choices.add(value)
  const options=[['',t('全部阵容','All lineups')],...Array.from(choices,c=>[c,c.split('+').map(zh).join(' · ')])]
  const test=data.rounds.find(r=>r.series_id===data.holdout)
  const metric=(label,n,detail)=>`<div><small>${label}</small><b>${num(n)}</b><span>${detail}</span></div>`
  return `<div class="prep-info">
    <div><h2>${icon('radar')}${t('己方战术暴露检测','Our tactical exposure')}</h2>
    <p>${safe(team.name)} · ${safe(zh(scope.map))} · ${side} · ${t('我方对阵所有队伍','Our team vs all opponents')}</p></div>
    <div class="exposure-filter"><small>${title}</small>${choose('composition',value,options,title)}</div>
  </div>
  <div class="exposure-split">
    ${metric(t('我方回合','Our rounds'),data.own_n,`${num(data.series)} ${t('场系列赛','series')} · ${num(data.games)} ${t('个地图局','games')}`)}
    ${metric(t('历史回合','Discovery rounds'),data.train_n,t('仅用历史样本筛选并排名','Patterns ranked on history only'))}
    ${metric(t('验证回合','Validation rounds'),data.test_n,test?safe(`#${test.series_id} · ${test.opponent_name} · ${test.live_start.slice(0,10)}`):t('无独立留出场次','No independent series'))}
    ${metric(t('排除回合','Excluded rounds'),data.excluded_n,t('未参与发现或验证','Outside both samples'))}
  </div>
  ${data.own_n&&!data.holdout?`<div class="exposure-limited">${icon('info',16)}${t('独立系列赛样本不足，只展示历史观察。可尝试放宽阵容或版本筛选。','Insufficient independent series for validation. Showing history only. Try more lineups or patches.')}</div>`:''}`
}

function sample(card,index,key,lookup){
  const {n,hits,rids,counter_rids}=card[key]
  const button=(proof,ids)=>`<button data-exposure="${key}" data-index="${index}" data-proof="${proof}"${ids.length?'':' disabled'}>${evidenceLabels[proof]} ${num(ids.length)}</button>`
  const row=lookup.get(rids[0]||counter_rids[0])
  const rate=n?hits/n:null
  return `<section class="exposure-sample">
    <b>${split[key]}</b>
    <div><strong>${pct(rate)}</strong><small>${n?`${num(hits)} / ${num(n)} ${t('回合','rounds')}`:t('无合格样本','No eligible rounds')}</small></div>
    <div class="exposure-meter"><i style="width:${pct(rate||0)}"></i></div>
    <div class="exposure-proof">${button('hits',rids)}${button('exceptions',counter_rids)}</div>
    ${row?`<small class="exposure-print">${rids.length?evidenceLabels.hits:evidenceLabels.exceptions} · ${safe(row.opponent_name)} · ${safe(row.game_id)} / R${num(row.round_no)}</small>`:''}
  </section>`
}

function entry(card,index,{scope,filters},lookup){
  const {team,map,side,patch}=scope
  const params=card.map_params
  const detail=[params.hero,params.ability].filter(Boolean).map(zh).join(' · ')
  const url=new URLSearchParams({page:'map',team,map,side,patch,...filters,...params})
  if(english)url.set('lang','en')
  const status=!card.test.n?t('无法验证','Unverified'):card.test.hits?t('验证场再次出现','Seen again'):t('验证场未出现','Absent in validation')
  return `<article class="exposure-card" data-priority="${safe(card.priority)}">
    <div class="exposure-heading">
      <b>${String(index+1).padStart(2,'0')}</b>${priority[card.priority]}
      <span>${status}</span>
    </div>
    <h3>${text(card.title)} ${detail?`<small>${safe(detail)}</small>`:''}</h3>
    <p>${text(card.finding)}</p>
    <div class="exposure-comparison">${sample(card,index,'train',lookup)}${sample(card,index,'test',lookup)}</div>
    <div class="exposure-drill"><b>${icon('bolt',16)} ${t('变化训练','Variation drill')}</b>
      <p>${text(card.action)}</p>
    </div>
    <div class="exposure-foot">
      <small>${t('合计命中','Total matches')} ${num(card.hits)} / ${num(card.n)} · ${num(card.series)} ${t('场系列赛','series')}</small>
      ${Object.keys(params).length?`<a data-exposure-map data-index="${index}" href="/?${safe(url)}">${icon('map',15)}${t('查看我方地图','Our map')}${icon('arrow',14)}</a>`:''}
    </div>
  </article>`
}

export function exposure(root,data,ctx){
  const lookup=new Map(data.rounds.map(r=>[r.rid,r]))
  const message=data.own_n?t('尚未发现可复核的重复习惯','No repeated patterns to review yet'):t('无法找到匹配的己方回合','No matching rounds for our team')
  root.innerHTML=`<div class="exposure">${overview(data,ctx)}
    ${data.cards.length?`<div class="prep-info"><h2>${t('习惯暴露排名','Recurring patterns')}</h2>
      <p>${t('排名依据历史样本，优先级结合验证结果。重复出现无法证明对手已识别。','History sets the order. Priority also considers validation. Repetition alone cannot show what opponents noticed.')}</p>
    </div><div class="exposure-ranking">${data.cards.map((card,i)=>entry(card,i,ctx,lookup)).join('')}</div>`:
      `<div class="exposure-empty">${icon('radar',30)}<h3>${message}</h3><p>${t('切换地图、阵营或放宽筛选。','Try a different map, side or broader filters.')}</p></div>`}
  </div>`
  root.querySelector('select[data-choice=composition]').onchange=e=>ctx.change({composition:e.target.value})
  root.querySelector('.exposure').onclick=e=>{
    const button=e.target.closest('[data-exposure]')
    if(!button)return
    const {exposure:key,index,proof}=button.dataset
    const card=data.cards[index], part=card[key]
    const ids=new Set(proof==='hits'?part.rids:part.counter_rids)
    const label=[t(card.title.zh,card.title.en),split[key],evidenceLabels[proof]].join(' · ')
    ctx.evidence(label,data.rounds.filter(r=>ids.has(r.rid)))
  }
}
