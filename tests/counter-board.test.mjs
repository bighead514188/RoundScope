import test from 'node:test'
import assert from 'node:assert/strict'
import {strategy} from '../web/counter-board.js'
import {encodePlan} from '../web/board-store.js'

const title={zh:'演练',en:'Practice'}
const steps=[0,1,2].map(i=>({title,note:{zh:'规则 '+i,en:'Step '+i},utility:'target'}))
const plans=[{title,steps},{title,steps}]
const data={plans,composition:'jett+sage',rounds:[{rid:'x',series_id:'42',game_id:'game',round_no:4}],
  card:{title,hits:3,n:5,rids:['x']}}
const scope={map:'lotus'}
const ai={plan:1,calls:['第一条','第二条','第三条'],brief:'模型建议'}

test('each counterplan is a new validated three-step board, keeping AI and rule-only calls separate',()=>{
  const input={...data,focus:{xy:[0.52345,0.789],rid:'x'}}
  const plan=strategy(scope,input,1,ai)
  assert.equal(plan.steps.length,3)
  for(const [i,step] of plan.steps.entries()){
    assert.ok(step.note.includes(ai.calls[i]))
    assert.ok(step.note.includes('3/5')&&step.note.includes('R4'))
    assert.equal(step.items[0].x,523)
    assert.equal(step.items[0].y,789)
  }
  assert.match(encodePlan(plan),/模型建议/)
  const other=strategy(scope,input,0,ai)
  assert.notEqual(other.id,plan.id)
  assert.doesNotMatch(encodePlan(other),/模型建议|第一条/)
})

test('no location creates notes only',()=>{
  const plan=strategy(scope,data,0,null)
  assert.ok(plan.steps.every(step=>step.note.length&&step.items.length===0))
  encodePlan(plan)
})
