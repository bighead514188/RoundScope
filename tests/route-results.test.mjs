import test from 'node:test'
import assert from 'node:assert/strict'
import {routePlan} from '../web/route-results.js'
import {encodePlan} from '../web/board-store.js'

const result={n:9,hits:4,length_m:28.04,layers:{setup:{hits:3},utility:{hits:1},operator:{hits:1}},
  segments:[{n:9,hits:1},{n:9,hits:4}]}
const path=[[0,0],[0.25,0.5],[0.5,0.75]]
const scope={map:'lotus',side:'attacker'}

test('board uses the chosen polyline and draws a check point on the busiest segment',()=>{
  const plan=routePlan(scope,'B',path,result,6,'middle')
  const [arrow,pin]=plan.steps[0].items
  assert.deepEqual(arrow.points,[[250,500],[500,750]])
  assert.equal(arrow.x,0)
  assert.equal(arrow.kind,'arrow')
  assert.deepEqual([pin.x,pin.y],[375,625])
  assert.match(encodePlan(plan),/20–40s/)
})

test('no evidence does not create a point of interest',()=>{
  const empty={...result,n:0,hits:0,segments:[{n:0,hits:0}]}
  const plan=routePlan(scope,'A',path.slice(0,2),empty,8,'opening')
  assert.equal(plan.steps[0].items.length,1)
  assert.doesNotMatch(encodePlan(plan),/NaN|Infinity/)
})
