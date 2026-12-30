import {choose,icon,num,pct,safe,zone} from './ui.js'
import {english,zh} from './lexicon.js'
import {mountClips} from './clip-player.js'

const t=(cn,en)=>english?en:cn
const text=v=>safe(t(v.zh,v.en))
const time=n=>(n<0?'−':'')+Math.abs(n)/1000+'s'
const range=clip=>`${time(clip.start_ms)} – ${time(clip.end_ms)}`
const kind=clip=>clip.hit?t('代表片段','Example'):t('反例','Exception')
const result=clip=>clip.won?t('胜','Win'):t('负','Loss')
const ordinal=i=>String(i+1).padStart(2,'0')

function heading({card,cards}){
  const choices=cards.map((c,i)=>{
    const skill=[c.map_params.hero,c.map_params.ability].filter(Boolean).map(zh)
    return [c.id,[ordinal(i),t(c.title.zh,c.title.en),...skill].join(' · ')]
  })
  return `<div class="prep-info">
    <h2>${icon('replay')}${t('智能录像精选','Smart clips')}</h2>
    ${card?choose('card',card.id,choices,t('对手情报卡','Opponent pattern')):''}
  </div>`
}

function proof(card){
  const button=(key,label,ids)=>`<button data-clip-proof="${key}"${ids.length?'':' disabled'}>${label} ${num(ids.length)}</button>`
  return `<div class="clips-pattern">
    <strong>${pct(card.n?card.hits/card.n:null)}</strong>
    <div><b>${num(card.hits)} / ${num(card.n)} ${t('对手回合','opponent rounds')} · ${num(card.series)} ${t('场系列赛','series')}</b>
      <p>${text(card.finding)}</p></div>
    <div class="clips-evidence">${button('hits',t('全部命中','All matches'),card.rids)}
      ${button('exceptions',t('全部反例','All exceptions'),card.counter_rids)}</div>
  </div>`
}

function queueItem(clip,row,i){
  return `<button data-clip-index="${i}" data-hit="${clip.hit}">
    <strong>${ordinal(i)}</strong>
    <span><b>${kind(clip)}</b> · R${row.round_no} ·
      <b class="${clip.won?'mint':'red'}">${result(clip)}</b>
      <span class="clips-reason">${text(clip.reason)}</span>
      <small>${safe(row.live_start.slice(0,10))} · vs ${safe(row.opponent_name)} · ${range(clip)}</small></span>
    ${icon('play',16)}
  </button>`
}

function description(clip,row,i,count){
  const at=clip.focus_ms??clip.start_ms
  const q=new URLSearchParams({page:'replay',team:row.team_id,map:row.map_name,side:row.side,rid:row.rid,at_ms:at})
  if(english)q.set('lang','en')
  if(clip.point&&clip.point.ability!=='operator'){
    q.set('event',clip.point.ability)
    q.set('agent',clip.point.agent)
    q.set('phase',clip.point.phase)
  }
  const focus=clip.focus_ms==null?t('观察窗','Observation window'):t('关键时刻 ','Cue at ')+time(clip.focus_ms)
  const point=clip.point
  const location=point?[safe(point.name),safe(zh(point.agent)),safe(zh(point.ability)),point.zone?zone(point.zone):''].filter(Boolean):[]
  return `<div class="clips-origin">
      <b>${i+1} / ${count} · ${kind(clip)} · R${row.round_no} · ${result(clip)}</b>
      <a data-clip-full href="/?${safe(q)}">${t('完整回放','Full replay')} ${icon('arrow',15)}</a>
    </div>
    <h3>${text(clip.reason)}</h3>
    <p>${text(clip.note)}</p>
    <small>${safe(row.team_name)} vs ${safe(row.opponent_name)} · #${safe(row.series_id)} · ${safe(row.game_id)} · ${safe(row.live_start.slice(0,10))}</small>
    <small>${clip.phase==='buy'?t('准备期','Buy phase'):t('交战期','Live')} · ${range(clip)} · ${focus}</small>
    ${location.length?`<small>${location.join(' · ')}</small>`:''}`
}

export function clips(root,data,ctx){
  const {card,clips,total_ms}=data
  const rows=new Map(data.rounds.map(row=>[row.rid,row]))
  root.innerHTML=`<div class="clips">${heading(data)}${card?proof(card):''}
    ${clips.length?`<div class="clips-grid">
      <section class="clips-main">
        <div class="clips-player"></div>
        <div class="clips-controls">
          <button class="btn" data-clip-prev>${icon('next',16)}${t('上一条','Previous')}</button>
          <button class="btn" data-clip-next>${t('下一条','Next')}${icon('next',16)}</button>
          <label><input type="checkbox" data-clip-auto checked>${t('自动连播','Autoplay next')}</label>
        </div>
        <div class="clips-current" aria-live="polite"></div>
      </section>
      <section class="clips-queue">
        <div class="clips-tally"><h2>${icon('list')}${t('播放队列','Queue')}</h2>
          <small>${clips.length} ${t('条','clips')} · ${time(total_ms)}</small></div>
        ${clips.map((clip,i)=>queueItem(clip,rows.get(clip.rid),i)).join('')}
        <small>${t('胜负均为对手视角。以屏障下降为 0 秒，负值为准备期。','Results use the opponent’s perspective. Zero marks barrier drop. Negative times precede it.')}</small>
      </section>
    </div>`:`<div class="clips-empty">${icon('replay',32)}
      <h3>${t('暂无可播放片段','No playable clips')}</h3>
      <p>${t('切换情报卡或放宽比赛筛选。','Try another pattern or broaden match filters.')}</p></div>`}
  </div>`
  const get=s=>root.querySelector(s)
  if(card){
    const filter=get('[data-choice=card]')
    filter.onchange=()=>ctx.change({card:filter.value})
    for(const b of root.querySelectorAll('[data-clip-proof]'))b.onclick=()=>{
      const ids=new Set(b.dataset.clipProof==='hits'?card.rids:card.counter_rids)
      ctx.evidence(b.textContent.trim(),data.rounds.filter(r=>ids.has(r.rid)))
    }
  }
  if(!clips.length)return

  const buttons=root.querySelectorAll('[data-clip-index]')
  const prev=get('[data-clip-prev]'),next=get('[data-clip-next]'),auto=get('[data-clip-auto]')
  let active=0
  const player=mountClips(get('.clips-player'),ctx,()=>{
    if(auto.checked&&active+1<clips.length)show(active+1,true)
  })
  function show(index,autoplay){
    if(ctx.signal?.aborted||!clips[index])return
    active=index
    const clip=clips[index],row=rows.get(clip.rid)
    buttons.forEach((button,i)=>button.setAttribute('aria-pressed',i===index))
    prev.disabled=index===0
    next.disabled=index===clips.length-1
    get('.clips-current').innerHTML=description(clip,row,index,clips.length)
    player.load(clip,row,autoplay)
  }
  prev.onclick=()=>show(active-1,true)
  next.onclick=()=>show(active+1,true)
  buttons.forEach((button,i)=>button.onclick=()=>{
    show(i,true)
    if(matchMedia('(max-width:940px)').matches)get('.clips-player').scrollIntoView({block:'start'})
  })
  show(0,false)
}
