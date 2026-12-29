import {avatar,btn,choose,icon,logo,num,pct,safe} from './ui.js'
import {evidence} from './views.js'
import {axes,detailInfo,detailLabels,profileHeading,radarGraph,rounds,t,toggle} from './profiles.js'

// Both entries use the map and filters shown in the main toolbar.
export function comparisonTeams(s,right=true){
  return s.cat.teams.filter(team=>team.maps.some(m=>m.id===s.map)&&
    (!right||s.subject==='player'||team.id!==s.team))
}

export function comparisonPlayers(s){
  return (s.other?.players||[]).filter(p=>p.id!==s.player)
}

function entry(s,slot,report){
  const right=slot==='b'
  const teams=comparisonTeams(s,right)
  const team=teams.find(m=>m.id===(right?s.compareTeam:s.team))
  const players=right?comparisonPlayers(s):report.players
  const person=s.subject==='team'
    ?report?.n&&{name:team.name,n:report.n,profile:report.team_profile,rids:report.rounds.map(r=>r.rid)}
    :players.find(p=>p.id===(right?s.comparePlayer:s.player))
  const label=right?t('右侧','Right '):t('左侧','Left ')
  const teamSelect=team?choose(right?'compareTeam':'leftTeam',team.id,teams.map(m=>[m.id,m.name]),
    label+t('战队','team'),'compare-team'):''
  const options=players.map(p=>[p.id,p.name])
  if(!person)options.unshift(['',t('选手无样本','No rounds')])
  const playerSelect=s.subject==='player'&&report
    ?choose(right?'comparePlayer':'leftPlayer',person?.id||'',options,label+t('选手','player'),'compare-player'):''
  const identity=person?.agents?avatar(person.agents[0][0],62):team?logo(team):''
  const summary=person?evidence(person.name,person.rids,rounds(person.n)+icon('next',13),'more',person.name+' · '+rounds(person.n)):''
  const header=`<div class="compare-side series-${slot}">
    <div class="compare-identity">${identity}<div>${teamSelect}${playerSelect}${summary}</div></div>
    <div class="compare-overall"><small>${t('综合','OVR')}</small><b>${num(person?.profile?.overall)}</b></div>
  </div>`
  return {slot,person,header}
}

function rating(score,slot){
  return `<span class="compare-rating series-${slot}">
    <strong>${num(score)}</strong>
    <span class="percentile ${score==null?'absent':''}">${score==null?'':`<i style="width:${pct(score/99,2)}"></i>`}</span>
  </span>`
}

function value(person,metric,detail,label,team,slot){
  const {raw,result,link}=detailInfo(detail,metric,person,label,team)
  return link(`<strong>${num(detail.score)}</strong><span>${result}<small>${raw}</small></span>`,
    'compare-value series-'+slot)
}

function numbers(s,left,right){
  const team=s.subject==='team'
  const labels=detailLabels(team)
  return `<div class="compare-numbers">${left.profile.metrics.map((a,i)=>{
    const b=right.profile.metrics[i]
    const expanded=s.axis===a.key
    const label=axes[a.key][1]
    return `<div class="profile-group">
      <button type="button" class="compare-axis" data-act="profileAxis" data-v="${a.key}" aria-expanded="${expanded}">
        ${rating(a.score,'a')}<span>${label}${icon('down',15)}</span>${rating(b.score,'b')}
      </button>
      ${expanded?`<div class="profile-details">
        <div class="compare-guide">
          <span>${t('实测值','Value')}<span>${t('分数','Pts')}</span></span>
          ${t('细项','Measure')}
          <span><span>${t('分数','Pts')}</span>${t('实测值','Value')}</span>
        </div>
        ${a.details.map((item,j)=>{
          const name=labels[item.key]
          return `<div class="compare-detail">
            ${value(left,a,item,name,team,'a')}<span>${name}</span>${value(right,b,b.details[j],name,team,'b')}
          </div>`
        }).join('')}
      </div>`:''}
    </div>`
  }).join('')}</div>`
}

function radars(s,entries){
  return `<div class="radar-controls"><div class="seg">
      ${toggle('radarLayout','split',!s.overlay,t('分开对比','Side by side'))}
      ${toggle('radarLayout','overlay',s.overlay,t('重叠对比','Overlay'))}
    </div></div>
    <div class="compare-radars ${s.overlay?'overlay':'split'}">
      ${s.overlay?radarGraph(entries):entries.map(e=>radarGraph([e])).join('')}
    </div>
    <div class="compare-legend">${entries.map(({person,slot})=>
      `<b class="series-${slot}">${slot==='a'?'●':'◆'} ${safe(person.name)}</b>`).join('')}
    </div>`
}

export function comparison(s,d){
  const left=entry(s,'a',d),right=entry(s,'b',s.other)
  const pair=[left,right]
  let body
  if(!left.person||!right.person){
    const failed=s.compareTeam&&!s.other
    const reason=failed?t('未能载入右侧画像。','Could not load the right profile.'):
      !s.compareTeam?t('当前地图没有其他战队。','No other teams on this map.'):
      t('当前筛选下没有两份可对比的画像。请更换战队或调整筛选。','No matching pair. Change teams or adjust the filters.')
    body=`<div class="empty">${reason}${failed?btn('retry',t('重试','Retry'),'btn'):btn('reset',t('清除筛选','Reset filters'),'btn')}</div>`
  }else{
    const radar=s.face==='radar'
    const note=radar?t('金色虚线为 50 分，外圈为 99 分。','Gold dashes mark 50. The outer ring is 99.'):
      t('展开维度查看实测值和分数，点击任一侧细项复查回合。','Expand a rating for values and scores. Select a measure on either side to review rounds.')
    body=(radar?radars(s,pair):numbers(s,left.person,right.person))+
      `<div class="profile-caption">${note}
        ${pair.some(e=>e.person.profile.small)?`<strong>${t('部分指标不足 30 回合，评分波动较大。','Some measures have fewer than 30 rounds. Ratings may vary widely.')}</strong>`:''}
        ${pair.some(e=>e.person.profile.overall==null)?`<strong>${t('缺分显示为 —，雷达图仅显示已有评分。','Missing ratings show as —. Only available ratings are plotted.')}</strong>`:''}
      </div>`
  }
  return `${profileHeading(s,d)}<section class="box comparison">
    <div class="compare-head">${left.header}<span class="versus">VS</span>${right.header}</div>
    ${body}
  </section>`
}
