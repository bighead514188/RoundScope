import {safe, icon, ms} from './ui.js'
import {english, zh} from './lexicon.js'
import {callouts} from './callouts.js'

const t=(cn,en)=>english?en:cn
const stamp=value=>ms(value)+'.'+Math.floor(Math.abs(value)%1000/100)
const gameKey=r=>JSON.stringify([r.series_id,r.session_no,r.game_id])
export function videoRange(anchor,row,clip,duration){
  if(!anchor||anchor.game!==gameKey(row))return null
  const offset=anchor.second+(Date.parse(row.live_start)-anchor.live)/1000
  const start=offset+clip.start_ms/1000,end=offset+clip.end_ms/1000
  return start>=0&&end>start&&end<=duration?{offset,start,end}:null
}

// Draw observed snapshots only. No position interpolation across missing frames.
function paint(canvas,data,at){
  const c=canvas.getContext('2d'),size=canvas.width
  c.clearRect(0,0,size,size)
  const names=new Map(data.players.map(p=>[p.player_id,p]))
  const frame=data.frames.findLast(f=>f.t<=at)
  const colors=p=>p.team_id===data.round.team_id?'#55efc4':'#ff7884'
  c.font='bold 18px sans-serif'
  c.textAlign='center'
  c.lineWidth=4
  function dot(xy,label,color,r){
    const [x,y]=xy.map(v=>v*size)
    c.fillStyle=color
    c.strokeStyle='#091019'
    c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.stroke();c.fill()
    const tx=Math.max(70,Math.min(size-70,x)),ty=y<45?y+32:y-r-6
    c.strokeText(label,tx,ty,135)
    c.fillText(label,tx,ty,135)
  }
  for(const p of frame?.players||[]){
    if(p.alive!==true||!p.xy)continue
    const who=names.get(p.player_id)
    if(who)dot(p.xy,zh(who.agent),colors(who),12)
  }
  const recent=data.events.filter(e=>e.elapsed_ms<=at&&at-e.elapsed_ms<2400&&
    (e.kind==='player-used-ability'||e.kind==='player-killed-player'))
  const events=recent.slice(-3)
  for(const e of events){
    if(e.xy&&e.kind==='player-used-ability')dot(e.xy,zh(e.target_id),'#ffcb70',8)
  }
  const e=events.at(-1)
  if(!e)return at<0?t('准备期 · 只显示施法事件','Buy phase · casts only'):t('按时间切片显示存活选手','Live players at sampled positions')
  const action=e.kind==='player-used-ability'?zh(e.target_id):'→ '+(names.get(e.target_id)?.player_name||'')
  return `${stamp(e.elapsed_ms)} · ${names.get(e.actor_id)?.player_name||''} ${action}`
}

export function mountClips(root,ctx,onEnd){
  const map=encodeURIComponent(ctx.scope.map)
  const image=callouts[ctx.scope.map]?`/art/tactical/${map}.svg`:`/art/maps/${map}.png`
  root.innerHTML=`<section class="clip-player">
    <div class="clip-legend"><b class="mint"></b><b class="red"></b><small>${t('黄色为施法位置','Gold marks casts')}</small></div>
    <div class="clip-screen"><canvas width="880" height="880" style="background-image:url('${safe(image)}')"></canvas>
      <video hidden playsinline preload="metadata"></video></div>
    <div class="clip-event"></div>
    <div class="clip-controls">
      <button class="btn" data-clip-play aria-pressed="false"></button>
      <input data-clip-seek type="range" step="1" aria-label="${t('片段进度','Clip progress')}">
      <output></output>
    </div>
    <details><summary>${t('关联本地录像','Link local video')}</summary>
      <p>${t('选择此地图局的录像，拖动录像到当前回合屏障落下时，点击校准。仅在本页读取。同局按时间差定位，遇剪辑、暂停或延迟请重新校准。','Choose a video from this game. Seek to barrier drop in the selected round and sync. Files stay on this page. Re-sync after edits or pauses.')}</p>
      <input type="file" accept="video/*" aria-label="${t('本地录像','Local video')}">
      <div class="row"><button class="btn" data-sync disabled>${t('标为本回合 0 秒','Set round zero')}</button>
      <button class="btn" data-unsync disabled>${t('返回二维回放','Return to 2D')}</button></div>
      <small role="status"></small>
    </details>
  </section>`
  const $=selector=>root.querySelector(selector)
  const canvas=$('canvas'),video=$('video'),seek=$('[data-clip-seek]'),play=$('[data-clip-play]')
  const file=$('input[type=file]'),status=$('[role=status]'),sync=$('[data-sync]'),reset=$('[data-unsync]')
  let clip,row,data,request,frame,at,playing=false,started,base,objectURL,anchor,range
  function draw(next){
    at=Math.min(clip.end_ms,Math.max(clip.start_ms,Math.round(next)))
    seek.value=at
    $('output').textContent=stamp(at)+' / '+stamp(clip.end_ms)
    if(range)$('.clip-event').textContent=t('本地录像','Local video')+' · '+ms(video.currentTime*1000)
    else if(data)$('.clip-event').textContent=paint(canvas,data,at)
  }
  function pause(){
    playing=false
    cancelAnimationFrame(frame)
    video.pause()
    play.setAttribute('aria-pressed','false')
    play.innerHTML=icon('play',16)
    play.setAttribute('aria-label',t('播放','Play'))
  }
  function finish(){
    if(!playing)return
    pause()
    draw(clip.end_ms)
    onEnd()
  }
  function tick(now){
    if(!playing)return
    draw(range?(video.currentTime-range.offset)*1000:base+now-started)
    if(at>=clip.end_ms)return finish()
    frame=requestAnimationFrame(tick)
  }
  function start(){
    if(playing||play.disabled)return
    if(at>=clip.end_ms)draw(clip.start_ms)
    base=at;started=performance.now()
    playing=true
    play.setAttribute('aria-pressed','true')
    play.setAttribute('aria-label',t('暂停','Pause'))
    play.textContent='Ⅱ'
    if(range){
      video.currentTime=range.offset+at/1000
      const current=request
      video.play().catch(()=>{if(request===current&&range)pause()})
    }
    frame=requestAnimationFrame(tick)
  }
  play.onclick=()=>playing?pause():start()
  seek.oninput=()=>{
    pause()
    if(range)video.currentTime=range.offset+Number(seek.value)/1000
    draw(Number(seek.value))
  }
  function mode(){
    range=videoRange(anchor,row,clip,video.duration)
    const align=Boolean(objectURL&&!range)
    video.hidden=!range&&!align
    video.controls=align
    canvas.hidden=!video.hidden
    play.disabled=seek.disabled=align||!range&&!data
    sync.disabled=!objectURL||!Number.isFinite(video.duration)
    sync.textContent=range?t('重新校准','Re-sync'):t('标为本回合 0 秒','Set round zero')
    reset.disabled=!objectURL
    status.textContent=range?t('已校准，同一地图局内生效。','Synced for this game only.'):
      align?t('请定位本回合开局并校准。录像需覆盖整个片段。','Seek to round start and sync. The whole clip must fit in the video.'):''
    if(range)video.currentTime=range.offset+at/1000
    draw(at)
  }
  function unlink(){
    pause()
    if(objectURL)URL.revokeObjectURL(objectURL)
    objectURL=anchor=range=null
    video.removeAttribute('src')
    video.load()
    file.value=''
    mode()
  }
  reset.onclick=unlink
  file.onchange=()=>{
    const chosen=file.files[0]
    if(!chosen)return
    pause()
    if(objectURL)URL.revokeObjectURL(objectURL)
    anchor=null
    video.src=objectURL=URL.createObjectURL(chosen)
    mode()
  }
  video.onloadedmetadata=mode
  video.onerror=()=>{
    if(!objectURL)return
    unlink()
    status.textContent=t('无法播放此格式，请选择浏览器支持的录像。','Choose a browser-compatible video file.')
  }
  video.onended=()=>{if(range)finish()}
  sync.onclick=()=>{
    pause()
    if(range){
      anchor=null
      mode()
      return
    }
    anchor={game:gameKey(row),second:video.currentTime,live:Date.parse(row.live_start)}
    mode()
  }
  ctx.signal.addEventListener('abort',()=>{
    request?.abort();pause()
    if(objectURL)URL.revokeObjectURL(objectURL)
    video.removeAttribute('src')
  },{once:true})
  return {async load(next,round,autoplay=false){
    if(ctx.signal.aborted)return
    pause()
    request?.abort()
    request=new AbortController()
    const {signal}=request
    clip=next;row=round;data=null;at=clip.start_ms
    seek.min=clip.start_ms;seek.max=clip.end_ms
    canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height)
    $('.mint').textContent=row.team_name
    $('.red').textContent=row.opponent_name
    $('.clip-event').textContent=t('正在载入回放…','Loading replay…')
    mode()
    if(objectURL&&!range)$('details').open=true
    if(autoplay&&range)start()
    try{
      const response=await fetch('/api/replay?'+new URLSearchParams({rid:clip.rid}),{signal})
      if(!response.ok)throw new Error()
      const replay=await response.json()
      if(signal.aborted)return
      data=replay
      if(!objectURL){
        mode()
        if(autoplay)start()
      }
    }catch{
      if(!signal.aborted&&!range)$('.clip-event').textContent=t('回放载入失败，请重新选择片段。','Select the clip again to retry.')
    }
  }}
}
