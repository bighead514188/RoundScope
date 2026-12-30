import {$,safe,zone,btn,icon,eventTime} from './ui.js'
import {zh,english} from './lexicon.js'
import {callouts} from './callouts.js'
import {glyph} from './board-icons.js'

export function radar(name,marks,replay=false){
  const labels=marks.filter(p=>p.site).map(p=>`<span style="left:${p.xy[0]*100}%;top:${p.xy[1]*100}%">${safe(p.name.split(' ')[0])}</span>`).join('')
  const areas=(callouts[name]||[]).filter(p=>!p.site).map(p=>`<b style="left:${p.x*100}%;top:${p.y*100}%">${safe(english?p.en:p.zh)}</b>`).join('')
  const url=callouts[name]?`/art/tactical/${safe(name)}.svg`:`/art/maps/${safe(name)}.png`
  return `<div class="radar ${replay?'review-map':''}" id="${replay?'replay-map':'main-map'}">
    <div class="plot"><img src="${url}" draggable="false" alt="${safe(zh(name))} ${english?"map":"地图"}"><canvas width="640" height="640"></canvas>
    <div class="labels">${labels}${areas}</div><div class="pieces"></div></div>
    <div class="ticks"></div>
    <div class="zoom">${btn('zoom',glyph('pin',16),'','names',english?'Area labels · Zoom for more':'点位名称 · 放大查看更多')}${[['add',english?'Zoom in':'放大'],['minus',english?'Zoom out':'缩小'],['reset',english?'Reset view':'还原视角']].map(([k,v])=>btn('zoom',icon(k,16),'',k,v)).join('')}</div>
    ${replay?'':`<div class="gradient"><span>${english?'Low':'低'}</span><i></i><span>${english?'High':'高'}</span></div>`}
  </div>`
}

// Compact Gaussian kernel in normalized map coordinates. Scale within this view only.
const size=640
const colors=[[16,112,221,0],[17,137,253,124],[0,221,217,175],[73,247,177,209],[251,240,93,239],[255,136,51,248],[255,49,70,255],[255,76,79,255]]
const lut=Array.from({length:256},(_,i)=>{
  const t=i*(colors.length-1)/255, k=Math.min(colors.length-2,Math.floor(t))
  return colors[k].map((v,c)=>Math.round(v+(colors[k+1][c]-v)*(t-k)))
})
function heat(ctx,dots){
  if(!dots.length)return
  const grid=new Float32Array(size*size), r=38, sigma=14
  const kernel=Array.from({length:2*r+1},(_,k)=>Math.exp(-((k-r)**2)/(2*sigma**2)))
  for(const {xy} of dots){
    const x=Math.round(xy[0]*size),y=Math.round(xy[1]*size)
    for(let v=Math.max(0,y-r);v<=Math.min(size-1,y+r);v++){
      let base=v*size
      for(let u=Math.max(0,x-r);u<=Math.min(size-1,x+r);u++)
        grid[base+u]+=kernel[u-x+r]*kernel[v-y+r]
    }
  }
  const img=ctx.createImageData(size,size), data=img.data
  let peak=0
  for(let i=0;i<grid.length;i++)peak=Math.max(peak,grid[i])
  for(let i=0;i<grid.length;i++){
    if(grid[i]<.04)continue
    const idx=Math.min(255,Math.trunc((grid[i]/peak)**.47*294))
    data.set(lut[idx],i*4)
  }
  ctx.putImageData(img,0,0)
}
export function plot(el,dots,mode,open){
  const canvas=el.querySelector('canvas'),ctx=canvas.getContext('2d')
  const good=dots.filter(p=>p.xy)
  ctx.clearRect(0,0,size,size)
  if(mode==='heat')heat(ctx,good)
  else{
    ctx.fillStyle='rgba(69,249,200,.72)';ctx.strokeStyle='rgba(4,29,34,.8)'
    for(const p of good){
      ctx.beginPath();ctx.arc(p.xy[0]*size,p.xy[1]*size,good.length>250?3.5:5.5,0,Math.PI*2);ctx.fill();ctx.stroke()
    }
  }
  el.classList.toggle('scatter',mode!=='heat')
  const near=e=>{
    const r=canvas.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height
    return good.map(p=>[Math.hypot(p.xy[0]-x,p.xy[1]-y),p]).filter(([d])=>d<(mode==='heat'?.045:.022)).sort((a,b)=>a[0]-b[0]).map(v=>v[1])
  }
  const tip=$('tooltip')
  canvas.onmousemove=e=>{
    if(e.buttons)return
    const points=near(e),p=points[0]
    tip.hidden=!p
    if(!p)return
    tip.innerHTML=`<strong>${zone(p.zone)} · ${english?`${points.length} nearby`:`附近 ${points.length} 个点`}</strong><br>${safe(p.name)}　${safe(zh(p.ability))}　${eventTime(p)}<br><small>${english?'Click to review rounds':'点击查看关联回合'}</small>`
    tip.style.left=Math.min(innerWidth-260,e.clientX+14)+'px'
    tip.style.top=Math.min(innerHeight-112,e.clientY+14)+'px'
  }
  canvas.onmouseleave=()=>{tip.hidden=true}
  canvas.onclick=e=>{
    tip.hidden=true
    if(el.dataset.dragged==='yes')return
    const points=near(e)
    if(points.length)open(points)
  }
}
export function zoomable(el){
  const surface=el.querySelector('.plot')
  let z=1,x=0,y=0,drag
  function apply(){
    const limit=(z-1)*surface.offsetWidth/2
    x=Math.max(-limit,Math.min(limit,x));y=Math.max(-limit,Math.min(limit,y))
    surface.style.transform=`translate(${x}px,${y}px) scale(${z})`
    el.style.setProperty('--iz',1/z)
    surface.style.touchAction=z>1?'none':'pan-y'
  }
  el.querySelectorAll('.zoom button').forEach(b=>b.onclick=()=>{
    if(b.dataset.v==='names'){
      b.setAttribute('aria-pressed',el.classList.toggle('with-names'))
      return
    }
    z=b.dataset.v==='reset'?1:Math.max(1,Math.min(5,z+(b.dataset.v==='add'?.5:-.5)))
    apply()
  })
  function layout(){
    const bounds=[]
    for(const node of surface.querySelectorAll('.labels span,.labels b')){
      node.style.visibility=''
      const r=node.getBoundingClientRect()
      if(node.tagName==='B'&&bounds.some(p=>p.left<r.right+2&&p.right>r.left-2&&p.top<r.bottom+1&&p.bottom>r.top-1))
        node.style.visibility='hidden'
      else bounds.push(r)
    }
  }
  new ResizeObserver(layout).observe(surface)
  new MutationObserver(layout).observe(el,{attributes:true,attributeFilter:['style','class']})
  surface.onpointerdown=e=>{
    el.dataset.dragged='no'
    if(z===1)return
    drag={startX:e.clientX,startY:e.clientY,x,y}
    e.target.setPointerCapture(e.pointerId)
  }
  surface.onpointermove=e=>{
    if(!drag)return
    // Measure from pointerdown. A slow pan may move only one pixel per event.
    const dx=e.clientX-drag.startX,dy=e.clientY-drag.startY
    if(Math.hypot(dx,dy)>3)el.dataset.dragged='yes'
    x=drag.x+dx;y=drag.y+dy;apply()
  }
  surface.onpointerup=surface.onpointercancel=()=>{drag=null}
}
