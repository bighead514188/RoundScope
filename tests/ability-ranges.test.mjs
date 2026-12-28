import test from 'node:test'
import assert from 'node:assert/strict'
import { abilities } from '../web/abilities.js'
import { abilityNames, agentNames } from '../web/lexicon.js'
import { abilityRange } from '../web/ability-ranges.js'

test('each board slot resolves in both languages and names agree with the supplied catalog', () => {
  const counts = {circle: 0, line: 0, cone: 0, none: 0}
  for (const [agent, entries] of Object.entries(abilities)) {
    for (const entry of entries) {
      const zh = abilityRange(agent, entry.key, 'zh')
      const en = abilityRange(agent, entry.key, 'en')
      assert.equal(zh.name, entry.zh)
      assert.equal(en.name, entry.en)
      assert.deepEqual(abilityRange(agentNames[agent], entry.zh, false, '13.05'), zh)
      assert.deepEqual(abilityRange(agent, entry.en, true, '13.05'), en)
      assert.ok(zh.label && zh.description && en.label && en.description)
      assert.notEqual(en.label, 'Unknown range')
      assert.notEqual(zh.description, en.description)
      assert.ok(['target', 'self', 'forward', 'center'].includes(zh.anchor))
      counts[zh.shape]++
      for (const key of ['radius', 'length', 'width', 'angle']) {
        assert.equal(zh[key], en[key])
        assert.ok(zh[key] === null || Number.isFinite(zh[key]) && zh[key] > 0)
      }
      assert.equal(zh.radius !== null, ['circle', 'cone'].includes(zh.shape))
      assert.equal(zh.angle !== null, zh.shape === 'cone')
      assert.equal(zh.length !== null, zh.shape === 'line')
      if (zh.shape !== 'line') assert.equal(zh.width, null)
    }
  }
  assert.deepEqual(counts, {circle: 54, line: 19, cone: 1, none: 46})
})

test('all GRID labels resolve by agent and event id, including extra event types', () => {
  const byName = new Map(Object.entries(abilities).flatMap(([id, items]) => items.map(item => [item.zh, id])))
  const extra = {cascade: 'harbor', stars: 'astra', 'astral-form': 'astra', globule: 'gekko'}
  for (const [event, name] of Object.entries(abilityNames)) {
    const id = extra[event] ?? byName.get(name)
    const range = abilityRange(id === 'kayo' ? 'kay/o' : id, event, 'zh', '13.05')
    assert.equal(range.name, name, event)
    assert.notEqual(range.label, '范围未知', event)
  }
  assert.equal(abilityRange('astra', 'stars').shape, 'none')
  assert.equal(abilityRange('astra', 'nebula-dissipate').radius, 4.75)
  assert.equal(abilityRange('kay/o', 'zero-point').anchor, 'target')
  assert.equal(abilityRange('KAY/O', 'null-cmd').anchor, 'self')
  assert.equal(abilityRange('omen', 'dark-cover').radius, 4.1)
  assert.equal(abilityRange('miks', 'bassquake').angle, 60)
})

test('Harbor rework respects patch components and never treats legacy Cascade as Storm Surge', () => {
  const old = abilityRange('harbor', 'reckoning', true, '11.09')
  assert.equal(old.radius, 21.25)
  assert.equal(abilityRange('harbor', 'reckoning', true, '11.9').radius, old.radius)
  assert.equal(abilityRange('harbor', 'reckoning', true, '11.10').shape, 'line')
  assert.equal(abilityRange('harbor', 'reckoning').shape, 'none')
  assert.equal(abilityRange('harbor', 'X').shape, 'line')
  assert.equal(abilityRange('harbor', 'cascade').length, 35)
  assert.equal(abilityRange('harbor', 'storm-surge').radius, 6)
})

test('unknown input, mismatched agents and non-area effects have no dimensions', () => {
  for (const [id, event] of [[null, null], ['unknown', 'Q'], ['omen', 'sky-smoke'],
    ['constructor', '__proto__'], ['astra', 'stars'], ['skye', 'guiding-light']]) {
    const r = abilityRange(id, event)
    assert.ok(r.label && r.description)
    assert.equal(r.shape, 'none')
    assert.deepEqual([r.radius, r.width, r.length, r.angle], [null, null, null, null])
  }
})
