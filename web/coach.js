import {safe,icon} from './ui.js'
import {english,zh} from './lexicon.js'
import {suspendReplay} from './replay.js'
import {editor} from './notes.js'
import {coachSettings,echoesKey} from './coach-settings.js'

const lang=english?'en':'zh'
const tr=(cn,en)=>english?en:cn
const scopes={round:tr('本回合','Round'),map:tr('本地图局','This map'),series:tr('整场系列赛','Series')}
const heading=tr('AI 教练','AI coach')
const invalid=tr('分析内容与请求不符，请重试。','The report did not match this request. Please retry.')
const retry=tr('重试','Retry')
const origin=r=>safe(zh(r.map_name))+' · R'+safe(r.round_no)
const modelLabel=m=>(m.local?tr('本地模型','Local model'):tr('远程模型','Remote model'))+' · '+safe(m.model)
const setup=tr('Windows 请运行 <code>.\\tools\\SetupCoach.ps1</code>，或按 <code>docs/ai-coach.md</code> 配置模型。',
  'On Windows run <code>.\\tools\\SetupCoach.ps1</code> or configure a model using <code>docs/ai-coach.md</code>.')

const hasText=value=>typeof value==='string'&&value.trim().length>0
export function coachReport(report,scope,round){
  if(report.scope!==scope||report.lang!==lang||String(report.series_id)!==String(round.series_id)||
    report.team!==round.team_name||report.opponent!==round.opponent_name||
    !Number.isInteger(report.rounds)||report.rounds<1||!Number.isInteger(report.maps)||report.maps<1||
    ![report.summary,report.drill,report.model].every(hasText)||typeof report.local!=='boolean'||
    !Array.isArray(report.findings)||!report.findings.length||!Array.isArray(report.limitations))throw new Error(invalid)
  const refs=[]
  const cards=report.findings.map((item,i)=>{
    if(![item.title,item.diagnosis,item.adjustment].every(hasText)||!Array.isArray(item.refs)||!item.refs.length)
      throw new Error(invalid)
    const links=item.refs.map(ref=>{
      if(![ref.rid,ref.fact,ref.map_name].every(hasText)||!Number.isInteger(ref.round_no)||
        ref.elapsed_ms!=null&&!Number.isFinite(ref.elapsed_ms)||
        scope==='round'&&ref.rid!==round.rid||scope!=='series'&&ref.map_name!==round.map_name)throw new Error(invalid)
      const time=ref.elapsed_ms==null?'':' · '+Math.max(0,ref.elapsed_ms)/1000+'s'
      return `<button type="button" data-coach-ref="${refs.push(ref)-1}">
        <b>${icon('play',13)} ${origin(ref)}${time}</b><span>${safe(ref.fact)}</span></button>`
    }).join('')
    return `<article><h3><em>${String(i+1).padStart(2,'0')}</em>${safe(item.title)}</h3>
      ${hasText(item.observation)?`<p class="coach-observed"><b>${tr('数据事实','Observed')}</b> ${safe(item.observation)}</p>`:''}
      <p class="coach-read"><b>${tr('教练判断 · 待回放核实','Coach read · Verify on replay')}</b> ${safe(item.diagnosis)}</p>
      <p class="coach-adjust"><b>${tr('调整建议','Adjustment')}</b> ${safe(item.adjustment)}</p>
      ${hasText(item.check)?`<p class="coach-read"><b>${tr('回看时确认','Check on replay')}</b> ${safe(item.check)}</p>`:''}
      <small>${tr('回放证据','Replay evidence')}</small>${links}</article>`
  }).join('')
  const sample=english?`${report.maps} map${report.maps===1?'':'s'} · ${report.rounds} round${report.rounds===1?'':'s'}`:
    `${report.maps} 个地图局 · ${report.rounds} 个回合`
  const context=typeof report.context==='string'?report.context.trim():''
  return {refs,html:`<div class="coach-summary">
    <b>${scopes[scope]} · ${sample}</b><p>${tr('优先练习','Practice first')}　${safe(report.summary)}</p>
    <small>${modelLabel(report)}${report.cached?tr(' · 缓存结果',' · Cached'):''}</small>
    ${context?`<details><summary>${tr('查看统计依据','Review underlying statistics')}</summary><p>${safe(context)}</p></details>`:''}</div>
    ${cards}<section><h3>${tr('训练安排','Practice drill')}</h3><p>${safe(report.drill)}</p></section>
    <section><h3>${tr('分析限制','Limitations')}</h3>
      <p>${tr('AI 建议需结合回放核实。','Verify AI suggestions against replay evidence.')}</p>
      ${report.limitations.map(t=>`<p>${safe(t)}</p>`).join('')}</section>`}
}

export function matchesEvidence(record,round,scope,ref){
  return record.rid===ref.rid&&record.round_no===ref.round_no&&record.map_name===ref.map_name&&
    record.team_id===round.team_id&&record.series_id===round.series_id&&
    (scope==='series'||record.game_id===round.game_id&&record.session_no===round.session_no)&&
    (scope!=='round'||record.rid===round.rid)
}

// Each replay owns one session. Evidence replaces the playback pane only. The
// report always belongs to the original round, never to a linked sample.
export function mountCoach(dialog,rid,data,render,loadReplay){
  const round=data.round,body=dialog.querySelector('.body')
  const bar=dialog.querySelector('.modal-top')
  const parentBack=bar.querySelector('[data-act=back]')
  bar.querySelector('[data-act=close]').insertAdjacentHTML('beforebegin',`
    <button id="coach-return" type="button" hidden>${icon('back',15)}${tr('返回原回合','Original round')}</button>
    <button id="coach-toggle" type="button" aria-controls="coach" aria-expanded="false">${icon('brain',16)}${heading}</button>`)
  const toggle=bar.querySelector('#coach-toggle'),restore=bar.querySelector('#coach-return')
  const panel=document.createElement('aside')
  panel.id='coach'
  panel.hidden=true
  panel.innerHTML=`<div class="coach-head">
    <strong>${safe(round.team_name)} vs ${safe(round.opponent_name)}</strong>
    <small>${tr('分析起点','Origin')} · ${origin(round)} · ${tr('系列赛','Series')} ${safe(round.series_id)}</small>
    <div class="coach-scopes">${Object.entries(scopes).map(([k,v])=>
      `<button type="button" data-coach-scope="${k}">${v}</button>`).join('')}</div>
    <small>${tr('按所选范围分析全部有效样本，不受工作台筛选影响。','Uses all eligible rounds in scope, regardless of workspace filters.')}</small>
    <div class="coach-config"></div><div class="coach-source"></div><div class="coach-action"></div>
    <div class="coach-notice" role="status"></div>
  </div><div class="coach-results" aria-live="polite"></div>`
  body.querySelector('.review').append(panel)
  const source=panel.querySelector('.coach-source'),action=panel.querySelector('.coach-action')
  const results=panel.querySelector('.coach-results'),notice=panel.querySelector('.coach-notice')
  const buttons=panel.querySelectorAll('[data-coach-scope]')
  const reports=new Map(),drafts=new Map()
  let scope='round',settings,request,lookup,original,current=rid,visible=false
  const alive=()=>dialog.open&&panel.isConnected
  const command=(id,text)=>`<button type="button" class="btn" id="coach-${id}">${text}</button>`
  function cancel(){
    request?.abort();request=null
    lookup?.abort();lookup=null
    notice.textContent=''
    settings?.busy(false)
  }
  function changed(){
    cancel()
    reports.clear()
    display()
  }
  function display(){
    const report=reports.get(scope)
    const model=settings?.selected
    for(const b of buttons){
      b.setAttribute('aria-pressed',String(scope===b.dataset.coachScope))
      b.disabled=!!original
    }
    source.innerHTML=model&&!report&&settings.provider!=='custom'?modelLabel(model):''
    action.innerHTML=''
    if(report)results.innerHTML=report.html
    else if(model?.ready){
      action.innerHTML=command('run',icon('brain',16)+tr('开始分析','Analyze'))
      action.querySelector('button').disabled=!settings.payload(lang,{rid,scope})
      results.innerHTML=settings.provider==='local'?`<p>${tr('由本地模型分析比赛记录，生成调整建议和训练安排。','The local model reviews match records and suggests adjustments and drills.')}</p>`:''
    }else if(model){
      results.innerHTML=`<p>${tr('模型尚未就绪。','Model not ready.')} ${setup}</p>`
      action.innerHTML=command('check',tr('重新检查','Check again'))
    }
  }
  async function requestCoach(kind){
    const analyze=kind==='run',test=kind==='test'
    const bodyData=kind==='check'?null:settings?.payload(lang,analyze?{rid,scope}:null)
    if(kind!=='check'&&!bodyData)return
    cancel()
    const controller=request=new AbortController()
    const selected=scope,provider=settings?.provider,model=settings?.selected
    const timeout=setTimeout(()=>controller.abort(),analyze?185000:test?60000:12000)
    settings?.busy(true)
    if(settings){
      settings.feedback.textContent=''
      settings.feedback.dataset.ok='false'
    }
    action.innerHTML=bodyData?command('cancel',tr('停止等待','Stop waiting')):''
    results.innerHTML=`<p class="coach-loading">${test?tr('正在测试连接…','Testing connection…'):analyze?
      tr('正在分析，最长约 3 分钟。可继续播放或切换范围。','Analyzing for up to 3 minutes. Playback and scope switching remain available.'):
      tr('正在检查模型…','Checking model…')}</p>`
    let failure
    try{
      const response=await fetch(test?'/api/coach/test':analyze?'/api/coach':'/api/coach/status',{
        cache:'no-store',redirect:'error',signal:controller.signal,...(bodyData?{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify(bodyData)}:{})
      })
      const payload=await response.json()
      if(request!==controller||!alive())return
      if(echoesKey(payload,bodyData?.api?.key))throw new Error()
      if(!response.ok){
        if(payload.code)failure=payload.error
        throw new Error()
      }
      if(bodyData){
        if((payload.provider??'local')!==provider||payload.model!==model.model||payload.local!==model.local)
          throw new Error()
        if(test){
          if(payload.ok!==true)throw new Error()
          settings.feedback.dataset.ok='true'
          settings.feedback.textContent=tr('连接成功','Connection successful')+' · '+payload.model
        }else reports.set(selected,coachReport(payload,selected,round))
      }else{
        if(typeof payload.ready!=='boolean'||payload.local!==true)throw new Error()
        settings?.dispose()
        settings=coachSettings(panel.querySelector('.coach-config'),payload,changed)
      }
      display()
      if(analyze&&visible)results.scrollIntoView({block:'nearest'})
    }catch{
      if(request!==controller||!alive())return
      const fallback=controller.signal.aborted?tr('等待超时，请稍后重试。','Request timed out. Please retry.'):
        tr('无法取得有效的教练响应，请检查服务后重试。','No valid coach response. Check the service and retry.')
      if(test){
        settings.feedback.textContent=failure||fallback
        display()
      }else{
        results.innerHTML=`<p role="alert">${safe(failure||fallback)}</p>${analyze?'':`<p>${setup}</p>`}`
        action.innerHTML=command(analyze?'run':'check',retry)
      }
    }finally{
      clearTimeout(timeout)
      if(request===controller){request=null;settings?.busy(false)}
    }
  }
  function toggleView(open){
    if(!open){
      lookup?.abort()
      lookup=null
      notice.textContent=''
    }
    visible=open
    toggle.setAttribute('aria-expanded',String(open))
    toggle.innerHTML=open?icon('list',16)+tr('事件列表','Events'):icon('brain',16)+heading
    panel.hidden=!open
    body.querySelector('.event-panel').hidden=open
    if(open&&!request&&!settings)requestCoach('check')
    if(matchMedia('(max-width:930px)').matches)
      (open?panel:body.querySelector('.event-panel')).scrollIntoView({block:'start'})
  }
  toggle.onclick=()=>toggleView(!visible)
  function rememberDraft(){
    drafts.set(current,body.querySelector('#memo').value)
  }
  function movePanel(scroll){
    body.querySelector('.review').append(panel)
    body.querySelector('.event-panel').hidden=visible
    panel.scrollTop=scroll
    if(drafts.has(current))body.querySelector('#memo').value=drafts.get(current)
    restore.hidden=!original
    if(parentBack)parentBack.hidden=!!original
    for(const b of buttons)b.disabled=!!original
    settings.lock(!!original)
    notice.textContent=''
  }
  async function jump(ref,button){
    lookup?.abort()
    const controller=lookup=new AbortController()
    notice.textContent=tr('正在加载证据…','Loading evidence…')
    try{
      const record=ref.rid===rid?data:await loadReplay(ref.rid,controller.signal)
      if(lookup!==controller||!alive())return
      if(!matchesEvidence(record.round,round,scope,ref))throw new Error()
      const scroll=panel.scrollTop
      rememberDraft()
      if(!original)original={nodes:[...body.childNodes],resume:suspendReplay(),button,scroll:dialog.scrollTop}
      current=ref.rid
      render(record,current,{t:Math.max(0,Math.min(record.round.duration_ms,ref.elapsed_ms??0))})
      movePanel(scroll)
      for(const b of panel.querySelectorAll('[data-coach-ref]'))b.classList.toggle('active',b===button)
      dialog.scrollTop=0
    }catch{
      if(lookup===controller&&dialog.open){
        notice.textContent=tr('未能载入证据，请再次点击该回合。','Replay unavailable. Select the evidence to retry.')
        notice.scrollIntoView({block:'nearest'})
      }
    }finally{if(lookup===controller)lookup=null}
  }
  function back(){
    lookup?.abort();lookup=null
    if(!original)return false
    const {nodes,resume,button,scroll}=original
    original=null
    rememberDraft()
    const position=panel.scrollTop
    current=rid
    body.replaceChildren(...nodes)
    body.querySelector('#notepad').outerHTML=editor(rid)
    resume()
    movePanel(position)
    toggleView(true)
    panel.querySelector('.active')?.classList.remove('active')
    dialog.scrollTop=scroll
    button.focus({preventScroll:true})
    return true
  }
  restore.onclick=back
  panel.onclick=e=>{
    const button=e.target.closest('button')
    if(!button)return
    const {coachScope,coachRef}=button.dataset
    if(coachRef!=null)return jump(reports.get(scope).refs[+coachRef],button)
    if(['coach-run','coach-check','coach-test'].includes(button.id))return requestCoach(button.id.slice(6))
    if(button.id==='coach-cancel'||coachScope&&coachScope!==scope){
      cancel()
      scope=coachScope||scope
      display()
      if(!settings)requestCoach('check')
    }
  }
  display()
  return {back,dispose(){
    cancel()
    settings?.dispose()
    panel.remove();toggle.remove();restore.remove()
  }}
}
