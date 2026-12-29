// These fields select the rounds in /api/report. Map layers and player IDs are local views.
export const advanced={patch:'',against:'',buy:'',series:'',composition:'',weapon:''}
const fields=['team','map','side',...Object.keys(advanced)]
const rightKey=k=>'compare'+k[0].toUpperCase()+k.slice(1)

export function reportParams(scope){
  return Object.fromEntries(fields.filter(k=>scope[k]).map(k=>[k,scope[k]]))
}

export function sameScope(a,b){
  return !!a&&fields.every(k=>(a[k]||'')===(b[k]||''))
}

export function comparisonScope(s,query=new URLSearchParams()){
  // Links predating compareMap had one set of filters. Copy them once on entry.
  const teams=s.cat.teams
  const requested=teams.find(t=>t.id===query.get('compareTeam'))
  const peer=s.subject==='team'&&teams.find(t=>t.id!==s.team&&t.maps.some(m=>m.id===s.map))
  const team=requested||peer||teams.find(t=>t.id===s.team)
  const right={team:team.id,player:query.get('comparePlayer')||''}
  for(const k of fields.slice(1)){
    right[k]=query.get(rightKey(k))??(query.has('compareMap')?'':s[k])
  }
  if(!team.maps.some(m=>m.id===right.map))right.map=team.maps[0].id
  if(!['attacker','defender'].includes(right.side))right.side=''
  return right
}

export function writeComparison(query,right,subject){
  query.set('compare','1')
  for(const [k,v] of Object.entries(reportParams(right)))query.set(rightKey(k),v)
  if(subject==='player'&&right.player)query.set('comparePlayer',right.player)
}
