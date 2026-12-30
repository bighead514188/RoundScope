import {choose,icon,num,safe,zone} from './ui.js'
import {english,zh} from './lexicon.js'
import {glyph} from './board-icons.js'
import {callouts} from './callouts.js'
import {assess} from './route-results.js'

const t=(cn,en)=>english?en:cn
const letters=['A','B'],other=l=>l==='A'?'B':'A'
const layers={
  setup:[t('准备期布防','Pre-round setups'),'#b8a2ff'],
  utility:[t('技能施放','Ability casts'),'#ffbd63'],
  operator:[t('开局持狙人','Starting holders'),'#ff7884']
}
const windows=[['early','0 – 10s'],['opening','0 – 20s'],['middle','20 – 40s']]
const validRadius=r=>Number.isInteger(r)&&r>=3&&r<=15
const validPoint=p=>Array.isArray(p)&&p.length===2&&p.every(n=>Number.isFinite(n)&&n>=0&&n<=1)
const validPath=p=>Array.isArray(p)&&p.length<=20&&p.every(validPoint)&&new Set(p.map(String)).size===p.length
const memory=new Map()

function draft(key){
  let value=memory.get(key)
  try{value=JSON.parse(sessionStorage.getItem(key))||value}catch{}
  return {
    paths:{A:validPath(value?.paths?.A)?value.paths.A:[],B:validPath(value?.paths?.B)?value.paths.B:[]},
    radius:validRadius(value?.radius)?value.radius:8,
    active:value?.active==='B'?'B':'A',
    visible:Object.fromEntries(Object.keys(layers).map(k=>[k,value?.visible?.[k]!==false]))
  }
}

function editor(data,map,state){
  const image=callouts[map]?`/art/tactical/${safe(map)}.svg`:`/art/maps/${safe(map)}.png`
  const legend=Object.entries(layers).map(([key,[name,color]])=>`<label style="--dot:${color}">
    <input type="checkbox" data-route-layer="${key}"${state.visible[key]?' checked':''}>
    ${name} · ${num(data.events.filter(e=>e.kind===key).length)}</label>`).join('')
  const sites=data.markers.filter(p=>p.site).map(p=>`<b style="left:${p.xy[0]*100}%;top:${p.xy[1]*100}%">${safe(p.name.split(' ')[0])}</b>`).join('')
  return `<div class="route-editor">
    <div class="route-options">
      ${choose('window',data.window,windows,t('观察时段','Time window'))}
      <label>${t('半径','Radius')} <input type="range" min="3" max="15" step="1" data-route-radius value="${state.radius}"><output></output></label>
    </div>
    <div class="route-tools">
      ${letters.map(l=>`<button data-route-path="${l}"><b>${l}</b><span></span></button>`).join('')}
      <button data-route-action="copy">${glyph('copy',15)}<span></span></button>
      <button data-route-action="undo">${glyph('undo',15)}${t('撤销','Undo')}</button>
      <button data-route-action="clear">${glyph('trash',15)}${t('清空','Clear')}</button>
    </div>
    <small class="route-hint" role="status"></small>
    <div class="route-stage">
      <img alt="${safe(zh(map))}" draggable="false" src="${image}">
      <canvas width="1000" height="1000" aria-hidden="true"></canvas>
      ${sites}
      <svg viewBox="0 0 1000 1000" data-route-canvas tabindex="0" aria-label="${t('点击添加路径点，拖动调整','Click to add points and drag to adjust')}"></svg>
      <div class="route-tooltip" hidden></div>
    </div>
    <div class="route-legend">${legend}</div>
    <small>${t('图层只控制显示。各时段都包含准备期布防。标记是对手的观测位置，无法确定道具落点、视线或路线是否可通行。',
      'Layer switches affect display only. All windows include pre-round setups. Observed positions cannot establish device locations, sightlines or walkability.')}</small>
  </div>`
}

function line(letter,path,scale,radius,selected){
  if(!path.length)return ''
  const points=path.map(([x,y])=>[x*1000,y*1000])
  const band=path.map(([x,y])=>[x*scale[0],y*scale[1]])
  return `<g data-path="${letter}" class="${selected?'chosen':''}">
    <polyline class="route-band" points="${band.join(' ')}" stroke-width="${radius*2}" transform="scale(${1000/scale[0]} ${1000/scale[1]})"/>
    <polyline data-route-line="${letter}" points="${points.join(' ')}"/>
    ${points.map(([x,y],i)=>`<circle data-path="${letter}" data-route-point="${i}" cx="${x}" cy="${y}" r="${selected?14:11}"/>
      <text x="${x}" y="${y}">${i||letter}</text>`).join('')}
  </g>`
}

export function routes(root,data,ctx){
  const {team,opponent,map,side}=ctx.scope
  const key='roundscope:routes:1:'+JSON.stringify([team,opponent,map,side])
  const state=draft(key)
  // A restored draft can still be undone a vertex at a time.
  const history=Object.fromEntries(letters.map(l=>[l,state.paths[l].map((_,i,path)=>path.slice(0,i))]))
  let drag,highlight,timer
  root.innerHTML=`<div class="routes"><div class="prep-info">
    <h2>${icon('map')}${t('战术路线风险评估','Route risk assessment')}</h2>
    <p>${t('有观测位置的对手回合','Opponent rounds with positions')} · ${num(data.eligible)} / ${num(data.n)}</p>
  </div><div class="route-layout">${editor(data,map,state)}<div class="route-result"></div></div></div>`
  const get=s=>root.querySelector(s)
  const svg=get('[data-route-canvas]'),tip=get('.route-tooltip')
  const copy=get('[data-route-action=copy]'),undo=get('[data-route-action=undo]'),clear=get('[data-route-action=clear]')
  const radius=get('[data-route-radius]')
  const events=data.events.filter(e=>validPoint(e.xy)&&Object.hasOwn(layers,e.kind))
  function save(){
    memory.set(key,state)
    try{sessionStorage.setItem(key,JSON.stringify(state))}catch{}
  }
  function dots(){
    const c=get('.route-stage canvas').getContext('2d')
    c.clearRect(0,0,1000,1000)
    c.globalAlpha=.78
    c.strokeStyle='#101820'
    c.lineWidth=2
    for(const {kind,xy} of events){
      if(!state.visible[kind])continue
      c.fillStyle=layers[kind][1]
      c.beginPath()
      c.arc(xy[0]*1000,xy[1]*1000,7,0,Math.PI*2)
      c.fill()
      c.stroke()
    }
  }
  function paint(){
    const {active,paths,radius}=state
    const points=drag?{...paths,[active]:drag.preview}:paths
    let overlay=''
    if(highlight){
      const [letter,i]=highlight
      const segment=points[letter].slice(i,i+2)
      if(segment.length===2)overlay=`<polyline data-route-highlight="${letter}" points="${segment.map(([x,y])=>[x*1000,y*1000]).join(' ')}"/>`
    }
    svg.innerHTML=overlay+[other(active),active].map(l=>line(l,points[l],data.scale,radius,l===active)).join('')
    get('.route-options output').textContent=radius+' m'
  }
  function render(){
    const {active,paths}=state
    for(const b of root.querySelectorAll('[data-route-path]')){
      const l=b.dataset.routePath
      b.setAttribute('aria-pressed',l===active)
      b.querySelector('span').textContent=paths[l].length+'/20'
    }
    copy.disabled=paths[active].length<2
    copy.querySelector('span').textContent=t('复制到 ','Copy to ')+other(active)
    clear.disabled=!paths[active].length
    undo.disabled=!history[active].length
    get('.route-hint').textContent=paths[active].length===20?
      t('已达到 20 点上限，可拖动或撤销。','20-point limit reached. Drag or undo to revise.'):
      t('依次点选 2–20 个位置，拖动圆点调整。色带表示评估半径。','Tap 2–20 points in order. Drag points to edit. Bands show the assessment radius.')
    paint()
  }
  function evaluate(){
    clearTimeout(timer)
    timer=null
    if(ctx.signal?.aborted)return
    highlight=null
    save()
    render()
    assess(get('.route-result'),ctx,data,{...state.paths},state.radius,(letter,i)=>{
      highlight=letters.includes(letter)&&Number.isInteger(i)&&i>=0?[letter,i]:null
      paint()
      if(highlight)svg.scrollIntoView({block:'nearest'})
    })
  }
  function update(path,letter=state.active){
    if(!validPath(path)){
      get('.route-hint').textContent=t('两个顶点不能重合，请稍微错开。','Keep each vertex distinct. Move the point a little farther.')
      return paint()
    }
    history[letter].push(state.paths[letter])
    if(history[letter].length>50)history[letter].shift()
    state.active=letter
    state.paths[letter]=path
    evaluate()
  }
  for(const b of root.querySelectorAll('[data-route-path]'))b.onclick=()=>{
    state.active=b.dataset.routePath
    highlight=null
    save();render()
  }
  const windowSelect=get('[data-choice=window]')
  windowSelect.onchange=()=>ctx.change({window:windowSelect.value})
  copy.onclick=()=>update(state.paths[state.active].slice(),other(state.active))
  clear.onclick=()=>update([])
  undo.onclick=()=>{
    state.paths[state.active]=history[state.active].pop()
    evaluate()
  }
  for(const b of root.querySelectorAll('[data-route-layer]'))b.onchange=()=>{
    state.visible[b.dataset.routeLayer]=b.checked
    save();dots()
  }
  radius.oninput=()=>{
    state.radius=Number(radius.value)
    save();paint()
    clearTimeout(timer)
    timer=setTimeout(evaluate,180)
  }
  radius.onchange=()=>{
    if(timer||state.radius!==Number(radius.value)){
      state.radius=Number(radius.value)
      evaluate()
    }
  }
  ctx.signal?.addEventListener('abort',()=>clearTimeout(timer),{once:true})

  function location(e){
    const r=svg.getBoundingClientRect()
    const clamp=v=>Math.max(0,Math.min(1,Math.round(v*100000)/100000))
    return [clamp((e.clientX-r.left)/r.width),clamp((e.clientY-r.top)/r.height)]
  }
  function nearest(items,e,point,range){
    const [u,v]=location(e)
    let distance=range/svg.getBoundingClientRect().width,index=-1
    items.forEach((item,i)=>{
      const p=point(item)
      if(!p)return
      const d=Math.hypot(u-p[0],v-p[1])
      if(d<distance){index=i;distance=d}
    })
    return index
  }
  const vertex=e=>nearest(state.paths[state.active],e,p=>p,e.pointerType==='touch'?16:10)
  svg.onpointerdown=e=>{
    if(drag||e.button!==0||!e.isPrimary)return
    tip.hidden=true
    const path=state.paths[state.active]
    const i=vertex(e)
    if(i===-1&&path.length>=20)return
    svg.setPointerCapture(e.pointerId)
    drag={id:e.pointerId,index:i<0?path.length:i,preview:path.slice(),x:e.clientX,y:e.clientY}
    highlight=null
    move(e)
  }
  function move(e){
    if(drag.id!==e.pointerId)return
    const old=state.paths[state.active][drag.index]
    drag.preview[drag.index]=old&&Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<=2?old:location(e)
    paint()
  }
  svg.onpointermove=e=>{
    if(drag)return move(e)
    if(e.pointerType==='touch')return
    svg.style.cursor=vertex(e)>=0?'grab':'crosshair'
    const event=events[nearest(events,e,p=>state.visible[p.kind]&&p.xy,10)]
    tip.hidden=!event
    if(!event)return
    tip.innerHTML=`${safe(event.name)} · ${safe(zh(event.ability))}<br>${zone(event.zone)} · ${event.t/1000}s`
    tip.style.left=Math.min(innerWidth-tip.offsetWidth-8,e.clientX+12)+'px'
    tip.style.top=Math.min(innerHeight-tip.offsetHeight-8,e.clientY+12)+'px'
  }
  svg.onpointerleave=()=>{tip.hidden=true}
  svg.onpointerup=e=>{
    if(drag?.id!==e.pointerId)return
    move(e)
    const path=drag.preview
    drag=null
    if(String(path)!==String(state.paths[state.active]))update(path)
    else paint()
  }
  svg.onpointercancel=svg.onlostpointercapture=e=>{
    if(drag?.id===e.pointerId){drag=null;paint()}
  }
  dots()
  evaluate()
}
