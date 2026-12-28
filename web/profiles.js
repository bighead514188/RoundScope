import {english,zh} from './lexicon.js'
import {avatar,btn,empty,fixed,icon,num,pct,safe,side} from './ui.js'
import {evidence} from './views.js'

const t=(cn,en)=>english?en:cn
// Names, display precision and units only. The service owns every statistic and score.
const labels={
  kpr:     [t('击杀','KPR'),t('回合均击杀','Kills per round'),v=>fixed(v,2)],
  adr:     [t('伤害','ADR'),t('回合均伤害','Damage per round'),v=>fixed(v)],
  opening: [t('首杀','FK'),t('首杀回合率','First kill rounds'),v=>pct(v)],
  apr:     [t('助攻','APR'),t('回合均助攻','Assists per round'),v=>fixed(v,2)],
  survival:[t('生存','SUR'),t('零死亡回合率','Deathless rounds'),v=>pct(v)],
  trade:   [t('补枪','TRD'),t('5 秒补枪回合率','5s trade rounds'),v=>pct(v)]
}
const rounds=n=>t(`${n} 回合`,`${n} rounds`)
const toggle=(act,v,on,body)=>`<button type="button" class="${on?'active':''}" data-act="${act}"
  data-v="${safe(v)}" aria-pressed="${on}">${body}</button>`

function lineup(players,selected){
  return `<section class="box squad">
    <div class="title"><h2>${icon('users')}${t('出场选手','Lineup')}</h2><small>${players.length}</small></div>
    <div class="profile-picks">${players.map(p=>toggle('pickPlayer',p.id,p===selected,
      `${avatar(p.agents[0][0],42)}<span><b>${safe(p.name)}</b><small>${safe(zh(p.agents[0][0]))} · ${rounds(p.n)}</small></span>${icon('next',15)}`
    )).join('')}</div></section>`
}

// Scope scrolling to the roster. Switching view must not move the whole document.
export function revealPlayer(){
  const item=document.querySelector('.profile-picks .active')
  if(!item)return
  const list=item.parentElement
  const inner=item.getBoundingClientRect(),outer=list.getBoundingClientRect()
  const distance=(start,end)=>Math.min(0,inner[start]-outer[start]-5)+Math.max(0,inner[end]-outer[end]+5)
  list.scrollBy(distance('left','right'),distance('top','bottom'))
}

// A foil-edged shield with a portrait of the most-played agent in the current sample.
function playerCard(p,team){
  const {overall,metrics}=p.profile
  const main=p.agents[0][0]
  const agent=String(main).toLowerCase().replace(/[^a-z]/g,'')
  const outline='M180 6 342 43 350 72 350 333 Q349 390 308 419 L180 477 52 419 Q11 390 10 333 L10 72 18 43Z'
  const scoreText=metrics.map(m=>labels[m.key][0]+' '+num(m.score)).join(' · ')
  return `<svg class="player-card" viewBox="0 0 360 486" role="img"
      aria-label="${safe(p.name)} · ${t('综合','Overall')} ${num(overall)} · ${scoreText}">
    <defs>
      <linearGradient id="foil" x1="0" y1="0" x2=".8" y2="1">
        <stop stop-color="#ac7738"/><stop offset=".16" stop-color="#fff3bd"/><stop offset=".34" stop-color="#b88848"/>
        <stop offset=".46" stop-color="#fff5cd"/><stop offset=".63" stop-color="#dea350"/>
        <stop offset=".84" stop-color="#fff0b4"/><stop offset="1" stop-color="#8c5526"/>
      </linearGradient>
      <linearGradient id="deep" x2="0" y2="1">
        <stop stop-color="#204249"/><stop offset=".54" stop-color="#0c252f"/><stop offset=".99" stop-color="#08151f"/>
      </linearGradient>
      <linearGradient id="shade" x2="0" y2="1">
        <stop stop-color="#0b1e28" stop-opacity="0"/><stop offset=".75" stop-color="#0b1e28"/>
      </linearGradient>
      <pattern id="etch" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(33)">
        <path d="M1 0V5" stroke="#fde49f" opacity=".32"/>
      </pattern>
      <clipPath id="shield"><path d="${outline}"/></clipPath>
    </defs>
    <g clip-path="url(#shield)">
      <rect width="360" height="486" fill="url(#deep)"/>
      <path fill="#315d5c" d="M10 100 180 5 65 47 18 287ZM44 255 236 6 392 156 288 330Z"/>
      <path fill="url(#foil)" opacity=".65" d="M50 287 281 0 195 202ZM361 48 238 262 388 173Z"/>
      <path fill="url(#etch)" d="M4 321V178L180 6 22 316ZM206 256 365 17V321Z"/>
      <path d="M18 226 223 -6M244 284 377 104M263 252 360 130" stroke="#ffe0a1" fill="none"/>
      <image href="/art/agents/${agent}.png" x="105" y="38" width="246" height="246"/>
      <rect x="0" y="185" width="360" height="146" fill="url(#shade)"/>
      <g fill="#ffe5a7" style="paint-order:stroke;stroke:#122331;stroke-width:2px">
        <text x="70" y="124" class="overall">${num(overall)}</text>
        <text x="70" y="147" font-size="15" font-weight="bold" letter-spacing="2">${t('综合','OVR')}</text>
        <path d="M43 159H97" stroke="#dfbe7b"/>
        <text x="70" y="185" font-size="16" font-weight="bold">${safe(zh(main))}</text>
      </g>
      <text x="180" y="270" fill="#fff5d8" font-size="${Math.min(41,430/p.name.length)}" font-family="Bar, sans-serif" font-weight="bold">${safe(p.name)}</text>
      <text x="180" y="295" fill="#edcf92" font-size="${Math.min(15,420/team.length)}" letter-spacing="1.5">${safe(team)}</text>
      <path stroke="url(#foil)" opacity=".65" fill="none" d="M44 311H316M180 322V408"/>
      ${metrics.map((m,i)=>{
        const x=i%2===0?83:219, y=343+32*Math.floor(i/2)
        return `<text x="${x}" y="${y}" class="card-stat">${num(m.score)}</text>
          <text x="${x+47}" y="${y-3}" font-size="16" fill="#f4d79c" font-weight="600">${labels[m.key][0]}</text>`
      }).join('')}
      <path fill="url(#etch)" d="M2 331 117 437H0ZM358 331 243 437H360Z"/>
      <path fill="url(#foil)" d="m180 419 12 13-12 13-12-13zM162 431l-8-6h-18l15 6zM198 431l8-6h18l-15 6z"/>
      <path d="${outline}" transform="translate(9 12) scale(.95)" fill="none" stroke="url(#foil)" opacity=".7"/>
    </g>
    <path d="${outline}" stroke="url(#foil)" fill="none" stroke-width="5"/>
  </svg>`
}

function playerRadar(p){
  const {metrics,overall}=p.profile
  const at=(i,r)=>{
    const a=i*Math.PI/3
    return [200+r*Math.sin(a),183-r*Math.cos(a)]
  }
  const ring=r=>metrics.map((_,i)=>at(i,r)).join(' ')
  const points=metrics.map((m,i)=>m.score==null?null:at(i,134*m.score/99))
  // Never close a polygon through a missing value, which would imply a zero.
  return `<div class="profile-chart">
    <div><b>${safe(p.name)}</b> · ${t('综合','OVR')} ${num(overall)}</div>
    <svg viewBox="0 0 400 370" role="img" aria-label="${t('六项评分雷达图','Six rating axes')}">
      <g stroke="#456171" fill="none">
        ${[1,.75,.5,.25].map(r=>`<polygon points="${ring(134*r)}"/>`).join('')}
        ${metrics.map((_,i)=>`<path d="M200 183L${at(i,134)}"/>`).join('')}
      </g>
      <polygon points="${ring(134*50/99)}" fill="none" stroke="#ffcf82" stroke-dasharray="5 4" stroke-width="2"/>
      ${points.every(Boolean)?`<polygon points="${points.join(' ')}" fill="#55efc4" fill-opacity=".21" stroke="#55efc4" stroke-width="2.5" stroke-linejoin="round"/>`:''}
      ${metrics.map((m,i)=>{
        const [x,y]=at(i,i%3?177:157)
        const dot=points[i]
        return `${dot?`<circle cx="${dot[0]}" cy="${dot[1]}" r="4" stroke="#17242c" fill="#72ffdb"/>`:''}
          <text x="${x}" y="${y-6}" font-size="15" fill="#dde9f2">${labels[m.key][0]}</text>
          <text x="${x}" y="${y+16}" class="axis-score">${num(m.score)}</text>`
      }).join('')}
    </svg>
    <small>${t('虚线为 50 分，外圈为 99 分','Dashed line at 50 · Outer ring at 99')}</small>
  </div>`
}

function metricRow(m,p){
  const [,label,format]=labels[m.key]
  const raw=`${num(m.total)} / ${m.n}`
  const tip=`${label} · ${raw} · ${t('参照组数','Reference entries')} ${m.reference_n}`
  const missing=m.score==null
  return evidence(p.name+' · '+label,m.hit_rids,
    `<span><b>${label}</b><small>${raw}</small></span>
     <span class="profile-value">${format(m.value)}</span>
     <span class="percentile ${missing?'absent':''}">${missing?'':`<i style="width:${pct(m.score/99,2)}"></i>`}</span>
     <strong>${num(m.score)}</strong>${icon('next',15)}`,
    'profile-metric',[[t('有效回合','Eligible rounds'),m.rids]],tip)
}

function breakdown(p){
  const {metrics,small,min_rounds}=p.profile
  const info=t(
    `各项参照全库选手，每位选手在每支战队各计一份，每项至少 ${min_rounds} 个有效回合。并列取中位，百分位四舍五入，最高 99 分。综合分取六项平均，缺项时留空。补枪指队友阵亡后 5 秒内击杀该敌人。首杀、零死亡和补枪均按出场回合计。点击指标可对照有贡献的回合和全部有效回合。各项未校正职责、版本或对手。`,
    `Filters affect the selected player only. Each reference entry groups one player on one team across the snapshot with at least ${min_rounds} valid rounds for that metric. Ties share the midpoint. Percentiles scale to 0–99. Overall is the mean of all six ratings and requires all six. First kills, no deaths and trades count rounds. A trade requires killing a teammate’s killer within 5s. Select a row to check contributing and eligible rounds. No role, patch or opponent adjustment.`)
  return `<section class="box profile-stats">
    <div class="title"><h2>${icon('pulse')}${t('六维表现','Performance')}</h2>
      ${btn('hint',icon('info',15)+t('评分口径','Scoring'),'more',info)}</div>
    <div class="profile-scale">
      <div class="profile-columns"><span>${t('指标','Metric')}</span><span>${t('实测值','Value')}</span><span>${t('百分位','Percentile')}</span><span>${t('分数','Pts')}</span></div>
      ${metrics.map(m=>metricRow(m,p)).join('')}
    </div>
    <div class="profile-caption">
      ${metrics.some(m=>m.score==null)?`<strong>${t('样本或参照不足，缺项及综合分显示为 —。','Insufficient data or references. Unavailable ratings and overall show as —.')}</strong>`:''}
      ${small?`<strong>${t('部分指标不足 30 回合，评分波动较大。','Fewer than 30 rounds on some metrics. Ratings may vary widely.')}</strong>`:''}
      ${t('综合分取六项百分位评分的平均值。点击指标查看回合。','Overall averages six percentile ratings. Select a metric to review rounds.')}
    </div></section>`
}

export function profiles(s,d){
  const p=d.players.find(p=>p.id===s.player)
  if(!p?.profile)return empty(t('暂无选手评分，请确认本地服务已更新。','Profiles unavailable. Check the local server version.'))
  const team=d.rounds[0].team_name
  const picks=`<div class="seg face-picker">${toggle('profileView','card',s.face==='card',icon('profiles',17)+t('卡面','Card'))}
    ${toggle('profileView','radar',s.face==='radar',icon('hexagon',17)+t('雷达图','Radar'))}</div>`
  return `<div class="heading profile-heading"><div><h1>${t('选手画像','Player profiles')}</h1>
    <p>${safe(team)} · ${safe(zh(s.map))} · ${side(s.side)} · ${d.rounds.at(-1).live_start.slice(0,10)} – ${d.rounds[0].live_start.slice(0,10)}</p></div>
    ${picks}</div>
    <div class="profiles">
      ${lineup(d.players,p)}
      <section class="profile-stage" aria-live="polite">
        ${s.face==='card'?playerCard(p,team):playerRadar(p)}
        <div class="profile-more">${evidence(p.name,p.rids,rounds(p.n)+icon('next',14),'more')}
          ${btn('player',t('英雄与武器','Agents & weapons')+icon('next',14),'more',p.id)}</div>
      </section>
      ${breakdown(p)}
    </div>`
}
