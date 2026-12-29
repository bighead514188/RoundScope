import test from 'node:test'
import assert from 'node:assert/strict'
import {advanced, comparisonScope, reportParams, sameScope, writeComparison} from '../web/report-scope.js'

const teams = [
  {id:'a', maps:[{id:'lotus'}, {id:'haven'}]},
  {id:'b', maps:[{id:'lotus'}]},
  {id:'c', maps:[{id:'haven'}]},
]
const left = {cat:{teams}, subject:'player', player:'p1', team:'a', map:'lotus',
  side:'attacker', ...advanced, patch:'10.06', against:'b'}

test('old shared links copy filters once and keep explicit team and player choices', () => {
  const right = comparisonScope(left, new URLSearchParams('compare=1&compareTeam=a&comparePlayer=p1'))
  assert.equal(right.player, left.player)
  assert.ok(sameScope(left, right))
  right.side = 'defender'
  right.against = ''
  assert.equal(left.side, 'attacker')
  assert.equal(left.against, 'b')
})

test('cleared filters on the right stay empty on reload even with filters on the left', () => {
  const right = {team:'a', player:'p1', map:'lotus', side:'', ...advanced}
  const url = new URLSearchParams()
  writeComparison(url, right, 'player')
  assert.equal(url.get('compareMap'), 'lotus')
  assert.deepEqual(comparisonScope(left, url), right)
  assert.deepEqual(reportParams(right), {team:'a', map:'lotus'})
})

test('each round filter is part of the report identity, local choices are excluded', () => {
  const scope = {team:'a', map:'haven', side:'defender', against:'c', patch:'10.05',
    buy:'full', weapon:'ghost', series:'3', composition:'a+b+c+d+e'}
  const url = new URLSearchParams()
  writeComparison(url, {...scope, player:'p2'}, 'team')
  const restored = comparisonScope({...left, subject:'team'}, new URLSearchParams(url.toString()))
  assert.equal(restored.player, '')
  assert.deepEqual(reportParams(restored), scope)
  assert.ok(sameScope(scope, {...restored, player:'p1', layer:'op'}))
  for (const key of Object.keys(scope)) assert.ok(!sameScope(scope, {...restored, [key]:''}), key)
})

test('a team can be compared with itself or a team that played a different map', () => {
  const team = {...left, subject:'team'}
  assert.equal(comparisonScope(team).team, 'b')
  assert.equal(comparisonScope(team, new URLSearchParams('compareTeam=a')).team, 'a')
  const other = comparisonScope(team, new URLSearchParams('compareTeam=c&compareMap=haven'))
  assert.deepEqual(reportParams(other), {team:'c', map:'haven'})
  const only = {...team, cat:{teams:teams.slice(0, 1)}}
  assert.equal(comparisonScope(only).team, 'a')
})
