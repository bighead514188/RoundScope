import {zh,english} from './lexicon.js'
export const $ = (id)=> document.getElementById(id)
export const safe = (s)=> String(s ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
export const num = n=>n==null?'—':n.toLocaleString('en-US')
export const pct = (v,prec=1)=> v==null?'—':(100*v).toFixed(prec)+'%'
export const fixed = (n,d=1)=> n==null?'—':n.toFixed(d)
export const ms = n=> n==null?'—': (n<0?'−':'') + Math.floor(Math.abs(n)/60000)+':'+String(Math.floor(Math.abs(n)/1000)%60).padStart(2,'0')
export const side = s=> s==='attacker'?'进攻':s==='defender'?'防守':'全阵营'
export const buyNames = {pistol:'手枪局',eco:'节省',light:'轻装',mixed:'混装',full:'全装',unknown:'未知'}
export function filterLabels(s,map){
  const opponent=map.games.find(g=>g.opponent===s.against)?.name||s.against
  const labels={patch:'版本 '+s.patch,against:'对阵 '+opponent,buy:buyNames[s.buy],series:'系列赛 '+s.series,
    composition:s.composition.split('+').map(zh).join(' · '),weapon:'持有 '+zh(s.weapon)}
  return Object.entries(labels).filter(([key])=>s[key])
}
export const windows = {opening:'前 20 秒',early:'0 – 10 秒',early_full:'前 10 秒 · 排除短回合',late:'10 – 20 秒',middle:'20 – 40 秒',end:'40 秒后',round:'整回合',prep:'准备阶段'}
export const eventTime=point=>point.phase==='buy'?(english?'Pre-round':'准备期'):(point.t/1000).toFixed(1)+'s'
export function zone(s){
  if(english)return safe(s==='未分区'?'Unassigned':s)
  return safe((s||'').replace(/Attacker Side Spawn/g,'进攻方出生点').replace(/Defender Side Spawn/g,'防守方出生点')
    .replace(' Site',' 包点').replace(' Lobby',' 大厅').replace(' Main',' 大道').replace(' Link',' 连接').replace(' Tree',' 树屋')
    .replace(' Stairs',' 楼梯').replace(' Mound',' 土丘').replace(' Garage',' 车库').replace(' Long',' 长廊').replace(' Short',' 小道')
    .replace(' Root',' 树根').replace(' Rubble',' 碎石').replace(' Door',' 门').replace(' Hall',' 通道').replace(' Waterfall',' 瀑布')
    .replace(' Bend',' 拐角').replace(' Top',' 高台').replace(' Bottom',' 下层').replace(' Drop',' 下落点').replace(' Hut',' 小屋'))
}
const icons={
  profiles:'M4 4l8-2 8 2v12l-8 6-8-6zM15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0M7.5 16c.7-3 8.3-3 9 0',
  hexagon:'M12 2l9 5v10l-9 5-9-5V7zM12 6l5 4-2 6-6 1-2-8z',
  overview:'M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z',
  map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16M15 5v16',
  users:'M15.5 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M12.5 7.5a3.75 3.75 0 1 0-7.5 0 3.75 3.75 0 1 0 7.5 0 M16 4a3.6 3.6 0 0 1 0 7M17 15a5 5 0 0 1 5 5v1',
  brain:'M4 4l5 5m0-5L4 9M15 15l5 5m0-5-5 5M7 17a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0M7 17c7-2 2-10 13-11m-4-3 4 3-3 4',
  chart:'M3 3v18h18M7 16l4-5 4 2 6-8M17 5h4v4',
  replay:'M10 8l6 4-6 4zM21.5 12a9.5 9.5 0 1 0-19 0 9.5 9.5 0 1 0 19 0',
  data:'M3 6c0-5 18-5 18 0S3 11 3 6v12c0 5 18 5 18 0V6M3 12c0 5 18 5 18 0',
  help:'M12 17v.1M9 9a3 3 0 1 1 4 2.8c-1 .4-1 1-1 2M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0',
  export:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  next:'M9 6l6 6-6 6', down:'M6 9l6 6 6-6', arrow:'M4 12h16m-6-6 6 6-6 6', close:'M5 5l14 14M5 19 19 5',
  all:'M12 2l9 5-9 5-9-5zM3 12l9 5 9-5M3 17l9 5 9-5',
  defender:'M12 2l8 3v7c0 5-5 8-8 10-3-2-8-5-8-10V5zM12 6v11',
  attacker:'M3 3l4 1 12 12-3 3L4 7zM15 20l5-5m-2 3 3 3M14 7l3-3 4-1-1 4-3 3M4 15l5 5m-3-2-3 3 5-5',
  filter:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  reset:'M3 5v6h6M3 11a9 9 0 1 1 2 7', focus:'M8 3H3v5M16 3h5v5M3 16v5h5m13-5v5h-5',
  info:'M12 11v5m0-9v.2M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0',
  cross:'M12 2v5m0 10v5M2 12h5m10 0h5M20 12a8 8 0 1 0-16 0 8 8 0 1 0 16 0M12 12v.1',
  trophy:'M6 3h12v5a6 6 0 0 1-12 0zM6 5H2c0 5 2 7 5 7m11-7h4c0 5-2 7-5 7m-5 2v6m-5 1h10',
  bolt:'M14 2 4 14h7l-1 8 10-13h-7z', gun:'M2 6h20v5h-8l-1 4H9l-2 4H2l4-9H2zM9 15l2-4M17 6v5',
  pulse:'M2 12h5l3-8 4 16 3-8h5',
  radar:'M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5M12 12l8-8M13 12a1 1 0 1 0-2 0 1 1 0 1 0 2 0',
  target:'M18 12a6 6 0 1 1-6-6M22 12A10 10 0 1 1 12 2M12 12l7-7m-2-2v4h4',
  time:'M12 6v6l4 2M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0',
  pin:'M19 10c0 4-7 11-7 11s-7-7-7-11a7 7 0 0 1 14 0M14 10a2 2 0 1 0-4 0 2 2 0 1 0 4 0',
  play:'M6 4l13 8-13 8z', pause:'M8 5v14M16 5v14', check:'M4 12l5 5L20 6',
  add:'M5 12h14M12 5v14', minus:'M5 12h14', link:'M10 14l4-4M8 9l-4 4a5 5 0 0 0 7 7l4-4m-6-8 4-4a5 5 0 0 1 7 7l-4 4',
  list:'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5', print:'M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h1',
  bookmark:'M6 3h12v18l-6-4-6 4z', copy:'M9 9h12v12H9zM15 6V3H3v12h3',
  heat:'M12 2C12 7 6 9 5 13c-2 11 16 12 14 0-.3-2-1-3-2-4l-2 2c1-4 0-6-3-9zM12 14l-2 3a2.2 2.2 0 1 0 4 0z',
  dot:'M8 6a2 2 0 1 0-4 0 2 2 0 1 0 4 0M20 8a2 2 0 1 0-4 0 2 2 0 1 0 4 0M14 17a2 2 0 1 0-4 0 2 2 0 1 0 4 0',
  bars:'M5 20V9m7 11V3m7 17v-8',
  back:'M20 12H4m6 6-6-6 6-6', diamond:'M12 2l10 10-10 10L2 12zM12 8l4 4-4 4-4-4z'
}
export const icon=(name,size=18)=>`<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${icons[name]||icons.diamond}"/></svg>`
export function avatar(agent,size=32){
  const key=String(agent).toLowerCase().replace(/[^a-z]/g,'')
  return `<span class="avatar" style="--size:${size}px" title="${safe(zh(agent))}"><img src="/art/agents/${key}.png" alt="${safe(zh(agent))}"></span>`
}
export function logo(t){
  return t.id==='79'||t.id==='3429'?'<img src="/art/c9.png" class="logo" alt="">':`<b class="logo textlogo">${safe(t.name.replace(/[^A-Z0-9]/g,'').slice(0,3)||t.name.slice(0,2))}</b>`
}
export const btn=(act,inner,cls='',value='',title='')=>`<button type="button" class="${cls}" data-act="${safe(act)}" data-v="${safe(value)}" ${title?`title="${safe(title)}" aria-label="${safe(title)}"`:''}>${inner}</button>`
export const choose=(act,selected,values,name,cls='')=>`<label class="select ${cls}"><select data-choice="${safe(act)}" aria-label="${safe(name)}">${values.map(([k,v])=>`<option value="${safe(k)}" ${selected==k?'selected':''}>${safe(v)}</option>`).join('')}</select>${icon('down',14)}</label>`
export const bar=(v,col='var(--mint)')=>`<span class="bar"><i style="width:${pct(v||0,3)};background:${col}"></i></span>`
export const empty=t=>`<div class="empty">${safe(t||'当前范围无可用样本')}</div>`
export const title=(name,ico,actions='',note='')=>`<div class="title"><h2>${icon(ico,19)}${safe(name)}${note?btn('hint',icon('info',15),'quiet',note,note):''}</h2>${actions}</div>`
export const heroes=str=>`<span class="lineup">${str.split('+').map(h=>avatar(h,27)).join('')}</span>`
export function storyText(s){
  return safe(s.replace(/([a-z/-]+)·([a-z/-]+)/g,(_,a,b)=>zh(a)+'·'+zh(b))
    .replace(/([a-z]+) \/ (defender|attacker) \/ ([\d.]+) \/ ([a-z]+)/g,(_,a,b,c,d)=>[zh(a),side(b),c,buyNames[d]].join(' / ')))
}
