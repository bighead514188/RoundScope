import test from 'node:test'
import assert from 'node:assert/strict'
import {coachReport,matchesEvidence} from '../web/coach.js'
import {coachPayload,configError,validEndpoint,echoesKey} from '../web/coach-settings.js'

const origin={series_id:'fixture',team_name:'A',opponent_name:'B'}
const ref={rid:'fixture.1',map_name:'lotus',round_no:2,elapsed_ms:1250,fact:'<svg onload=alert()>'}
const report={
  series_id:origin.series_id,team:'A',opponent:'B',scope:'series',lang:'zh',
  maps:2,rounds:40,model:'<model>',local:true,cached:true,
  summary:'<script>test</script>',context:'10/20\n<details>test</details>',
  findings:[{title:'<title>', diagnosis:'A & B', adjustment:'<b>test</b>',
    refs:[ref,{...ref,rid:'fixture.2',elapsed_ms:null}]}],
  drill:'<img src=x>',limitations:['<a href=x>']
}

test('renders the sample and escaped statistics, model, findings and evidence',()=>{
  const {html,refs}=coachReport(report,'series',origin)
  assert.match(html,/2 个地图局 · 40 个回合/)
  assert.match(html,/本地模型 · &lt;model&gt; · 缓存结果/)
  assert.match(html,/10\/20\n&lt;details&gt;test&lt;\/details&gt;/)
  assert.match(html,/&lt;svg onload=alert\(\)&gt;/)
  assert.doesNotMatch(html,/<script|<title>|<img |<a href=|<svg onload=|<b>test/)
  assert.deepEqual(refs,report.findings[0].refs)
  assert.equal(html.match(/1\.25s/g).length,1)
  assert.deepEqual([...html.matchAll(/data-coach-ref="(\d+)"/g)].map(m=>m[1]),['0','1'])
})

test('optional statistics and local model labels are conditional',()=>{
  const {html}=coachReport({...report,context:'  ',local:false,cached:false},'series',origin)
  assert.doesNotMatch(html,/<details>|缓存结果/)
  assert.match(html,/远程模型/)
  assert.doesNotMatch(html,/数据事实/)
  const withObservation={...report,findings:[{...report.findings[0],observation:'<fact>'}]}
  const rendered=coachReport(withObservation,'series',origin).html
  assert.match(rendered,/数据事实<\/b> &lt;fact&gt;.*教练判断.*调整建议/s)
})

test('refuses mismatched report identity and invalid sample sizes',()=>{
  for(const patch of [{series_id:'other'},{team:'B'},{opponent:'C'},{scope:'map'},{lang:'en'},
    {maps:0},{rounds:-1},{rounds:'<b>'},{summary:null},{findings:[]},
    {findings:[{...report.findings[0],refs:[]}]},
    {findings:[{...report.findings[0],refs:[{...ref,elapsed_ms:'1'}]}]}]){
    assert.throws(()=>coachReport({...report,...patch},'series',origin))
  }
})

test('evidence must stay on the same team and within the selected game or round',()=>{
  const round={...origin,...ref,team_id:'A',game_id:'first',session_no:1}
  const other={...round,rid:'next',round_no:3}
  assert.ok(matchesEvidence(round,round,'round',ref))
  assert.ok(!matchesEvidence(other,round,'round',other))
  assert.ok(matchesEvidence(other,round,'map',other))
  for(const patch of [{game_id:'second'},{session_no:2}]){
    assert.ok(!matchesEvidence({...other,...patch},round,'map',other))
    assert.ok(matchesEvidence({...other,...patch},round,'series',other))
  }
  for(const patch of [{team_id:'B'},{series_id:'different'},{rid:'mismatch'},{map_name:'haven'}])
    assert.ok(!matchesEvidence({...other,...patch},round,'series',other))
  for(const scope of ['round','map'])
    assert.throws(()=>coachReport({...report,scope},scope,{...round,map_name:'haven'}))
})

const api={base_url:'https://model.example.com/v1',model:'demo/模型-2',key:'fixture-token'}
const anchor={rid:'fixture.3',scope:'map'}

test('local and preset payloads cannot carry manual credentials',()=>{
  assert.deepEqual(coachPayload('local',api,false,'zh',anchor),{...anchor,lang:'zh'})
  assert.equal(coachPayload('local',api,true,'zh',null),null)
  assert.deepEqual(coachPayload('configured',api,true,'en',anchor),
    {...anchor,lang:'en',provider:'configured',consent:true})
  for(const provider of ['configured','custom']){
    assert.equal(coachPayload(provider,api,false,'zh',anchor),null)
    assert.equal(coachPayload(provider,api,false,'zh',null),null)
  }
})

test('connection probes carry no replay identifiers or user notes',()=>{
  const fields={provider:'custom',lang:'en',api,consent:true}
  assert.deepEqual(coachPayload('custom',{...api,note:'private'},true,'en',null),fields)
  assert.deepEqual(coachPayload('custom',api,true,'en',{...anchor,note:'private'}),{...fields,...anchor})
  assert.deepEqual(coachPayload('configured',api,true,'en',null),{provider:'configured',lang:'en',consent:true})
})

test('reject decoded API key echoes in errors and nested report content',()=>{
  for(const key of ['test"secret','test\\secret','fixture-key']){
    assert.equal(echoesKey({error:'failed '+key},key),true)
    assert.equal(echoesKey({findings:[{refs:[{fact:key}]}]},key),true)
    assert.equal(echoesKey({[key]:'value',data:[null,true,42]},key),false)
  }
})

test('reject non-HTTPS, credentials, private hosts, queries and invalid model fields',()=>{
  for(const url of [api.base_url,api.base_url+'/chat/completions','https://api.example.com:9443'])
    assert.ok(validEndpoint(url))
  for(const url of ['http://api.example.com','https://user@api.example.com','https://x:y@api.example.com',
    'https://localhost','https://example.local','https://[::1]','https://[fc00::1]','https://[::ffff:c0a8:1]',
    'https://10.1.1.1','https://127.1','https://169.254.1.1','https://172.16.0.1','https://192.168.1.1',
    'https://100.64.0.1',api.base_url+'?',api.base_url+'#x',api.base_url+'a'.repeat(513)]){
    assert.equal(validEndpoint(url),false,url)
  }
  assert.equal(configError({...api,model:'a'.repeat(128),key:'x'.repeat(2048)}),'')
  for(const patch of [{model:'a'.repeat(129)},{model:'has space'},{model:'x\n'},
    {key:'x'.repeat(2049)},{key:''},{key:'汉字'},{key:'my token'},{key:'demo'}]){
    assert.equal(coachPayload('custom',{...api,...patch},true,'zh',anchor),null)
  }
})
