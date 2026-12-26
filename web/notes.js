import {$,btn,icon,safe} from './ui.js'

// Store only the identifier and the coach's own words, scoped to this browser origin.
const key=rid=>'roundscope:note:1:'+rid
export function readMark(rid){
  try{return localStorage.getItem(key(rid))}
  catch{return null}
}
export function editor(rid,status=''){
  const text=readMark(rid)
  return `<div class="notepad" id="notepad"><div class="line">
    <label for="memo">${icon('bookmark',15)} 教练笔记</label>
    <small aria-live="polite">${status||'保存在本浏览器 · 收藏会写入当前范围简报'}</small>
  </div><div class="row"><input id="memo" maxlength="280" value="${safe(text)}" placeholder="如：下次复查 A 大道首烟后的补防时机" autocomplete="off">
    ${text==null?'':btn('unmark','移除收藏与笔记','btn',rid)}
    ${btn('mark',text==null?'收藏回合':'保存笔记','btn solid',rid)}
  </div></div>`
}
export function saveMark(rid,remove){
  try{
    if(remove)localStorage.removeItem(key(rid))
    else localStorage.setItem(key(rid),$('memo').value.trim().slice(0,280))
  }catch{
    $('notepad').querySelector('small').textContent='保存失败，请允许本站使用本地存储。'
    return false
  }
  $('notepad').outerHTML=editor(rid,remove?'已移除收藏与笔记':'已保存 · 在「回合档案」中选择「我的收藏」查看')
  return true
}
