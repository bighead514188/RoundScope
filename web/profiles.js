import {english,zh} from './lexicon.js'
import {avatar,btn,empty,fixed,icon,num,pct,safe,side} from './ui.js'
import {evidence} from './views.js'

export const t=(cn,en)=>english?en:cn
// The service owns the samples, ratings and composite scores.
export const axes={
  kpr:     [t('击杀','KIL'),t('击杀','Kills'),'cross'],
  adr:     [t('伤害','DMG'),t('伤害','Damage'),'bolt'],
  opening: [t('首杀','FK'),t('首杀','Opening kills'),'target'],
  apr:     [t('助攻','AST'),t('助攻','Assists'),'users'],
  survival:[t('生存','SUR'),t('生存','Survival'),'defender'],
  trade:   [t('补枪','TRD'),t('补枪','Trades'),'link']
}
export const profileAxis=key=>key==='none'||Object.hasOwn(axes,key)?key:'kpr'
export function detailLabels(team){
  const threshold=(n,cn,en)=>t(`${n}+ ${cn}回合率`,`${n}+ ${en} rounds`)
  return {
    kpr:t('回合均击杀','Kills per round'),
    kill_round:threshold(team?4:1,'击杀','kill'),
    multi_kill:threshold(team?5:2,'击杀','kill'),
    adr:t('回合均伤害','Damage per round'),
    damage_pressure:threshold(team?500:100,'伤害','damage'),
    damage_burst:threshold(team?750:150,'伤害','damage'),
    opening:t('首杀回合率','First kill rounds'),
    fast_opening:t('前 10 秒首杀率','First kill before 10s'),
    opening_win:t('首杀且获胜回合率','First kill and win'),
    apr:t('回合均助攻','Assists per round'),
    assist_round:threshold(team?2:1,'助攻','assist'),
    multi_assist:threshold(team?4:2,'助攻','assist'),
    survival:team?t('回合均零死亡人数','Deathless players per round'):t('零死亡回合率','Deathless rounds'),
    clean_kill:t('零死亡且有击杀回合率','Deathless with a kill'),
    clean_win:t('零死亡且获胜回合率','Deathless and win'),
    deathless_three:t('至少 3 人零死亡回合率','3+ deathless players'),
    deathless_five:t('全员零死亡回合率','All five deathless'),
    trade:t('5 秒内补枪回合率','Trade within 5s'),
    fast_trade:t('2 秒内补枪回合率','Trade within 2s'),
    trade_win:t('补枪且获胜回合率','Trade and win')
  }
}
export const rounds=n=>t(`${n} 回合`,`${n} round${n===1?'':'s'}`)
export const toggle=(act,v,on,body)=>`<button type="button" class="${on?'active':''}" data-act="${act}"
  data-v="${safe(v)}" aria-pressed="${on}">${body}</button>`

function lineup(players,selected){
  return `<section class="box squad">
    <div class="title"><h2>${icon('users')}${t('出场选手','Lineup')}</h2><small>${players.length}</small></div>
    <div class="profile-picks">${players.map(p=>toggle('pickPlayer',p.id,p===selected,
      `${avatar(p.agents[0][0],42)}<span><b>${safe(p.name)}</b><small>${safe(zh(p.agents[0][0]))} · ${p.agents[0][1]}/${rounds(p.n)}</small></span>${icon('next',15)}`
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

const agentImage=key=>'/art/agents/'+String(key).toLowerCase().replace(/[^a-z]/g,'')+'.png'

// Show the five agents from one actual composition, never five independent mode picks.
function teamPortrait(composition){
  const positions=[[154,106],[229,78],[304,106],[191,172],[267,172]]
  return composition.split('+').map((agent,i)=>{
    const [x,y]=positions[i]
    return `<g transform="translate(${x} ${y})"><circle r="37" fill="#0b202d" stroke="url(#foil)" stroke-width="2.5"/>
      <image href="${agentImage(agent)}" x="-36" y="-36" width="72" height="72" clip-path="url(#agent-circle)"/></g>`
  }).join('')
}

function profileCard(p,team,composition){
  const {overall,metrics}=p.profile
  const [main,count]=composition?[composition.key,composition.n]:p.agents[0]
  const label=composition?t('常用阵容','Top lineup'):t('常用角色','Most played')
  const caption=composition?t('战队画像','Team profile'):team
  const names=main.split('+').map(zh).join(' · ')
  const outline='M180 6 342 43 350 72 350 333 Q349 390 308 419 L180 477 52 419 Q11 390 10 333 L10 72 18 43Z'
  const scoreText=metrics.map(m=>axes[m.key][0]+' '+num(m.score)).join(' · ')
  return `<svg class="${composition?'team':'player'}-card" viewBox="0 0 360 486" role="img"
      aria-label="${safe(p.name)} · ${label} ${safe(names)} · ${count}/${p.n} · ${t('综合','Overall')} ${num(overall)} · ${scoreText}">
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
      <clipPath id="agent-circle"><circle r="36"/></clipPath>
    </defs>
    <g clip-path="url(#shield)">
      <rect width="360" height="486" fill="url(#deep)"/>
      <path fill="#315d5c" d="M10 100 180 5 65 47 18 287ZM44 255 236 6 392 156 288 330Z"/>
      <path fill="url(#foil)" opacity=".65" d="M50 287 281 0 195 202ZM361 48 238 262 388 173Z"/>
      <path fill="url(#etch)" d="M4 321V178L180 6 22 316ZM206 256 365 17V321Z"/>
      <path d="M18 226 223 -6M244 284 377 104M263 252 360 130" stroke="#ffe0a1" fill="none"/>
      ${composition?teamPortrait(main):`<image href="${agentImage(main)}" x="105" y="38" width="246" height="246"/>`}
      <rect x="0" y="185" width="360" height="146" fill="url(#shade)"/>
      <g fill="#ffe5a7" style="paint-order:stroke;stroke:#122331;stroke-width:2px">
        <g class="${composition?'main-lineup':'main-agent'}">
          <title>${safe(names)} · ${count} / ${rounds(p.n)}</title>
          <text x="72" y="71" font-size="14" font-weight="bold">${label}</text>
          ${composition?'':`<text x="72" y="96" font-size="19" font-weight="bold" fill="#fff7e3">${safe(names)}</text>`}
          <text x="72" y="${composition?96:116}" font-size="14">${count} / ${p.n}</text>
        </g>
        <path d="M43 130H101" stroke="#dfbe7b"/>
        <text x="72" y="191" class="overall">${num(overall)}</text>
        <text x="72" y="214" font-size="15" font-weight="bold" letter-spacing="2">${t('综合','OVR')}</text>
      </g>
      <text x="180" y="270" fill="#fff5d8" font-size="${Math.min(41,430/p.name.length)}" font-family="Bar, sans-serif" font-weight="bold">${safe(p.name)}</text>
      <text x="180" y="295" fill="#edcf92" font-size="${Math.min(15,420/caption.length)}" letter-spacing="1.5">${safe(caption)}</text>
      <path stroke="url(#foil)" opacity=".65" fill="none" d="M44 311H316M180 322V408"/>
      ${metrics.map((m,i)=>{
        const x=i%2===0?83:219, y=343+32*Math.floor(i/2)
        return `<text x="${x}" y="${y}" class="card-stat">${num(m.score)}</text>
          <text x="${x+47}" y="${y-3}" font-size="16" fill="#f4d79c" font-weight="600">${axes[m.key][0]}</text>`
      }).join('')}
      <path fill="url(#etch)" d="M2 331 117 437H0ZM358 331 243 437H360Z"/>
      <path fill="url(#foil)" d="m180 419 12 13-12 13-12-13zM162 431l-8-6h-18l15 6zM198 431l8-6h18l-15 6z"/>
      <path d="${outline}" transform="translate(9 12) scale(.95)" fill="none" stroke="url(#foil)" opacity=".7"/>
    </g>
    <path d="${outline}" stroke="url(#foil)" fill="none" stroke-width="5"/>
  </svg>`
}

// All profile views use exactly the same 0–99 scale and axis order.
export function radarGraph(entries){
  const at=(i,r)=>{
    const a=i*Math.PI/3
    return [200+r*Math.sin(a),183-r*Math.cos(a)]
  }
  const metrics=entries[0].person.profile.metrics
  const ring=r=>metrics.map((_,i)=>at(i,r)).join(' ')
  const describe=({person})=>person.name+' · '+person.profile.metrics.map(m=>axes[m.key][1]+' '+num(m.score)).join(' · ')
  const series=({person,slot})=>{
    const data=person.profile.metrics
    const points=data.map((m,i)=>m.score==null?null:at(i,134*m.score/99))
    const right=slot==='b'
    const offset=entries.length===1?0:right?17:-17
    // Missing values must not close a polygon, but the other series remains independent.
    return `<g class="radar-series series-${slot}">
      ${points.every(Boolean)?`<polygon points="${points.join(' ')}" fill="currentColor" fill-opacity=".16"
        stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" ${right&&entries.length>1?'stroke-dasharray="7 4"':''}/>`:''}
      ${data.map((m,i)=>{
        const [x,y]=at(i,i%3?177:162)
        const dot=points[i]
        const mark=!dot?'':right
          ?`<path d="M${dot}m0 -5 5 5-5 5-5-5Z" fill="currentColor" stroke="#102331"/>`
          :`<circle cx="${dot[0]}" cy="${dot[1]}" r="4" stroke="#102331" fill="currentColor"/>`
        return mark+`<text x="${x+offset}" y="${y+20}" class="axis-score">${num(m.score)}</text>`
      }).join('')}
    </g>`
  }
  return `<svg viewBox="0 -12 400 394" role="img" aria-label="${safe(entries.map(describe).join(' / '))}">
    <g stroke="#456171" fill="none">
      ${[1,.75,.5,.25].map(r=>`<polygon points="${ring(134*r)}"/>`).join('')}
      ${metrics.map((_,i)=>`<path d="M200 183L${at(i,134)}"/>`).join('')}
    </g>
    <polygon points="${ring(134*50/99)}" fill="none" stroke="#ffcf82" stroke-dasharray="5 4" stroke-width="2"/>
    ${metrics.map((m,i)=>{
      const [x,y]=at(i,i%3?177:162)
      return `<text class="axis-label" x="${x}" y="${y-6}" font-size="15" fill="#dde9f2">${axes[m.key][0]}</text>`
    }).join('')}
    ${entries.map(series).join('')}
  </svg>`
}

function profileRadar(p){
  return `<div class="profile-chart">
    <div><b>${safe(p.name)}</b> · ${t('综合','OVR')} ${num(p.profile.overall)}</div>
    ${radarGraph([{person:p,slot:'a'}])}
    <small>${t('虚线为 50 分，外圈为 99 分','Dashed line at 50 · Outer ring at 99')}</small>
  </div>`
}

function scoreBar(score){
  return `<span class="percentile ${score==null?'absent':''}">${score==null?'':`<i style="width:${pct(score/99,2)}"></i>`}</span>
    <strong>${num(score)}</strong>`
}

export function detailInfo(detail,axis,p,label,team){
  const {key,value,total,n,score,reference_n}=detail
  const raw=`${num(total)} / ${num(n)}`
  const tip=`${label} · ${raw} · ${t('参照组数','References')} ${num(reference_n)}`
  const average=key==='kpr'||key==='apr'||(team&&key==='survival')
  const result=average?fixed(value,2):key==='adr'?fixed(value):pct(value)
  // Only evidence lists identical to the parent are omitted from /api/report.
  const link=(html,cls)=>evidence(p.name+' · '+label,detail.hit_rids??axis.hit_rids,html,cls,
    [[t('有效回合','Eligible rounds'),detail.rids??axis.rids]],tip)
  return {raw,result,link}
}

function detailRow(detail,axis,p,label,team){
  const {raw,result,link}=detailInfo(detail,axis,p,label,team)
  const {score,n}=detail
  return link(
    `<span><b>${label}</b><small>${raw}</small></span>
     <span class="profile-value">${result}</span>
     ${scoreBar(score)}${n?icon('next',14):''}`,
    'profile-detail')
}

function breakdown(p,team,axis){
  const {metrics,small,min_rounds}=p.profile
  const labels=detailLabels(team)
  const group=team?t('每支战队','each team'):t('每位选手在每支战队','each player on each team')
  const info=t(
    `全库${group}各计一组，细项至少有 ${min_rounds} 个有效回合才进入该项参照。并列取中间百分位，四舍五入，最高 99 分。每维取三项细分评分的平均，综合分再取六维平均，缺一项就留空。筛选仅改变当前样本。各项均以有效出场回合为分母，“且获胜”要求同一回合满足两项条件。补枪指队友阵亡后 5 秒内击杀该敌人。分数未校正职责、版本或对手。`,
    `The snapshot counts ${group} once per measure with at least ${min_rounds} valid rounds. Filters only change the selected sample. Ties share the midpoint percentile, rounded and capped at 99. Each axis averages three ratings. Overall averages all six axes. Missing inputs leave the average blank. Rates use eligible rounds. “And win” requires both events in the same round. A trade requires killing a teammate’s killer within 5s. No role, patch or opponent adjustment.`)
  return `<section class="box profile-stats">
    <div class="title"><h2>${icon('pulse')}${t('六维能力明细','Attribute breakdown')}</h2>
      ${btn('hint',icon('info',15)+t('评分口径','Scoring'),'more',info)}</div>
    <div class="profile-scale">${metrics.map(m=>{
      const [,label,symbol]=axes[m.key]
      const expanded=m.key===axis
      return `<div class="profile-group">
        <button class="axis-toggle" type="button" data-act="profileAxis" data-v="${m.key}" aria-expanded="${expanded}">
          <span>${icon(symbol,17)}${label}</span>${scoreBar(m.score)}${icon('down',16)}
        </button>
        ${expanded?`<div class="profile-details">
          <div class="profile-columns"><span>${t('细项','Measure')}</span><span>${t('实测值','Value')}</span><span>${t('百分位','Percentile')}</span><span>${t('分数','Pts')}</span></div>
          ${m.details.map(d=>detailRow(d,m,p,labels[d.key],team)).join('')}
        </div>`:''}
      </div>`
    }).join('')}</div>
    <div class="profile-caption">
      ${metrics.some(m=>m.score==null)?`<strong>${t('样本或参照不足，缺项及综合分显示为 —。','Unavailable ratings and overall show as —.')}</strong>`:''}
      ${small?`<strong>${t('部分指标不足 30 回合，评分波动较大。','Fewer than 30 rounds on some measures. Ratings may vary widely.')}</strong>`:''}
      ${team?t('参照全库战队。','Compared with teams. '):t('参照全库选手。','Compared with players. ')}
      ${t('每维取三项均分，点击细项复查回合。','Each rating averages three measures. Select one to review rounds.')}
    </div></section>`
}

export function profileHeading(s,d){
  const team=s.subject==='team'
  return `<div class="heading profile-heading">
      <div class="seg subject-picker">
        ${toggle('profileSubject','player',!team,icon('profiles',17)+t('选手画像','Player'))}
        ${toggle('profileSubject','team',team,icon('users',17)+t('战队画像','Team'))}
      </div>
      <p>${s.compare?t('左右独立筛选，可选择同一'+(team?'战队':'选手'),team?'Filter each side separately, even for the same team':'Filter each side separately, even for the same player'):
        `${safe(d.rounds[0].team_name)} · ${safe(zh(s.map))} · ${side(s.side)} · ${d.rounds.at(-1).live_start.slice(0,10)} – ${d.rounds[0].live_start.slice(0,10)}`}</p>
      <button class="btn compare-mode" data-act="profileCompare" aria-pressed="${s.compare}">
        ${icon(s.compare?'close':'chart',16)}${s.compare?t('退出对比','Exit comparison'):t('对比','Compare')}
      </button>
      <div class="seg face-picker">
        ${toggle('profileView','card',s.face==='card',s.compare?icon('pulse',17)+t('数值','Stats'):icon('profiles',17)+t('卡面','Card'))}
        ${toggle('profileView','radar',s.face==='radar',icon('hexagon',17)+t('雷达图','Radar'))}
      </div>
    </div>`
}

export function profiles(s,d){
  const team=s.subject==='team'
  const name=d.rounds[0].team_name
  const p=team?{name,profile:d.team_profile,n:d.n,rids:d.rounds.map(r=>r.rid)}:d.players.find(p=>p.id===s.player)
  if(!p?.profile?.metrics[0]?.details)return empty(t('暂无画像，请确认本地服务已更新。','Profiles unavailable. Check the local server version.'))
  const composition=team?d.economy.comps[0]:null
  const more=team?evidence(t('常用阵容','Top lineup'),composition.rids,
    t('常用阵容','Top lineup')+icon('next',14),'more',composition.key.split('+').map(zh).join(' · '))
    :btn('player',t('英雄与武器','Agents & weapons')+icon('next',14),'more',p.id)
  return `${profileHeading(s,d)}
    <div class="profiles">
      ${lineup(d.players,p)}
      <section class="profile-stage" aria-live="polite">
        ${s.face==='card'?profileCard(p,name,composition):profileRadar(p)}
        <div class="profile-more">${evidence(p.name,p.rids,rounds(p.n)+icon('next',14),'more')}${more}</div>
      </section>
      ${breakdown(p,team,s.axis)}
    </div>`
}
