import {$,safe} from './ui.js'
import {english,zh,mapNames} from './lexicon.js'
import {glyph} from './board-icons.js'
import {abilities} from './abilities.js'
import {abilityRange} from './ability-ranges.js'
import {directional} from './ranges.js'
import {callouts} from './callouts.js'
import {newPlan,read,savePlan,listPlans,removePlan,importPlan,encodePlan,PlanConflict,prefix} from './board-store.js'
import {renderer,hit,move,isShape,iconLimit} from './board-draw.js'

const tr=(cn,en)=>english?en:cn
const query=new URLSearchParams(location.search)
const maps=Object.keys(mapNames)
const agents=Object.keys(abilities)
const colors=['#55efc4','#ff697d','#ffd475','#77b9ff','#c09bff','#f1f6ff']
const tools={
  select:tr('选择 / 移动','Select / move'),hand:tr('平移','Pan'),pen:tr('画笔','Pen'),arrow:tr('进攻箭头','Arrow'),
  dash:tr('虚线箭头','Dashed arrow'),line:tr('直线','Line'),circle:tr('圆形区域','Circle'),rect:tr('矩形区域','Rectangle'),
  pin:tr('标点','Pin'),number:tr('编号','Number'),text:tr('文字','Text'),erase:tr('橡皮擦','Eraser'),pointer:tr('激光笔','Laser')
}
const keys={v:'select',h:'hand',p:'pen',a:'arrow',d:'dash',l:'line',c:'circle',r:'rect',m:'pin',n:'number',t:'text',e:'erase',q:'pointer'}
const utilities={
  spike:tr('爆能器','Spike'),smoke:tr('烟雾','Smoke'),flash:tr('闪光','Flash'),fire:tr('燃烧','Fire'),
  recon:tr('侦查','Recon'),wall:tr('屏障','Wall'),trap:tr('陷阱','Trap'),target:tr('集火','Focus')
}
const button=(action,icon,title,show=false,cls='',value='')=>`<button type="button" data-do="${action}" data-value="${safe(value)}" class="${cls}" title="${safe(title)}" aria-label="${safe(title)}">${icon?glyph(icon):''}${show?`<span>${safe(title)}</span>`:''}</button>`
const close=()=>button('close','close',tr('关闭','Close'))
const planName=()=>plan.title||tr('未命名战术','Untitled strategy')
const stepName=i=>plan.steps[i].title||tr('阶段 ','Step ')+(i+1)
const mapName=m=>english?zh(m):mapNames[m]
const blank=m=>newPlan(m,mapName(m)+tr(' · 新战术',' · New strategy'))
const canvas=$('pitch'),ctx=canvas.getContext('2d'),dialog=$('sheet')
const field=$('field'),kit=$('kit')
const step=()=>plan.steps[page],items=()=>step().items
const selected=()=>items()[selection]
const copy=o=>structuredClone(o)
const clamp=(n,min,max)=>Math.max(min,Math.min(max,n))
const btn=k=>document.querySelector(`[data-do="${k}"]`)
let plan,page=0,selection=-1,tool='select',agent='omen',slot='E',utility='smoke'
let color=colors[0],team=0,width=5,drag,laser,space=false,show=false,unwritten=false
let toastTimer,frame,pending,priorTool,ghost,hover,backedUp=false
let revision=null,stale=false
const undo=[],redo=[]
const view={zoom:1,x:0,y:0,names:false,barriers:false,ranges:true,flip:false,scale:1}
const art=renderer(draw,()=>message(tr('地图或素材加载失败，请刷新重试','Could not load artwork. Reload to retry.')))
function message(t){
  clearTimeout(toastTimer)
  if(dialog.open){
    const alert=dialog.querySelector('[role=alert]')
    alert.textContent=t;alert.hidden=false;alert.scrollIntoView({block:'nearest'})
    return
  }
  $('toast').textContent=t;$('toast').hidden=false
  toastTimer=setTimeout(()=>$('toast').hidden=true,3100)
}
function address(){
  const url=new URL(location.href)
  url.searchParams.set('map',plan.map)
  url.searchParams.set('id',plan.id)
  url.searchParams.set('step',page+1)
  if(location.href!==url.href)history.replaceState(history.state,'',url)
}
function status(){
  $('saved').classList.toggle('failed',unwritten||stale)
  $('saved').textContent=unwritten?tr('未保存，请导出','Unsaved · export'):
    stale?tr('旧版本','Older version'):tr('已存本机','Saved locally')
}
window.addEventListener('storage',e=>{
  if(!revision||e.key!==null&&e.key!==prefix+plan.id)return
  stale=localStorage.getItem(prefix+plan.id)!==revision
  status()
  if(stale)message(tr('其他标签已修改或删除此战术。继续编辑会保存为副本。','Changed or deleted elsewhere. Edits will be saved as a copy.'))
})
function save(){
  try{
    try{revision=savePlan(plan,revision)}
    catch(e){
      if(!(e instanceof PlanConflict))throw e
      const fork=importPlan(encodePlan(plan))
      revision=savePlan(fork)
      plan.id=fork.id
      for(const state of [...undo,...redo])state.plan.id=plan.id
      message(tr('原战术已修改或删除。已将当前编辑另存为副本。','Original changed or deleted. Your edits were saved as a separate copy.'))
    }
    unwritten=stale=false
  }catch(e){
    if(e instanceof TypeError||e instanceof RangeError){
      message(tr('操作未生效。战术最多 10 万个点、4 MiB，请减少笔迹或阶段。','Edit rejected. Maximum 100,000 points and 4 MiB. Reduce strokes or steps.'))
      return false
    }
    if(!unwritten)message(tr('本机存储不可用或空间不足，请导出 JSON 备份。','Storage is unavailable or full. Export a JSON backup.'))
    unwritten=true
  }
  backedUp=false
  status();address()
  return true
}
function plans(){
  try{return listPlans()}
  catch{return []}
}
function stored(id){
  try{return read(id)}
  catch{return null}
}
function openPlan(entry,index=0){
  plan=entry.plan;plan.map=plan.map.toLowerCase()
  revision=entry.revision??null
  unwritten=stale=backedUp=false
  page=clamp(index,0,plan.steps.length-1)
  undo.length=redo.length=0
  $('name').value=plan.title
  resetView();view.flip=false
  hideKit();renderKit();renderViews();choose('select')
  sequence()
  if(revision){status();address()}
  else save()
  draw()
}
function snapshot(){
  return {plan:copy(plan),page}
}
function remember(state){
  undo.push(state)
  if(undo.length>50)undo.shift()
  redo.length=0
}
function sync(){
  btn('undo').disabled=!undo.length
  btn('redo').disabled=!redo.length
  inspect();draw()
}
function commit(before){
  if(save()){
    before.plan.id=plan.id
    remember(before)
  }else{
    plan=before.plan;page=before.page;selection=-1
  }
  sync()
}
function edit(action){
  const before=snapshot()
  action()
  commit(before)
}
function travel(from,to){
  if(!from.length)return
  to.push(snapshot())
  const state=from.pop()
  plan=state.plan;page=state.page;selection=-1
  $('name').value=plan.title
  sequence();save();sync()
}
function header(){
  document.documentElement.lang=english?'en':'zh-CN'
  document.title=tr('战术板','Strategy Board')+' · RoundScope'
  $('bar').innerHTML=`${button('back','prev',tr('返回分析','Back to analysis'))}
    <button class="brand" data-do="back"><img src="/mark.svg" alt=""><span>ROUND<em>SCOPE</em></span></button>
    <i class="cut"></i><b>${tr('战术板','Strategy Board')}</b>
    <input id="name" aria-label="${tr('战术名称','Strategy name')}" maxlength="64" placeholder="${tr('战术名称','Strategy name')}">
    <small id="saved"></small><div class="grow"></div>
    ${button('library','folder',tr('战术库','Playbook'),true)}
    ${button('new','plus',tr('新建','New'),true)}
    ${button('export','download',tr('导出','Export'),true)}
    ${button('help','help',tr('使用帮助','Help'))}
    ${button('language','',tr('EN','中文'),true)}
    ${button('show','play',tr('演示','Present'),true,'solid')}`
  let renaming=false
  $('name').onblur=()=>{renaming=false}
  $('name').oninput=()=>{
    const before=renaming?null:snapshot()
    const previous=plan.title
    plan.title=$('name').value
    if(!save())$('name').value=plan.title=previous
    else if(before){
      before.plan.id=plan.id
      renaming=true
      remember(before);sync()
    }
  }
}
function colorsUI(){
  return colors.map(col=>`<button class="swatch" style="--ink:${col}" data-do="color" data-value="${col}" title="${col}" aria-label="${col}"></button>`).join('')
}
function renderKit(){
  kit.innerHTML=`<button class="banner" data-do="map" style="background-image:linear-gradient(90deg,#06131de8,#14213430 80%),url('/art/banners/${plan.map}.png')">
    <span><small>${english?'MAP':plan.map.toUpperCase()}</small><strong>${mapName(plan.map)}</strong></span>${glyph('chevron')}</button>
    <div class="teams">${[tr('进攻方','Attack'),tr('防守方','Defense')].map((t,i)=>button('team','',t,true,'',i)).join('')}</div>
    <div class="section-label">${tr('英雄','Agents')} <small>${tr('点击或拖放','Click or drag')}</small></div>
    <div class="roster">${agents.map(a=>`<button title="${zh(a)}" aria-label="${zh(a)}" data-do="agent" data-value="${a}"><img draggable="false" src="/art/agents/${a}.png" alt=""></button>`).join('')}</div>
    <div id="skills"></div>
    <div class="section-label">${tr('通用道具','Utility')}</div>
    <div class="palette">${Object.entries(utilities).map(([key,t])=>button('utility',key,t,true,'',key)).join('')}</div>
    <div class="section-label">${tr('标记颜色','Ink')}</div><div class="inks">${colorsUI()}</div>`
  skills();stateUI()
}
function skills(){
  $('skills').innerHTML=`<div class="section-label">${zh(agent)} · ${tr('技能','Abilities')}</div>
    <div class="spells">${abilities[agent].map(a=>{
      const t=(english?a.en:a.zh)+' · '+abilityRange(agent,a.key).label
      return `<button data-do="ability" data-value="${a.key}" title="${safe(t)}" aria-label="${a.key} ${safe(t)}"><small>${a.key}</small><img draggable="false" src="${a.icon}" alt=""></button>`
    }).join('')}</div>`
}
function renderViews(){
  const toggle=(k,ic,title)=>button(k,ic,title,true,view[k]?'lit':'')
  $('views').innerHTML=button('kit','menu',mapName(plan.map),true,'mobile')+
    toggle('names','pin',tr('点位','Labels'))+toggle('barriers','layers',tr('开局屏障','Barriers'))+
    toggle('ranges','recon',tr('技能范围','Ability ranges'))+toggle('flip','flip',tr('翻转','Flip'))
  btn('ranges').setAttribute('aria-pressed',String(view.ranges))
  $('history').innerHTML=button('undo','undo',tr('撤销','Undo'))+button('redo','redo',tr('重做','Redo'))+
    '<i class="cut"></i>'+button('clear','trash',tr('清空本阶段','Clear step'),'','danger')
  $('magnify').innerHTML=button('out','minus',tr('缩小','Zoom out'))+button('center','',Math.round(view.zoom*100)+'%',true)+
    button('in','plus',tr('放大','Zoom in'))+button('fit','center',tr('恢复视角','Reset view'))
  $('tools').innerHTML=Object.entries(keys).map(([k,id])=>
    (['pen','pin','erase'].includes(id)?'<i class="cut"></i>':'')+
    button('tool',id,tools[id]+'  '+k.toUpperCase(),false,'',id)).join('')
  btn('undo').disabled=!undo.length;btn('redo').disabled=!redo.length
  stateUI()
}
function stateUI(){
  for(const b of document.querySelectorAll('#kit button,#tools button')){
    const {do:k,value:v}=b.dataset
    const active=k==='team'?team===+v:k==='color'?v===color:k==='agent'?v===agent:
      k==='tool'?tool===v:k==='ability'?tool===k&&slot===v:k==='utility'?tool===k&&utility===v:false
    b.classList.toggle('lit',active)
    b.setAttribute('aria-pressed',String(active))
  }
  kit.style.setProperty('--team',colors[team])
  canvas.style.cursor=tool==='select'?'default':tool==='hand'?'grab':tool==='text'?'text':'crosshair'
  const active=tool==='ability'?abilities[agent].find(a=>a.key===slot)[english?'en':'zh']:tool==='agent'?zh(agent):tool==='utility'?utilities[utility]:''
  $('hint').textContent=active?active+tr(' · 点击地图放置',' · Click to place'):tool==='select'?tr('滚轮缩放  ·  按住空格平移','Scroll to zoom  ·  Space to pan'):tools[tool]
}
function choose(k,v){
  tool=k;selection=-1;laser=null;hover=null
  if(k==='agent'){agent=v;skills()}
  if(k==='utility')utility=v
  if(k==='ability')slot=v
  stateUI();inspect();draw()
}
function inspect(){
  const o=selected(),box=$('inspector')
  const skill=o?.kind==='ability'?abilityRange(o.agent,o.slot):tool==='ability'?abilityRange(agent,slot):null
  const help=skill&&view.ranges?`<div class="ability-info"><b>${safe(skill.name)} · ${safe(skill.label)}</b> ${safe(skill.description)}</div>`:''
  box.hidden=(!o&&!help)||show
  if(box.hidden)return
  box.classList.toggle('preview',!o)
  if(!o){box.innerHTML=help;return}
  const shape=isShape(o)
  const range=(name,label,min,max,step,value)=>`<label>${label}<input data-prop="${name}" type="range" min="${min}" max="${max}" step="${step}" value="${value}"></label>`
  box.innerHTML=`${help}<div class="inks">${colorsUI()}</div>
    ${shape?range('width',tr('线宽','Stroke'),1,20,1,o.width):range('size',tr('大小','Size'),.4,iconLimit(view.ranges&&plan.map,skill),.1,o.size||1)}
    ${o.kind==='agent'||o.utility==='wall'||directional(skill)?range('angle',tr('朝向','Angle'),-360,360,5,o.angle||0):''}
    ${o.kind==='text'||o.kind==='number'?button('editText','text',tr('编辑文字','Edit text')):''}
    ${button('duplicate','copy',tr('复制','Duplicate'))}
    ${button('delete','trash',tr('删除','Delete'),false,'danger')}
    ${button('deselect','close',tr('取消选择','Deselect'))}`
  box.querySelectorAll('.swatch').forEach(b=>b.classList.toggle('lit',o.color===b.dataset.value))
}
function sequence(){
  const bar=$('sequence')
  if(show){
    bar.innerHTML=`${button('prev','prev',tr('上一阶段','Previous'))}<b>${page+1} / ${plan.steps.length}</b>${button('next','next',tr('下一阶段','Next'))}
      <strong>${safe(stepName(page))}</strong><div class="note">${safe(step().note)}</div>${button('exit','collapse',tr('结束演示','Exit'),true)}`
    btn('prev').disabled=!page;btn('next').disabled=page===plan.steps.length-1
    return
  }
  bar.innerHTML=`<b>${tr('战术阶段','Steps')}</b><div id="steps">${plan.steps.map((s,i)=>button('step','',String(i+1).padStart(2,'0'),true,i===page?'lit':'',i)).join('')}</div>
    ${button('add','plus',tr('复制为下一阶段','Copy to next step'))}
    <i class="cut"></i>${button('stepInfo','text',stepName(page),true)}
    <button data-do="stepInfo" class="note">${safe(step().note)||tr('添加讲解备注…','Add speaking notes…')}</button>
    ${button('removeStep','trash',tr('删除阶段','Delete step'),false,'danger')}`
  btn('removeStep').disabled=plan.steps.length===1
  $('steps').querySelector('.lit')?.scrollIntoView({block:'nearest',inline:'nearest'})
}
function gotoStep(n){
  page=clamp(n,0,plan.steps.length-1)
  selection=-1;laser=null;sequence();inspect();draw();address()
}
function draw(){
  if(!frame)frame=requestAnimationFrame(render)
}
function render(){
  frame=null
  if(!plan)return
  const dpr=Math.min(2.5,devicePixelRatio||1),w=canvas.clientWidth,h=canvas.clientHeight
  if(!w||!h)return
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)
  }
  ctx.resetTransform();ctx.clearRect(0,0,canvas.width,canvas.height)
  const compact=innerWidth<=780
  const base=Math.min(w-(compact?8:126),h-(show?25:w<=520?210:compact?150:80))
  const side=Math.max(150,base)*view.zoom
  view.scale=side/1000
  const limit=(side-base)/2
  view.x=clamp(view.x,-limit,limit);view.y=clamp(view.y,-limit,limit)
  view.left=(w-side)/2+view.x;view.top=(h-side)/2+view.y+(show?0:w<=520?-42:compact?-14:5)
  ctx.scale(dpr,dpr);ctx.translate(view.left,view.top);ctx.scale(view.scale,view.scale)
  const cursor=hover&&point(hover.x,hover.y,false)
  const preview=cursor&&{...cursor,agent,slot:hover.slot,color:colors[team],angle:facing(hover.slot)}
  art.paint(ctx,plan.map,items(),view,selection,laser,preview)
  if(selected()&&!show){
    const y=view.top+(view.flip?1000-selected().y:selected().y)*view.scale
    const bottom=w<=520?140:w<=780?104:68
    $('inspector').classList.toggle('above',y>(h-bottom+57)/2)
  }
}
function point(clientX,clientY,limit=true){
  const bounds=canvas.getBoundingClientRect()
  let x=(clientX-bounds.left-view.left)/view.scale,y=(clientY-bounds.top-view.top)/view.scale
  if(view.flip){x=1000-x;y=1000-y}
  if(!limit&&(x<0||x>1000||y<0||y>1000))return null
  return {x:clamp(Math.round(x),0,1000),y:clamp(Math.round(y),0,1000)}
}
function resetView(){view.zoom=1;view.x=view.y=0;draw()}
function zoom(factor,x=canvas.clientWidth/2,y=canvas.clientHeight/2){
  const z=clamp(view.zoom*factor,1,6),ratio=z/view.zoom
  view.x+=(x-view.left-view.scale*500)*(1-ratio)
  view.y+=(y-view.top-view.scale*500)*(1-ratio)
  view.zoom=z
  btn('center').querySelector('span').textContent=Math.round(z*100)+'%'
  draw()
}
function nextNumber(){
  const used=new Set(items().filter(v=>v.kind==='number').map(o=>Number(o.text||1)))
  let number=1
  while(used.has(number))number++
  return String(number)
}
function facing(key){
  if(key&&abilityRange(agent,key).anchor==='center')return 90
  const spawn=side=>callouts[plan.map].find(p=>p.en===side+' Side Spawn')
  const attack=spawn('Attacker'),defense=spawn('Defender')
  const dx=defense.x-attack.x,dy=defense.y-attack.y
  const forward=Math.abs(dx)>Math.abs(dy)?Math.sign(dx)*90:0
  return team?(forward?-forward:180):forward
}
function placed(p){
  const o={...p,kind:tool,color,width}
  if(tool==='agent'||tool==='ability'){
    o.agent=agent;o.color=colors[team]
    if(tool==='ability'){
      o.slot=slot
      if(directional(abilityRange(agent,slot)))o.angle=facing(slot)
    }else o.angle=facing()
  }
  if(tool==='utility')o.utility=utility
  if(tool==='number')o.text=nextNumber()
  return o
}
function room(){
  if(items().length<300)return true
  message(tr('本阶段已达 300 个标记','300 items per step maximum'));return false
}
function place(p){
  if(!room())return
  const obj=placed(p)
  if(tool==='text')return editText(obj)
  const single=['agent','utility','ability'].includes(tool)
  if(single)choose('select')
  edit(()=>{items().push(obj);selection=single?items().length-1:-1})
}
function erase(i){
  if(i<0)return
  edit(()=>{items().splice(i,1);selection=-1})
}
function duplicate(){
  if(!selected()||!room())return
  edit(()=>{
    const duplicate=move(selected(),32,32)
    if(duplicate.kind==='number')duplicate.text=nextNumber()
    items().push(duplicate);selection=items().length-1
  })
}
function gestureStart(e){
  if(drag||dialog.open||e.button>1)return
  const p=point(e.clientX,e.clientY,false)
  const action=space||e.button===1?'hand':tool
  if(!p&&action!=='hand'){selection=-1;inspect();draw();return}
  const i=p?hit(ctx,items(),p.x,p.y,view.ranges&&plan.map):-1
  if(action==='erase')return erase(i)
  canvas.setPointerCapture(e.pointerId)
  const start={id:e.pointerId,x:e.clientX,y:e.clientY,p,action}
  if(action==='hand')drag={...start,dx:view.x,dy:view.y}
  else if(action==='pointer'){laser=p;drag=start}
  else if(action==='select'){
    selection=i;inspect()
    if(i!==-1)drag={...start,original:items()[i],before:snapshot()}
    else if(view.zoom>1)drag={...start,action:'hand',dx:view.x,dy:view.y}
  }else if(isShape({kind:action})){
    if(!room())return
    drag={...start,before:snapshot()}
    items().push({...placed(p),points:[[p.x,p.y]]})
  }else return place(p)
  draw()
}
function gestureMove(e){
  if(!drag&&tool==='ability'){
    hover={x:e.clientX,y:e.clientY,slot};draw();return
  }
  if(!drag||e.pointerId!==drag.id)return
  const p=point(e.clientX,e.clientY)
  const {action,original}=drag
  if(action==='hand'){
    view.x=drag.dx+e.clientX-drag.x
    view.y=drag.dy+e.clientY-drag.y
  }else if(action==='pointer')laser=p
  else if(original)items()[selection]=move(original,p.x-drag.p.x,p.y-drag.p.y)
  else{
    const points=items().at(-1).points,[x,y]=points.at(-1)
    if(action==='pen'){
      if(Math.hypot(x-p.x,y-p.y)>1&&points.length<8192)points.push([p.x,p.y])
    }else points[0]=[p.x,p.y]
  }
  draw()
}
function endGesture(cancel=false){
  if(!drag)return
  const {action,before,p}=drag
  drag=null;laser=null
  if(before){
    const o=items().at(-1)
    const trivial=action!=='select'&&o.points.every(([x,y])=>Math.hypot(x-p.x,y-p.y)<2)
    if(cancel||trivial)plan=before.plan
    else if(action!=='select'||JSON.stringify(selected())!==JSON.stringify(before.plan.steps[page].items[selection]))return commit(before)
    sync()
  }
  draw()
}
canvas.onpointerdown=gestureStart
canvas.onpointermove=gestureMove
canvas.onpointerleave=()=>{if(hover){hover=null;draw()}}
canvas.onpointerup=e=>{if(e.pointerId===drag?.id){gestureMove(e);endGesture()}}
canvas.onpointercancel=e=>{if(e.pointerId===drag?.id)endGesture(true)}
canvas.oncontextmenu=e=>{e.preventDefault();if(!show){endGesture(true);choose('select')}}
canvas.ondblclick=()=>{if(selected()?.kind==='text')editText()}
canvas.addEventListener('wheel',e=>{
  e.preventDefault()
  const box=canvas.getBoundingClientRect()
  zoom(Math.exp(-e.deltaY*.0015),e.clientX-box.left,e.clientY-box.top)
},{passive:false})

function hideKit(){kit.classList.remove('opened')}
function sheet(title,body,onSubmit,ok=tr('确定','Done')){
  dialog.innerHTML=`<form><div class="heading"><h2>${safe(title)}</h2>${close()}</div><p role="alert" hidden></p>${body}
    ${onSubmit?`<div class="formbar"><button type="button" data-do="close">${tr('取消','Cancel')}</button><button class="solid" type="submit">${ok}</button></div>`:''}</form>`
  dialog.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    if(!onSubmit)return
    const v=new FormData(e.target)
    dialog.close()
    onSubmit(v)
  }
  if(!dialog.open)dialog.showModal()
  dialog.querySelector('input,textarea')?.focus()
}
function confirmAction(title,fn){
  sheet(title,'',fn,tr('确认','Confirm'))
}
function editText(obj){
  const target=obj||selected()
  sheet(tr('文字标注','Label'),`<input name="value" maxlength="120" required value="${safe(target.text||'')}" placeholder="${tr('输入标注内容','Enter label')}">`,form=>{
    const t=form.get('value').trim()
    if(!t)return
    choose('select')
    edit(()=>{
      target.text=t
      if(obj)items().push(target)
      selection=items().indexOf(target)
    })
  })
}
function download(file,blob){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(blob);a.download=file;a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function library(missing=false){
  const entries=plans()
  const list=entries.map(m=>`<div class="saved-row">
    <button data-do="open" data-value="${m.id}"><img src="/art/banners/${m.map.toLowerCase()}.png" alt="">
    <span>${safe(m.title||tr('未命名','Untitled'))}<small>${mapName(m.map.toLowerCase())} · ${new Date(m.updated).toLocaleString()}</small></span></button>
    ${m.id===plan?.id?glyph('check'):button('remove','trash',tr('删除战术','Delete plan'),false,'danger',m.id)}</div>`).join('')
  sheet(tr('本机战术库','Local playbook'),`<div class="file-actions">${button('new','plus',tr('新建战术','New strategy'),true)}${button('import','upload',tr('导入 JSON','Import JSON'),true)}</div>${list}`)
  if(missing)message(tr('本浏览器找不到该战术。请导入 JSON、打开其他战术或新建。','Strategy not found in this browser. Import JSON, open another strategy or create one.'))
}
function chooseMap(create){
  sheet(create?tr('新建战术','New strategy'):tr('切换地图','Switch map'),`<p>${create?
    tr('选择地图，开始空白战术。','Pick a map for a new, empty strategy.'):
    tr('每张地图独立保存，切换时打开该地图的最近战术。','Opens the latest local strategy on the selected map.')}</p>
    <div class="map-grid">${maps.map(m=>`<button data-do="${create?'create':'switch'}" data-value="${m}" class="${plan?.map===m?'active-map':''}" style="background-image:linear-gradient(0deg,#07121def,transparent),url('/art/banners/${m}.png')">${mapName(m)}</button>`).join('')}</div>`)
}
function help(){
  sheet(tr('教练战术板','Coach board'),`<div class="instructions">
    <h3>01  ${tr('布置站位与技能','Positioning and abilities')}</h3>
    <p>${tr('选攻防方，再点击或拖入英雄、技能。选中标记调整朝向、图标大小或颜色。技能范围按地图比例示意，调整图标大小不会改变范围。标记放在预设落点或方向技能起点。','Choose a side. Click or drag an agent or ability onto the map. Place the marker on the planned target or origin of a directional skill. Select it to adjust direction, icon size or color. Scaled ability areas stay fixed when resizing icons.')}</p>
    <p>${tr('虚线为战术参考，不模拟地形阻挡或版本差异。没有可靠尺寸的技能只显示说明。通用道具仍为自由示意。','Dashed skill outlines ignore terrain and patch changes. Skills without reliable dimensions show a note. Generic utility markers remain freeform.')}</p>
    <h3>02  ${tr('地图与工具','Map and tools')}</h3>
    <p>${tr('≈ 表示从复盘导入的推算位置。','≈ marks an estimated position imported from replay.')}</p>
    <p>${tr('金色为安包区，斜纹为墙体内部或掩体，亮边小块为箱体等物件。开局屏障图层同时标出终极球。地形是静态示意，不跟随比赛补丁、门或屏障状态变化。','Gold marks plant zones. Hatching marks structures and cover. Light outlines show props such as crates. Barriers also shows ultimate orbs. Static layout, independent of patch and door state.')}</p>
    <p>${tr('V 选择，P 画笔，A 箭头，T 文字，Q 激光笔。滚轮缩放，按住空格拖动平移，右键取消工具。按 Delete 删除，Ctrl+Z 撤销，Ctrl+Shift+Z 重做。','V select, P pen, A arrow, T text, Q laser. Wheel zooms, Space + drag pans. Right-click to reset tool. Delete removes. Ctrl+Z undoes, Ctrl+Shift+Z redoes.')}</p>
    <h3>03  ${tr('分阶段演示','Present steps')}</h3>
    <p>${tr('下方加号复制当前布置。点击阶段名写讲解词。演示时用左右键翻页、按住鼠标指示，Esc 退出。战术保存在当前浏览器，请导出 JSON 备份。','Use + to copy a step and click its name to add notes. In presentation mode use arrow keys, hold to point, and Esc to exit. Export JSON for backup. Plans live in this browser.')}</p>
    <small>Map geometry adapted from <a href="/icarus.html" class="mint" target="_blank" rel="noopener">Icarus · Copyright 2026 Dara Adedeji · Apache-2.0</a>. VALORANT assets © Riot Games via Valorant-API. Riot Games does not endorse or sponsor this project.</small>
  </div>`)
}
function presentation(on){
  show=on;hideKit()
  document.body.classList.toggle('present',show)
  if(show)priorTool=tool
  choose(show?'pointer':priorTool||'select',show?null:({agent,utility,ability:slot})[priorTool])
  sequence();draw()
}
function allowLeave(){
  if(!unwritten||backedUp)return true
  message(tr('当前战术未保存，请先导出 JSON 备份','Export the unsaved strategy to JSON first'))
  return false
}
function changePlan(entry){
  if(!entry)return library(true)
  if(allowLeave()){dialog.close();openPlan(entry)}
}
async function action(k,v){
  if(drag)return
  switch(k){
    case 'back':{
      if(!allowLeave())break
      const back=query.get('back')||''
      const path=back.startsWith('/prep.html?')?'/prep.html':'/'
      const params=new URLSearchParams(back.startsWith(path+'?')?back.slice(path.length+1):'')
      if(english)params.set('lang','en')
      else params.delete('lang')
      const target=path+(params.size?'?'+params:'')
      if(history.state?.archiveReturn&&params.get('page')==='replay'){
        history.pushState(history.state.archiveReturn,'',target)
        location.reload()
      }else location.href=target
      break
    }
    case 'language':{
      if(!allowLeave())break
      const next=new URL(location.href)
      if(english)next.searchParams.delete('lang')
      else next.searchParams.set('lang','en')
      history.replaceState(history.state,'',next.href)
      location.reload();break
    }
    case 'close':dialog.close();break
    case 'help':help();break
    case 'kit':kit.classList.toggle('opened');break
    case 'library':library();break
    case 'map':chooseMap(false);break
    case 'new':chooseMap(true);break
    case 'create':changePlan({plan:blank(v)});break
    case 'open':changePlan(stored(v));break
    case 'switch':{
      if(v===plan.map){dialog.close();hideKit();break}
      const saved=plans().find(m=>m.map.toLowerCase()===v)
      changePlan(saved?stored(saved.id):{plan:blank(v)});break
    }
    case 'remove':{
      const target=stored(v)
      if(!target)return library(true)
      confirmAction(tr('删除这份战术？','Delete this strategy?'),()=>{
        try{removePlan(v,target.revision);library()}
        catch{library();message(tr('战术已变更或无法删除，请重新检查。','Strategy changed or unavailable. Check before deleting.'))}
      });break
    }
    case 'export':sheet(tr('导出战术','Export strategy'),`<div class="files">
      ${button('png','image',tr('当前阶段图片 · PNG','Step image · PNG'),true)}
      ${button('json','download',tr('完整可编辑战术 · JSON','Editable playbook · JSON'),true)}
      ${button('import','upload',tr('导入战术 · JSON','Import strategy · JSON'),true)}</div>`);break
    case 'png':{
      dialog.close()
      const n=page,doc=copy(plan)
      try{download(`${doc.title}-${n+1}.png`,await art.png(doc,n,{...view}))}
      catch{message(tr('图片导出失败，请重试','Could not export PNG'))}
      break
    }
    case 'json':{
      try{
        const raw=encodePlan(plan)
        importPlan(raw)
        download(planName()+'.json',new Blob([raw],{type:'application/json'}))
        dialog.close()
        if(unwritten)confirmAction(tr('已确认下载成功，可以离开？','Confirm the backup downloaded before leaving.'),()=>{backedUp=true})
      }catch{message(tr('无法生成可还原的 JSON，请减少笔迹或阶段。','Could not create a restorable JSON. Reduce strokes or steps.'))}
      break
    }
    case 'import':$('upload').click();break
    case 'agent':case 'ability':case 'utility':choose(k,v);hideKit();break
    case 'team':team=+v;color=colors[team];stateUI();break
    case 'tool':choose(v);hideKit();break
    case 'color':
      color=v;stateUI()
      if(selected())edit(()=>selected().color=v)
      break
    case 'names':case 'barriers':case 'flip':case 'ranges':
      view[k]=!view[k]
      if(k==='flip'){view.x*=-1;view.y*=-1}
      renderViews();inspect();draw();break
    case 'in':zoom(1.3);break
    case 'out':zoom(1/1.3);break
    case 'center':case 'fit':resetView();zoom(1);break
    case 'deselect':choose('select');break
    case 'undo':travel(undo,redo);break
    case 'redo':travel(redo,undo);break
    case 'duplicate':duplicate();break
    case 'delete':erase(selection);break
    case 'editText':editText();break
    case 'clear':if(items().length)confirmAction(tr('清空本阶段全部标记？','Clear this step?'),()=>{
      edit(()=>{step().items=[];selection=-1})
    });break
    case 'stepInfo':
      sheet(tr('阶段与讲解','Step notes'),`<input name="title" maxlength="64" value="${safe(step().title)}" placeholder="${safe(stepName(page))}">
        <textarea name="note" rows="6" maxlength="800" placeholder="${tr('记录分工、道具顺序和转点条件…','Add roles, utility order and calls…')}">${safe(step().note)}</textarea>`,data=>{
          edit(()=>{step().title=data.get('title').trim();step().note=data.get('note')})
          sequence()
        });break
    case 'add':
      if(plan.steps.length>=30)return message(tr('最多 30 个阶段','Maximum 30 steps'))
      edit(()=>{
        plan.steps.splice(page+1,0,{title:'',note:'',items:copy(items())})
        page++;selection=-1
      });sequence();break
    case 'removeStep':
      if(plan.steps.length>1)confirmAction(tr('删除当前阶段？','Delete this step?'),()=>{
        edit(()=>{plan.steps.splice(page,1);page=Math.max(0,page-1);selection=-1})
        sequence()
      });break
    case 'step':gotoStep(+v);break
    case 'prev':gotoStep(page-1);break
    case 'next':gotoStep(page+1);break
    case 'show':presentation(true);break
    case 'exit':presentation(false);break
  }
}
$('upload').onchange=async e=>{
  const file=e.target.files[0];e.target.value=''
  if(!file)return
  try{
    if(file.size>4*1024*1024)throw new Error('size')
    changePlan({plan:importPlan(await file.text())})
  }catch{message(tr('无法导入，请选择 4 MB 以内的 RoundScope 战术 JSON','Invalid strategy. Choose a RoundScope JSON under 4 MB.'))}
}
document.addEventListener('click',e=>{
  if(ghost?.dismiss){ghost=null;return}
  const b=e.target.closest('[data-do]')
  if(b&&!b.disabled)action(b.dataset.do,b.dataset.value)
})
document.addEventListener('pointerdown',e=>{
  if(!dialog.open&&!kit.contains(e.target)&&!e.target.closest('[data-do="kit"]')&&kit.classList.contains('opened')){
    hideKit();e.stopPropagation()
  }
},true)
kit.onpointerdown=e=>{
  const b=e.target.closest('[data-do="agent"],[data-do="ability"],[data-do="utility"]')
  if(!b||e.button!==0)return
  b.setPointerCapture(e.pointerId)
  ghost={button:b,x:e.clientX,y:e.clientY}
}
kit.onpointermove=e=>{
  if(!ghost?.button)return
  if(!ghost.el&&Math.hypot(e.clientX-ghost.x,e.clientY-ghost.y)>6){
    const el=ghost.el=document.createElement('div')
    el.className='ghost';el.innerHTML=ghost.button.innerHTML;document.body.append(el)
  }
  if(ghost.el)ghost.el.style.transform=`translate(${e.clientX-22}px,${e.clientY-22}px)`
  if(ghost.el&&ghost.button.dataset.do==='ability'){
    hover={x:e.clientX,y:e.clientY,slot:ghost.button.dataset.value};draw()
  }
}
kit.onpointercancel=()=>{ghost?.el?.remove();ghost=null;hover=null;draw()}
kit.onpointerup=e=>{
  if(!ghost?.el){ghost=null;return}
  const {do:k,value:v}=ghost.button.dataset
  ghost.el.remove();ghost={dismiss:true};hover=null;draw()
  setTimeout(()=>{if(ghost?.dismiss)ghost=null},0)
  const p=point(e.clientX,e.clientY,false)
  if(p&&document.elementFromPoint(e.clientX,e.clientY)===canvas){choose(k,v);place(p);hideKit()}
}
$('inspector').oninput=e=>{
  const key=e.target.dataset.prop
  if(key&&selected()){
    pending??=snapshot()
    selected()[key]=Number(e.target.value);draw()
  }
}
$('inspector').onchange=()=>{if(pending){commit(pending);pending=null}}
document.addEventListener('keydown',e=>{
  if(dialog.open||e.target.matches('input,textarea,select')||drag&&e.key!=='Escape')return
  const k=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey
  if(k==='escape'){
    endGesture(true)
    if(show)presentation(false)
    else {hideKit();choose('select')}
  }else if(k==='arrowright'||k==='arrowleft'){gotoStep(page+(k==='arrowright'?1:-1))}
  else if(k===' '){space=true}
  else if(show)return
  else if(mod&&k==='z')action(e.shiftKey?'redo':'undo')
  else if(mod&&k==='y')action('redo')
  else if(mod&&k==='s'){save();message($('saved').textContent)}
  else if(mod&&k==='d')duplicate()
  else if(!mod&&(k==='backspace'||k==='delete'))erase(selection)
  else if(!mod&&keys[k])choose(keys[k])
  else return
  e.preventDefault()
})
window.addEventListener('keyup',e=>{if(e.code==='Space')space=false})
window.addEventListener('blur',()=>{space=false;endGesture()})
window.addEventListener('beforeunload',e=>{
  if(unwritten&&!backedUp){e.preventDefault();e.returnValue=true}
})
header()
const initialMap=maps.includes(query.get('map'))?query.get('map'):'lotus'
const recent=plans().find(m=>m.map.toLowerCase()===initialMap)
const initial=query.has('id')?stored(query.get('id')):recent&&stored(recent.id)
if(!initial&&query.has('id')){
  library(true)
  dialog.addEventListener('close',()=>{if(!plan&&!dialog.open)action('back')})
}else openPlan(initial||{plan:blank(initialMap)},Number.parseInt(query.get('step'),10)-1||0)
new ResizeObserver(draw).observe(field)
