import {mapUnitsPerMeter} from './callouts.js'
import {english} from './lexicon.js'
import {abilityRange} from './ability-ranges.js'
import {$,safe} from './ui.js'

const tr=(zh,en)=>english?en:zh
const rad=Math.PI/180
const guide='#ffda89'
export const directional=r=>r?.shape==='cone'||r?.shape==='line'

// Both canvases use the same 1000-unit map. Angle 0 points up, clockwise is positive.
// Stroke weight is a UI affordance. Only dimensions supplied by the dictionary use metres.
function footprint(c,r,x,y,angle,unit,color,weight){
  c.save()
  c.translate(x,y)
  c.rotate(angle*rad)
  c.strokeStyle=color
  c.fillStyle=color+'36'
  c.lineJoin='round'
  c.lineWidth=weight
  c.setLineDash([weight*2.5,weight*1.7])
  c.beginPath()
  if(r.shape==='line'){
    const len=r.length*unit,w=r.width*unit
    const top=r.anchor==='center'?-len/2:-len
    if(w)c.rect(-w/2,top,w,len)
    else{
      c.moveTo(0,top);c.lineTo(0,top+len)
      for(const y of [top,top+len]){
        c.moveTo(-2*weight,y);c.lineTo(2*weight,y)
      }
    }
  }else if(r.shape==='cone'){
    const half=r.angle*rad/2
    c.moveTo(0,0)
    c.arc(0,0,r.radius*unit,-Math.PI/2-half,-Math.PI/2+half)
    c.closePath()
  }else c.arc(0,0,r.radius*unit,0,Math.PI*2)
  c.fill();c.stroke()
  c.restore()
}

function drawable(r){
  if(r?.shape==='line')return r.length>0
  return r?.radius>0&&(r.shape==='circle'||r.shape==='cone'&&r.angle>0)
}

export function drawRange(c,map,r,o,scale){
  const unit=mapUnitsPerMeter[map]
  if(!unit||!drawable(r))return
  footprint(c,r,o.x,o.y,o.angle||0,unit,o.color,Math.max(1.1,1.75/scale))
}

// Detached illustration with its own scale. No implicit mapping from cast position to target.
function sample(canvas,r){
  const c=canvas.getContext('2d')
  const line=r.shape==='line',cone=r.shape==='cone'
  const width=line?r.length:2*r.radius,height=line?r.width:cone?r.radius:2*r.radius
  const unit=Math.min(70/width,44/(height||1))
  c.scale(2,2)
  footprint(c,r,line&&r.anchor!=='center'?4:39,cone?47:25,line?90:0,unit,guide,1.6)
  const meters=[100,50,20,10,5,2,1,.5].find(n=>n*unit<=57)
  if(meters){
    const x=39-unit*meters/2
    c.fillStyle='#b5c9d9';c.font='10px Segoe UI';c.textAlign='center'
    c.fillRect(x,53,meters*unit,1)
    for(const px of [x,78-x])c.fillRect(px,51,1,5)
    c.fillText(meters+' m',39,66)
  }
}

export function replayRanges({map_name:map,patch},pause){
  const panel=$('range-info'),el=$('replay-map'),canvas=el.querySelector('canvas')
  const c=canvas.getContext('2d')
  canvas.width=canvas.height=1500
  c.scale(1.5,1.5)
  let last,trial,range
  function paint(){
    c.clearRect(0,0,1000,1000)
    if(!trial)return
    drawRange(c,map,range,trial,.5)
    if(range.anchor!=='self'){
      c.fillStyle=guide;c.beginPath();c.arc(trial.x,trial.y,6,0,Math.PI*2);c.fill()
    }
  }
  function place(xy){
    trial={x:xy[0]*1000,y:xy[1]*1000,color:guide,angle:Number($('range-angle')?.value||0)}
    paint()
  }
  const plot=el.querySelector('.plot')
  plot.onclick=e=>{
    if(!plot.classList.contains('can-try')||el.dataset.dragged==='yes')return
    pause()
    const b=plot.getBoundingClientRect()
    place([(e.clientX-b.left)/b.width,(e.clientY-b.top)/b.height])
    $('range-clear').hidden=false
  }
  return (cast,actor,enabled)=>{
    panel.hidden=!enabled
    const event=enabled?cast:null
    if(last===event)return
    last=event
    trial=null
    paint()
    plot.classList.remove('can-try')
    if(!event){
      panel.textContent=tr('点击技能事件查看范围示意。十字标记施法者位置，技能落点未知。',
        'Select a cast to preview its area. The cross marks the caster. Impact location is unknown.')
      return
    }
    range=abilityRange(actor?.agent,event.target_id,english,patch)
    const hasShape=drawable(range)&&mapUnitsPerMeter[map]
    const self=hasShape&&range.anchor==='self'&&event.xy
    const canTry=hasShape&&!self
    const hint=self?tr('虚线按施法点示意自身范围','Outline centered on caster'):
      (event.xy?tr('十字为施法点','Cross marks caster'):tr('施法坐标缺失','Caster location unavailable'))+
      (canTry?tr(' · 点击地图试放，落点未知',' · Click map to try a placement. Impact unknown.'):'')
    panel.innerHTML=`
      ${hasShape?'<canvas width="156" height="136" aria-hidden="true"></canvas>':''}
      <div class="range-copy">
        <div><b>${safe(actor?.player_name)} · ${safe(range.name)}</b> <strong>${safe(range.label)}</strong>
          <small>${tr('PC 参考值，可能与比赛版本不同','PC reference. Values may vary by patch.')}</small></div>
        <div>${safe(range.description)}</div>
        <div class="range-actions">
          <span>${hint}</span>
          ${canTry&&directional(range)?`<label>${tr('试放角度','Angle')}<input id="range-angle" type="range" min="-180" max="180" value="0" step="5"></label>`:''}
          ${canTry?`<button id="range-clear" type="button" hidden>${tr('清除试放','Clear preview')}</button>`:''}
        </div>
      </div>`
    if(hasShape)sample(panel.querySelector('canvas'),range)
    if(self)place(event.xy)
    if(canTry){
      plot.classList.add('can-try')
      $('range-clear').onclick=()=>{trial=null;paint();$('range-clear').hidden=true}
      if(directional(range))$('range-angle').oninput=e=>{
        if(trial){trial.angle=Number(e.target.value);paint()}
      }
    }
  }
}
