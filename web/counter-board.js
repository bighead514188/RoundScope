import {newPlan, savePlan} from './board-store.js'
import {english, zh} from './lexicon.js'

const t=(cn,en)=>english?en:cn
const text=v=>english?v.en:v.zh
const limit=(s,n)=>Array.from(s).slice(0,n).join('')

export function strategy(scope,data,index,ai){
  const choice=data.plans[index]
  const model=ai?.plan===index?ai:null
  const source=model?'AI':t('规则','Rules')
  const plan=newPlan(scope.map,limit(`${source} · ${text(choice.title)} · ${zh(scope.map)}`,64))
  const {card,focus}=data
  const ids=new Set(card.rids)
  const example=data.rounds.find(r=>r.rid===focus?.rid)||data.rounds.find(r=>ids.has(r.rid))
  const reference=example?`#${example.series_id} · ${example.game_id} / R${example.round_no}`:''
  const evidence=`${text(card.title)} · ${card.hits}/${card.n} · ${reference}`
  const agents=(data.composition||'').split('+').filter(Boolean).map(zh).join(' · ')
  plan.steps=choice.steps.map((step,i)=>{
    const items=[]
    const point=step.xy||focus?.xy
    if(point){
      const [x,y]=point.map(v=>Math.round(v*1000))
      // Draw only at an observed coordinate, never at a model-invented landing point.
      items.push({kind:'utility',utility:step.utility||'target',x,y,color:'#ff7884',width:3})
      items.push({kind:'text',text:limit(`${i+1} · ${text(step.title)}`,80),
        x:Math.max(185,Math.min(815,x)),y:y>875?y-62:y+62,color:'#55efc4',width:3})
    }
    const note=[model&&'AI · '+model.calls[i],text(step.note),!i&&model?.brief,
      evidence,agents,point&&t('图标为演练参考，需现场确认。','Practice cue only. Confirm before acting.')]
    return {title:limit(text(step.title),64),note:limit(note.filter(Boolean).join('\n'),800),items}
  })
  return plan
}

export function openStrategy(scope,data,index,ai){
  const plan=strategy(scope,data,index,ai)
  savePlan(plan)
  const q=new URLSearchParams({id:plan.id,map:scope.map,back:location.pathname+location.search})
  if(english)q.set('lang','en')
  location.href='/board.html?'+q
}
