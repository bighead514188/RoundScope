import test from 'node:test'
import assert from 'node:assert/strict'
import {videoRange} from '../web/clip-player.js'

const row={series_id:'42',session_no:1,game_id:'g',live_start:'2026-01-01T00:01:00Z'}
const anchor={game:JSON.stringify(['42',1,'g']),second:10,live:Date.parse('2026-01-01T00:00:30Z')}
const clip={start_ms:-2400,end_ms:1800}

test('maps negative buy timestamps relative to barrier drop using only the same game',()=>{
  assert.deepEqual(videoRange(anchor,row,clip,50),{start:37.6,end:41.8,offset:40})
  for(const mismatch of [{series_id:'43'},{session_no:2},{game_id:'other'},{live_start:'?'}])
    assert.equal(videoRange(anchor,{...row,...mismatch},clip,50),null)
})
test('requires a complete clip inside the local file',()=>{
  assert.equal(videoRange(anchor,row,clip,40),null)
  assert.equal(videoRange(anchor,row,{...clip,start_ms:-41000},100),null)
  assert.equal(videoRange(null,row,clip,60),null)
})
