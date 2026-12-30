import {choose,icon,num,pct,safe,zone} from './ui.js'
import {english,zh} from './lexicon.js'
import {glyph} from './board-icons.js'
import {radar,zoomable} from './radar.js'
import {coachSettings,echoesKey} from './coach-settings.js'
import {openStrategy} from './counter-board.js'

const t=(cn,en)=>english?en:cn
const lang=english?'en':'zh'
const label=v=>t(v.zh,v.en)
const cardName=c=>[label(c.title),...[c.map_params.hero,c.map_params.ability].filter(Boolean).map(zh)].join(' · ')
const planId=i=>i===0?'A':'B'
const source=local=>local?t('本地模型','Local model'):t('外部模型','External model')

function filters(data){
  const field=(key,title,value,options)=>`<div><small>${title}</small>${choose(key,value,options,title)}</div>`
  return `<div class="counter-filters">
    ${field('card',t('对手习惯','Opponent pattern'),data.card.id,data.cards.map((c,i)=>[c.id,`${i+1}. ${cardName(c)}`]))}
    ${field('composition',t('我方阵容','Our lineup'),data.composition,data.compositions.length?
      data.compositions.map(c=>[c,c.split('+').map(zh).join(' · ')]):[['',t('暂无我方历史阵容','No recorded lineup')]])}
  </div>`
}

function observations({card,focus,side},scope){
  const url=new URLSearchParams({page:'map',team:scope.opponent,map:scope.map,side,patch:scope.patch,...card.map_params})
  if(english)url.set('lang','en')
  return `<section class="counter-panel counter-evidence">
    <h2>${icon('cross')}${safe(cardName(card))}</h2>
    <div class="counter-rate"><strong>${pct(card.n?card.hits/card.n:null)}</strong>
      ${num(card.hits)} / ${num(card.n)} ${t('回合','rounds')} · ${num(card.series)} ${t('场系列赛','series')}</div>
    <p>${safe(label(card.finding))}</p>
    <div class="counter-links">
      <button class="btn" data-counter-proof="hits"${card.rids.length?'':' disabled'}>${icon('replay',15)}${t('典型回合','Examples')}</button>
      <button class="btn" data-counter-proof="exceptions"${card.counter_rids.length?'':' disabled'}>${t('反例','Exceptions')} ${num(card.counter_rids.length)}</button>
      ${Object.keys(card.map_params).length?`<a class="btn" href="/?${safe(url)}">${icon('map',15)}${t('对手地图','Opponent map')}</a>`:''}
    </div>
    ${focus?`${radar(scope.map,[])}
      <button data-counter-proof="focus">${icon('play',14)}${zone(focus.zone)} · ${t('回看定位回合','Review source round')}</button>
      <small>${t('圆点是对手施法者或开局持狙人的观测位置。道具落点、行动路线与视角未知。',
        'Point marks an observed caster or starting holder. Landing locations, routes and sightlines are unknown.')}</small>`:
      `<small>${t('暂无可靠位置，预案仅提供文字步骤。','No reliable position. This plan uses text steps only.')}</small>`}
  </section>`
}

function strategy(plan,ai){
  return `${ai?`<div class="counter-output"><b>AI · ${source(ai.local)} · ${safe(ai.model)}</b>
    <p>${safe(ai.brief)}</p><small>${t('AI 口令需结合回放核实。','Verify AI calls against the replay.')}</small></div>`:''}
  ${plan.steps.map((step,i)=>`<article class="counter-step">
    <strong>0${i+1}</strong>
    <div><h3>${glyph(step.utility,17)}${safe(label(step.title))}</h3>
      <p>${safe(label(step.note))}</p>
      ${ai?`<p class="counter-call">${t('AI 口令','AI call')} · ${safe(ai.calls[i])}</p>`:''}
    </div>
  </article>`).join('')}`
}

function coach(panel,scope,signal,select){
  const get=s=>panel.querySelector(s)
  const run=get('[data-counter-ai]'),retry=get('[data-counter-retry]'),cancel=get('[data-counter-cancel]')
  const info=get('.counter-info'),error=get('.counter-error')
  let settings,pending
  const params=()=>settings?.payload(lang,{scope})
  function display(){
    const model=settings?.selected
    retry.hidden=!!pending||!!model?.ready
    run.disabled=!!pending||!params()
    cancel.hidden=!pending
    if(pending)return
    info.textContent=!model?'':!model.ready?t('模型未就绪，仍可使用本地规则预案。','Model unavailable. Local rule plans remain available.'):
      settings.provider==='custom'?t('外部 API 需明确授权。','External API requires consent.'):source(model.local)+' · '+model.model
  }
  function stop(){
    pending?.abort()
    pending=null
    settings?.lock(false)
    settings?.busy(false)
    display()
  }
  signal?.addEventListener('abort',()=>{stop();settings?.dispose()},{once:true})
  cancel.onclick=stop
  run.onclick=()=>request('counter')
  retry.onclick=()=>request('status')
  async function request(kind){
    if(pending||signal?.aborted)return
    const check=kind==='status',test=kind==='test'
    const body=check?null:test?settings.payload(lang):params()
    if(!check&&!body)return
    if(body)delete body.rid
    if(kind==='counter')select(null)
    const controller=pending=new AbortController()
    const timeout=setTimeout(()=>controller.abort(),check?12000:test?60000:185000)
    const model=settings?.selected
    settings?.lock(true)
    settings?.busy(true)
    if(settings)settings.feedback.textContent=''
    error.textContent=''
    display()
    info.textContent=check?t('检查模型…','Checking model…'):test?t('测试连接…','Testing connection…'):t('正在生成口令，最多约 3 分钟。','Generating calls. Allow up to 3 minutes.')
    try{
      const response=await fetch('/api/coach/'+kind,{
        signal:controller.signal,cache:'no-store',redirect:'error',
        ...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
      })
      const result=await response.json()
      if(pending!==controller||!panel.isConnected)return
      if(!response.ok||echoesKey(result,body?.api?.key))throw new Error()
      if(check){
        if(result.local!==true||typeof result.ready!=='boolean')throw new Error()
        settings?.dispose()
        settings=coachSettings(get('.coach-config'),result,()=>{error.textContent='';select(null);display()})
        get('#coach-test').onclick=()=>request('test')
        return
      }
      if(result.model!==model.model||typeof result.local!=='boolean'||result.local!==model.local||
         (result.provider!=null&&result.provider!==settings.provider))throw new Error()
      if(test){
        if(result.ok!==true)throw new Error()
        settings.feedback.dataset.ok='true'
        settings.feedback.textContent=t('连接成功','Connection successful')+' · '+result.model
        return
      }
      const {plan,brief,calls,local}=result
      if(![0,1].includes(plan)||!Array.isArray(calls)||calls.length!==3||
        ![brief,result.model,...calls].every(s=>typeof s==='string'&&s.trim()))throw new Error()
      select({plan,brief,calls,model:result.model,local})
    }catch{
      if(pending!==controller||!panel.isConnected)return
      const message=t('未得到有效响应，请检查模型后重试。本地规则预案仍可使用。','No valid response. Check the model and retry. Rule plans are still available.')
      if(test){
        settings.feedback.dataset.ok='false'
        settings.feedback.textContent=message
      }else error.textContent=message
    }finally{
      clearTimeout(timeout)
      if(pending===controller)stop()
    }
  }
  request('status')
}

export function counter(root,data,ctx){
  if(!data.card){
    root.innerHTML=`<div class="counter-empty">${icon('radar',30)}<h3>${t('暂无支持预案的对手习惯','No patterns available to counter')}</h3>
      <p>${t('尝试切换阵营或放宽版本筛选。','Try another side or more patches.')}</p></div>`
    return
  }
  root.innerHTML=`<div class="counter">
    <div class="prep-info"><h2>${icon('defender')}${t('反制预案','Counterplans')}</h2>
      <p>${t('默认使用本地规则。AI 仅在手动请求后生成口令。','Local rules by default. AI calls are generated only on request.')}</p></div>
    ${filters(data)}
    <div class="counter-grid">
      ${observations(data,ctx.scope)}
      <div>
        <section class="counter-panel">
          <h2>${glyph('board')}${t('本地规则预案','Local rule plans')}</h2>
          <div class="counter-choices">${data.plans.map((p,i)=>`<button data-counter-plan="${i}"><b>${planId(i)}</b>${safe(label(p.title))}</button>`).join('')}</div>
          <div class="counter-steps"></div>
          <button class="btn" data-counter-board>${glyph('board')}${t('发送到战术板','Send to board')}${icon('arrow',15)}</button>
          <small class="counter-board-error" role="alert"></small>
        </section>
        <section class="counter-panel counter-coach">
          <h2>${icon('brain')}${t('AI 选案与口令','AI plan selection & calls')}</h2>
          <small>${t('模型仅接收赛前摘要与可用英雄技能。外部服务需手动选择并授权。','Models receive only a pre-match summary and available abilities. External use requires opt-in.')}</small>
          <div class="coach-config"></div>
          <small class="counter-info" role="status"></small>
          <div class="counter-links">
            <button class="btn" data-counter-ai disabled>${t('生成 AI 口令','Generate AI calls')}</button>
            <button class="btn" data-counter-retry hidden>${t('重新检查','Check again')}</button>
            <button class="btn" data-counter-cancel hidden>${t('停止等待','Stop waiting')}</button>
          </div>
          <small class="counter-error" role="alert"></small>
        </section>
      </div>
    </div>
  </div>`
  const get=s=>root.querySelector(s)
  const {card,focus}=data
  if(focus){
    const pin=document.createElement('i')
    pin.className='counter-pin'
    pin.style.left=focus.xy[0]*100+'%'
    pin.style.top=focus.xy[1]*100+'%'
    get('.pieces').append(pin)
    zoomable(get('.radar'))
  }
  for(const select of root.querySelectorAll('[data-choice]'))select.onchange=()=>ctx.change({[select.dataset.choice]:select.value})
  for(const button of root.querySelectorAll('[data-counter-proof]'))button.onclick=()=>{
    const type=button.dataset.counterProof
    const ids=new Set(type==='focus'?[focus.rid]:type==='hits'?card.rids:card.counter_rids)
    ctx.evidence(button.textContent.trim(),data.rounds.filter(r=>ids.has(r.rid)))
  }
  let active=0,ai=null
  const selectedAI=()=>ai?.plan===active?ai:null
  const board=get('[data-counter-board]')
  function draw(){
    for(const b of root.querySelectorAll('[data-counter-plan]')){
      const i=Number(b.dataset.counterPlan)
      b.setAttribute('aria-pressed',i===active)
      b.classList.toggle('with-ai',ai?.plan===i)
      b.onclick=()=>{active=i;draw()}
    }
    get('.counter-steps').innerHTML=strategy(data.plans[active],selectedAI())
    get('.counter-board-error').textContent=''
  }
  board.onclick=async()=>{
    board.disabled=true
    try{await openStrategy(ctx.scope,data,active,selectedAI())}
    catch{get('.counter-board-error').textContent=t('未能打开战术板，请检查浏览器存储后重试。','Could not open the board. Check browser storage and retry.')}
    finally{board.disabled=false}
  }
  draw()
  coach(get('.counter-coach'),{...ctx.scope,card:card.id,composition:data.composition},ctx.signal,result=>{
    ai=result
    if(ai)active=ai.plan
    draw()
    if(ai)get('.counter-output').scrollIntoView({block:'nearest'})
  })
}
