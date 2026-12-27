import {abilities} from './abilities.js'
import {callouts} from './callouts.js'

export const prefix = 'roundscope:board:1:'
const maxBytes = 4 * 1024 * 1024
const encoder = new TextEncoder()
const revisions = new WeakMap()
const paths = new Set(['pen','line','arrow','dash','circle','rect'])
const kinds = new Set([...paths,'agent','ability','utility','pin','number','text'])
const utilities = new Set(['spike','smoke','flash','fire','recon','wall','trap','target'])
const fields = new Set(['kind','x','y','color','width','agent','slot','utility','angle','size','text','points','estimated'])
const planFields = new Set(['version','id','map','title','steps'])
const stepFields = new Set(['title','note','items'])

function check(ok, field){
  if(!ok) throw new TypeError('Invalid RoundScope plan: ' + field)
}

function key(id){
  check(typeof id === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(id)
    && !Object.hasOwn(Object.prototype,id) && id !== 'prototype', 'id')
  return prefix + id
}

function uuid(){
  if(crypto.randomUUID) return crypto.randomUUID()
  // randomUUID requires HTTPS on remote hosts. getRandomValues is also available on LAN HTTP.
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 15) | 64
  b[8] = (b[8] & 63) | 128
  return Array.from(b,(v,i)=>([4,6,8,10].includes(i)?'-':'')+v.toString(16).padStart(2,'0')).join('')
}

function record(obj, allowed){
  check(obj && Object.getPrototypeOf(obj) === Object.prototype
    && Object.keys(obj).every(k=>allowed.has(k)), 'fields')
}

function text(value, limit, field){
  check(typeof value === 'string' && value.length <= 2 * limit && [...value].length <= limit, field)
}

const bounded = (n,min,max)=>Number.isFinite(n) && n >= min && n <= max
const coords = (x,y)=>bounded(x,0,1000) && bounded(y,0,1000)

function validateItem(item){
  record(item,fields)
  const {kind,x,y,color,width,agent,slot,utility,angle,size,points} = item
  check(kinds.has(kind), 'kind')
  check(coords(x,y), 'coordinates')
  check(typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color), 'color')
  check(bounded(width,1,20), 'width')
  if(kind === 'agent' || kind === 'ability' || 'agent' in item)
    check(typeof agent === 'string' && Object.hasOwn(abilities,agent), 'agent')
  if('estimated' in item) check(kind === 'agent' && typeof item.estimated === 'boolean', 'estimated')
  if(kind === 'ability' || 'slot' in item) check(['C','Q','E','X'].includes(slot), 'slot')
  if(kind === 'utility' || 'utility' in item) check(utilities.has(utility), 'utility')
  if('angle' in item) check(bounded(angle,-360,360), 'angle')
  if('size' in item) check(bounded(size,0.4,3), 'size')
  if('text' in item) text(item.text,120,'text')
  if(paths.has(kind) || 'points' in item){
    check(Array.isArray(points) && points.length <= 8192 && (!paths.has(kind) || points.length), 'points')
    for(const p of points) check(Array.isArray(p) && p.length === 2 && coords(...p), 'point')
    return points.length
  }
  return 0
}

function validate(plan){
  record(plan,planFields)
  key(plan.id)
  check(plan.version === 1, 'version')
  check(typeof plan.map === 'string' && Object.hasOwn(callouts,plan.map.toLowerCase()), 'map')
  text(plan.title,64,'title')
  check(Array.isArray(plan.steps) && plan.steps.length >= 1 && plan.steps.length <= 30, 'steps')
  let count = 0
  for(const step of plan.steps){
    record(step,stepFields)
    text(step.title,64,'step title')
    text(step.note,800,'note')
    check(Array.isArray(step.items) && step.items.length <= 300, 'items')
    for(const item of step.items){
      count += validateItem(item)
      check(count <= 100000, 'point count')
    }
  }
  return plan
}

function checkSize(raw){
  if(typeof raw !== 'string' || raw.length > maxBytes || encoder.encode(raw).length > maxBytes)
    throw new RangeError('RoundScope plan exceeds 4 MiB')
}

export function newPlan(map,title=''){
  return validate({version:1,id:uuid(),map,title,steps:[{title:'',note:'',items:[]}]})
}

export function importPlan(jsonText){
  checkSize(jsonText)
  const plan = validate(JSON.parse(jsonText))
  plan.id = uuid()
  encodePlan(plan)
  return plan
}

export function encodePlan(plan){
  const raw = JSON.stringify(validate(plan))
  checkSize(raw)
  return raw
}

export class PlanConflict extends Error {}

// Use the complete stored value as the revision, including changes within the same millisecond.
export function savePlan(plan, expected=revisions.get(plan)??null){
  const raw = encodePlan(plan)
  const name = key(plan.id)
  if(localStorage.getItem(name) !== expected) throw new PlanConflict()
  const value = Date.now() + '\n' + raw
  localStorage.setItem(name, value)
  revisions.set(plan,value)
  return value
}

export function read(id){
  const value = localStorage.getItem(key(id))
  if(value === null) return null
  const split = value.indexOf('\n')
  const updated = Number(value.slice(0,split))
  check(split > 0 && Number.isSafeInteger(updated) && updated > 0, 'timestamp')
  const raw = value.slice(split+1)
  checkSize(raw)
  const plan = validate(JSON.parse(raw))
  check(plan.id === id, 'stored id')
  revisions.set(plan,value)
  return {plan,updated,revision:value}
}

export function loadPlan(id){
  return read(id)?.plan ?? null
}

export function listPlans(){
  const result = []
  for(let i=0;i<localStorage.length;i++){
    const name = localStorage.key(i)
    if(!name?.startsWith(prefix)) continue
    try{
      const entry = read(name.slice(prefix.length))
      if(!entry) continue
      const {id,title,map} = entry.plan
      result.push({id,title,map,updated:entry.updated})
    }catch(error){
      // Keep other plans accessible if a single record is corrupt. Storage failures propagate.
      if(!(error instanceof SyntaxError || error instanceof TypeError || error instanceof RangeError)) throw error
    }
  }
  return result.sort((a,b)=>b.updated-a.updated)
}

export function removePlan(id, expected){
  const name=key(id)
  if(expected !== undefined && localStorage.getItem(name) !== expected) throw new PlanConflict()
  localStorage.removeItem(name)
}
