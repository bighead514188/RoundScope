import {abilities} from './abilities.js'
import {callouts,mapUnitsPerMeter} from './callouts.js'
import {english,zh} from './lexicon.js'
import {glyph} from './board-icons.js'
import {abilityRange} from './ability-ranges.js'
import {drawRange} from './ranges.js'

export const asset=o=>o.kind==='agent'?`/art/agents/${o.agent}.png`:
  o.kind==='ability'?abilities[o.agent].find(a=>a.key===o.slot).icon:null
const mapURL=(map,start=false)=>`/art/tactical/${map}${start?'-start':''}.svg`
const tau=Math.PI*2
const pos=o=>[o.x,o.y]
const size=o=>o.size||1
// Reserve a visible gap around small circles. Toggling ranges never rewrites the plan.
export const iconLimit=(map,r)=>map&&r?.shape==='circle'?
  Math.max(.4,Math.min(3,Math.floor(r.radius*mapUnitsPerMeter[map]*.7/19*10)/10)):3
const svgPaths=new Map()
const textFont='bold 23px "Segoe UI","Microsoft YaHei",sans-serif'
const pathKinds=new Set(['arrow','dash','line','circle','rect','pen'])
export const isShape=o=>pathKinds.has(o.kind)
function geometry(o){
  const p=new Path2D(),[x,y]=o.points.at(-1)
  if(o.kind==='circle')p.arc(o.x,o.y,Math.hypot(x-o.x,y-o.y),0,tau)
  else if(o.kind==='rect')p.rect(o.x,o.y,x-o.x,y-o.y)
  else{
    p.moveTo(o.x,o.y)
    for(const pt of o.points)p.lineTo(...pt)
  }
  return p
}
function ink(c,o,selected){
  const p=geometry(o)
  c.save()
  c.lineCap=c.lineJoin='round'
  c.strokeStyle=o.color
  if(o.kind==='rect'||o.kind==='circle'){
    c.fillStyle=o.color+'24'
    c.fill(p)
  }
  if(selected){c.lineWidth=o.width+7;c.strokeStyle='#ffffff69';c.stroke(p)}
  c.lineWidth=o.width
  c.strokeStyle=o.color
  c.shadowColor='#09101caa';c.shadowBlur=2
  if(o.kind==='dash')c.setLineDash([14,11])
  c.stroke(p)
  if(o.kind==='dash'||o.kind==='arrow'){
    const [x,y]=o.points.at(-1), r=10+o.width*1.8
    c.translate(x,y);c.rotate(Math.atan2(y-o.y,x-o.x))
    c.fillStyle=o.color
    c.beginPath();c.moveTo(4,0);c.lineTo(-r,-r*.52);c.lineTo(-r*.68,0);c.lineTo(-r,r*.52);c.closePath();c.fill()
  }
  c.restore()
}
function badge(c,icon){
  if(!svgPaths.has(icon))svgPaths.set(icon,new Path2D(glyph(icon).match(/<path d="([^"]+)"/)[1]))
  c.save();c.translate(-12,-12);c.lineWidth=2.1
  c.lineJoin=c.lineCap='round';c.stroke(svgPaths.get(icon));c.restore()
}
function disc(c,r){
  c.beginPath();c.arc(0,0,r,0,tau);c.closePath()
}
const labelWidth=(c,o)=>Math.min(670,c.measureText(o.text||'').width)+22
function marker(c,o,selected,flip,get,limit=3){
  const img=asset(o),r=o.kind==='agent'?24:19
  c.save();c.translate(o.x,o.y)
  if(flip)c.rotate(Math.PI)
  const scale=Math.min(size(o),limit)
  c.scale(scale,scale)
  if((o.kind==='agent'&&o.angle!=null)||o.utility==='wall'){
    c.save()
    c.rotate((o.angle||0)*Math.PI/180+(flip?Math.PI:0))
    c.fillStyle=o.color
    if(o.kind==='agent'){
      c.beginPath();c.moveTo(0,-36);c.lineTo(9,-24);c.lineTo(-9,-24);c.fill()
    }else{
      c.fillStyle=o.color+'b0';c.fillRect(-80,-7,160,14)
      c.strokeStyle=o.color;c.lineWidth=2;c.strokeRect(-80,-7,160,14)
    }
    c.restore()
  }
  if(o.utility==='smoke'||o.utility==='fire'||o.utility==='recon'){
    disc(c,o.utility==='recon'?80:43)
    c.fillStyle=o.color+'36';c.fill()
    c.strokeStyle=o.color+'cc';c.lineWidth=2
    c.setLineDash([7,5]);c.stroke();c.setLineDash([])
  }
  c.fillStyle='#0b1623';c.strokeStyle=o.color;c.lineWidth=3
  c.shadowColor='#01070dcc';c.shadowBlur=5;c.shadowOffsetY=2
  if(o.kind==='text'){
    c.font=textFont
    const w=labelWidth(c,o)
    c.beginPath();c.roundRect(-w/2,-20,w,40,7);c.fill();c.shadowBlur=0
    if(selected){c.lineWidth=2;c.stroke()}
    c.fillStyle=o.color;c.fillText(o.text||'',0,0,w-22)
  }else{
    disc(c,r);c.fill();c.shadowBlur=0;c.shadowOffsetY=0
    const icon=img&&get(img)
    if(icon?.naturalWidth){
      c.save();c.clip()
      if(o.kind==='agent'){
        c.fillStyle=o.color+'42';c.fillRect(-r,-r,r*2,r*2)
        c.drawImage(icon,-r,-r,r*2,r*2)
      }else c.drawImage(icon,-13,-13,26,26)
      c.restore()
    }else if(o.kind==='number'){
      c.fillStyle=o.color;c.font='bold 22px Arial';c.fillText(o.text||'1',0,1,31)
    }else if(!img)badge(c,o.utility||'pin')
    disc(c,r)
    if(selected&&o.kind==='ability')c.strokeStyle='#fff'
    c.stroke()
    if(selected&&o.kind!=='ability'){
      disc(c,r+6);c.strokeStyle='#fff';c.lineWidth=2;c.setLineDash([5,4]);c.stroke()
    }
    if(o.estimated){
      c.translate(19,19)
      disc(c,12);c.fillStyle='#08131f';c.fill()
      c.fillStyle='#ffd475';c.font='bold 22px Arial';c.fillText('≈',0,1)
    }
  }
  c.restore()
}

export function hit(c,items,x,y,rangeMap){
  c.save();c.resetTransform();c.font=textFont
  for(let i=items.length-1;i>=0;i--){
    const o=items[i]
    const scale=rangeMap&&o.kind==='ability'?Math.min(size(o),Math.max(1,iconLimit(rangeMap,abilityRange(o.agent,o.slot)))):size(o)
    const dx=(x-o.x)/scale,dy=(y-o.y)/scale
    let found
    if(isShape(o)){
      c.lineWidth=o.width+18
      found=c.isPointInStroke(geometry(o),x,y)
    }else if(o.kind==='text')found=Math.abs(dx)<labelWidth(c,o)/2&&Math.abs(dy)<23
    else if(o.utility==='wall'){
      const a=(o.angle||0)*Math.PI/180
      found=Math.hypot(dx,dy)<25||(Math.abs(dx*Math.cos(a)+dy*Math.sin(a))<82&&Math.abs(dy*Math.cos(a)-dx*Math.sin(a))<14)
    }else found=Math.hypot(dx,dy)<27
    if(found){c.restore();return i}
  }
  c.restore();return -1
}
export function move(o,dx,dy){
  const p=[pos(o),...(o.points||[])]
  let mx=dx,my=dy
  for(const [x,y] of p){
    mx=Math.max(-x,Math.min(1000-x,mx))
    my=Math.max(-y,Math.min(1000-y,my))
  }
  const copy={...o,x:o.x+mx,y:o.y+my}
  // A coach's manually placed point no longer represents a replay estimate.
  if(copy.estimated&&(mx||my))delete copy.estimated
  if(o.points)copy.points=o.points.map(([x,y])=>[x+mx,y+my])
  return copy
}
function labels(c,map,flip,show,scale){
  const used=[]
  for(const site of [true,false]){
    if(!site&&!show)break
    for(const p of callouts[map].filter(v=>v.site===site)){
      const name=english?p.en:p.zh
      const x=p.x*1000,y=p.y*1000
      const font=site?Math.max(17,Math.min(31,18/scale)):Math.max(8,Math.min(21,11.5/scale))
      c.font=`${site?800:500} ${font}px "Segoe UI","Microsoft YaHei",sans-serif`
      const w=c.measureText(name).width/2+5,h=font*.65
      if(!site&&used.some(r=>Math.abs(r.x-x)<r.w+w&&Math.abs(r.y-y)<r.h+h))continue
      used.push({x,y,w,h})
      c.save();c.translate(x,y)
      if(flip)c.rotate(Math.PI)
      c.strokeStyle='#0b1821';c.lineWidth=site?5:3
      c.fillStyle=site?'#ffdc8b':'#d5e5ef'
      c.strokeText(name,0,0);c.fillText(name,0,0)
      c.restore()
    }
  }
}

// The viewport, artwork and annotations all use one 1000 × 1000 coordinate system.
export function renderer(refresh,failed){
  const images=new Map()
  function get(url){
    if(!images.has(url)){
      const image=new Image()
      image.onload=refresh
      image.onerror=failed
      image.src=url
      images.set(url,image)
    }
    return images.get(url)
  }
  function paint(c,map,items,view,selection=-1,laser=null,preview=null){
    c.save()
    c.textAlign='center';c.textBaseline='middle';c.lineJoin='round'
    if(view.flip){c.translate(1000,1000);c.rotate(Math.PI)}
    const base=get(mapURL(map))
    if(base.naturalWidth)c.drawImage(base,0,0,1000,1000)
    if(view.barriers){
      const overlay=get(mapURL(map,true))
      if(overlay.naturalWidth)c.drawImage(overlay,0,0,1000,1000)
    }
    const limits=[]
    if(view.ranges){
      c.save()
      c.beginPath();c.rect(0,0,1000,1000);c.clip()
      items.forEach((o,i)=>{
        if(o.kind!=='ability')return
        const r=abilityRange(o.agent,o.slot)
        drawRange(c,map,r,o,view.scale)
        limits[i]=iconLimit(map,r)
      })
      if(preview)drawRange(c,map,abilityRange(preview.agent,preview.slot),preview,view.scale)
      c.restore()
    }
    labels(c,map,view.flip,view.names,view.scale)
    items.forEach((o,i)=>{
      if(isShape(o))ink(c,o,i===selection)
      else marker(c,o,i===selection,view.flip,get,limits[i])
    })
    if(laser){
      c.translate(laser.x,laser.y);disc(c,6/view.scale);c.shadowColor='#ff5369'
      c.shadowBlur=12;c.fillStyle='#ff3549';c.fill()
      c.strokeStyle='white';c.lineWidth=1.5/view.scale;c.stroke()
    }
    c.restore()
  }
  async function png(plan,index,view){
    const page=plan.steps[index],map=plan.map
    const urls=[mapURL(map),...page.items.map(asset).filter(Boolean)]
    if(view.barriers)urls.push(mapURL(map,true))
    await Promise.all(urls.map(url=>get(url).decode()))
    const out=document.createElement('canvas')
    out.width=2100
    const c=out.getContext('2d')
    const noteFont='30px "Segoe UI",sans-serif'
    c.font=noteFont
    const lines=['']
    if(view.ranges&&page.items.some(o=>o.kind==='ability')){
      lines[0]=english?'Dashed ability areas are approximate planning guides. Terrain and patch changes may alter coverage.':
        '技能虚线仅供推演，实际覆盖受地形和版本影响。'
      lines.push('')
    }
    for(const ch of page.note.replace(/\s+/g,' ').trim()){
      if(c.measureText(lines.at(-1)+ch).width>1990)lines.push('')
      lines[lines.length-1]+=ch
    }
    out.height=2240+42*(lines.length-1)
    c.fillStyle='#0c151f';c.fillRect(0,0,out.width,out.height)
    c.fillStyle='#54edc4';c.font='italic 800 45px Brand, sans-serif'
    c.fillText('ROUNDSCOPE',54,70)
    c.font='bold 37px "Segoe UI",sans-serif';c.fillStyle='#edf5ff'
    c.fillText(`${zh(map)}   /   ${plan.title}  ·  ${index+1}  ${page.title}`,375,69,1650)
    c.save();c.translate(50,108);c.scale(2,2)
    paint(c,map,page.items,{...view,scale:1.05})
    c.restore()
    c.font=noteFont;c.fillStyle='#cfdfec'
    lines.forEach((text,i)=>c.fillText(text,52,2182+42*i))
    return new Promise((resolve,reject)=>out.toBlob(blob=>blob?resolve(blob):reject(new Error('PNG'))))
  }
  return {paint,png}
}
