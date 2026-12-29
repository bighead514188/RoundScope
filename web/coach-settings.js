import {english} from './lexicon.js'
import {safe} from './ui.js'

const tr=(cn,en)=>english?en:cn
const empty=()=>({provider:'local',base_url:'',model:'',key:''})
// Shared only between replay dialogs in this document. Never serialize this
// object to history, markup, browser storage or a query string.
let draft=empty()
globalThis.addEventListener?.('pagehide',()=>{
  draft=empty()
  const key=document.getElementById('coach-key')
  if(key)key.value=''
})
globalThis.addEventListener?.('pageshow',e=>{
  if(e.persisted&&document.getElementById('coach-provider'))document.querySelector('#panel[open]')?.close()
})

// Inspect decoded text, not serialized JSON where quotes and backslashes are escaped.
export function echoesKey(payload,key){
  if(!key)return false
  const pending=[payload]
  while(pending.length){
    const value=pending.pop()
    if(typeof value==='string'&&value.includes(key))return true
    if(value&&typeof value==='object')for(const child of Object.values(value))pending.push(child)
  }
  return false
}

// Reject obvious mistakes before enabling a request. DNS and final address
// checks belong to the server, which alone connects to the selected endpoint.
export function validEndpoint(value){
  if(!/^https:\/\/[!-~]+$/i.test(value)||value.length>512||/[?#\\]/.test(value))return false
  try{
    const url=new URL(value)
    const authority=value.split('/')[2]
    if(!authority||/[@%]/.test(authority)||url.port==='0')return false
    const host=url.hostname.replace(/\.$/,'')
    if(host.startsWith('['))return /^\[[23][0-9a-f]{3}:/.test(host)&&!host.startsWith('[2001:db8:')
    if(!host.includes('.')||/(^|\.)(localhost|local|internal|lan|home|arpa)$/.test(host))return false
    if(!/^\d+\.\d+\.\d+\.\d+$/.test(host))
      return host.split('.').every(label=>/^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/.test(label))
    const [a,b,c]=host.split('.').map(Number)
    return !(a===0||a===10||a===127||a>=224||a===100&&b>=64&&b<=127||a===169&&b===254||
      a===172&&b>=16&&b<=31||a===192&&(b===168||b===0&&[0,2].includes(c))||
      a===198&&(b===18||b===19||b===51&&c===100)||a===203&&b===0&&c===113)
  }catch{return false}
}

export function configError(api){
  if(!validEndpoint(api.base_url))
    return tr('请填写公网 HTTPS 地址，不附带凭据、查询参数或锚点。','Use a public HTTPS URL without credentials, query or fragment.')
  if(!/^[^\p{C}\p{Z}]{1,128}$/u.test(api.model))
    return tr('请填写模型 ID，限 128 个可见字符，不含空格。','Use 1–128 visible characters without spaces for the model ID.')
  if(!/^[!-~]{1,2048}$/.test(api.key))
    return tr('请填写 API Key，限 2048 个可见 ASCII 字符，不含空格。','Use 1–2048 visible ASCII characters without spaces for the API key.')
  if(api.base_url.includes(api.key)||api.model.includes(api.key))
    return tr('请勿把密钥写在地址或模型 ID 中。','Keep the key out of the URL and model ID.')
  return ''
}

export function coachPayload(provider,api,consent,lang,round){
  const payload=round?{rid:round.rid,scope:round.scope,lang}:{lang}
  if(provider==='local')return round?payload:null
  if(consent!==true||!['custom','configured'].includes(provider))return null
  if(provider==='custom'){
    if(configError(api))return null
    payload.api={base_url:api.base_url,model:api.model,key:api.key}
  }
  return {...payload,provider,consent:true}
}

export function coachSettings(root,status,changed){
  const configured=status.configured
  root.innerHTML=`<fieldset class="coach-settings">
    <label class="coach-provider">${tr('模型来源','Provider')}
      <select id="coach-provider" autocomplete="off">
        <option value="local">${tr('本地 Qwen','Local Qwen')}</option>
        ${configured?`<option value="configured">${tr('服务端预设','Server preset')}</option>`:''}
        ${status.custom===true?`<option value="custom">${tr('外部 API','External API')}</option>`:''}
      </select>
    </label>
    ${status.custom===true?'':`<small>${tr('仅直连本机服务时可手动填写外部 API。','Manual API settings require a direct local connection.')}</small>`}
    <div id="coach-external" hidden>
      <small id="coach-preset">${safe(configured?.host)} · ${safe(configured?.model)}</small>
      <div id="coach-custom" hidden>
        <label>${tr('API 根地址或完整 Chat Completions 地址','API base URL or full Chat Completions URL')}
          <input id="coach-url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://example.com/v1">
        </label>
        <label>${tr('模型 ID','Model ID')}<input id="coach-model" autocomplete="off" spellcheck="false"></label>
        <label for="coach-key">API Key</label>
        <div class="coach-key-row"><input id="coach-key" type="password" autocomplete="new-password" spellcheck="false"
          data-1p-ignore data-lpignore="true" data-bwignore autocapitalize="none">
          <button type="button" id="coach-clear">${tr('清除密钥','Clear key')}</button></div>
        <small>${tr('密钥仅保留在当前页面，刷新或更改地址即清除。','Key kept in this page only. Reloading or changing the URL clears it.')}</small>
        <small id="coach-config-error" role="status"></small>
      </div>
      <label class="coach-consent"><input type="checkbox" autocomplete="off" id="coach-consent">
        <span>${tr('我已确认该服务不留存数据、不用于训练。同意分析时发送比赛节选和统计，测试和分析均可能计费。',
          'I verified this service neither retains data nor trains on it. I agree to send match excerpts and statistics for analysis. Tests and analyses may incur fees.')}</span>
      </label>
      <div class="coach-probe">
        <button type="button" id="coach-test">${tr('测试连接','Test connection')}</button>
        <small>${tr('仅发极短测试，不含比赛数据，可能计费。','Short test only. No match data. Fees may apply.')}</small>
      </div>
      <small id="coach-test-result" role="status"></small>
    </div>
  </fieldset>`
  const get=id=>root.querySelector('#coach-'+id)
  const select=get('provider'),url=get('url'),model=get('model'),key=get('key'),consent=get('consent')
  const fieldset=root.querySelector('fieldset')
  const feedback=get('test-result')
  select.value=draft.provider
  if(!select.value)select.value=draft.provider='local'
  url.value=draft.base_url
  model.value=draft.model
  // A retained key never goes back into a new dialog's DOM, even as a value.
  function update(){
    const provider=select.value
    const custom=provider==='custom'
    get('external').hidden=provider==='local'
    get('preset').hidden=provider!=='configured'
    get('custom').hidden=!custom
    get('clear').disabled=!draft.key&&!key.value
    key.placeholder=draft.key&&!key.value?tr('已保留密钥','Key in memory'):''
    const error=custom?configError(draft):''
    get('config-error').textContent=error
    get('test').disabled=!consent.checked||!!error||provider==='configured'&&!configured?.ready
  }
  function clearKey(){
    key.value=''
    draft.key=''
  }
  function edit(target){
    if(fieldset.disabled)return
    if(target!==consent)consent.checked=false
    if(target===select){
      draft.provider=select.value
      key.value=''
    }else if(target===url){
      clearKey()
      draft.base_url=url.value.trim()
    }else if(target===model)draft.model=model.value.trim()
    else if(target===key)draft.key=key.value.trim()
    feedback.textContent=''
    update()
    changed()
  }
  get('clear').onclick=()=>{clearKey();edit(key)}
  select.onchange=()=>edit(select)
  consent.onchange=()=>edit(consent)
  for(const field of [url,model,key])field.oninput=()=>edit(field)
  update()
  return {
    feedback,
    get provider(){return select.value},
    get selected(){
      if(select.value==='configured')return configured
      if(select.value==='custom')return {model:draft.model,local:false,ready:true}
      return status
    },
    payload(lang,round){
      if(fieldset.disabled||select.value!==draft.provider||!this.selected?.ready)return null
      if(select.value==='custom'&&(url.value.trim()!==draft.base_url||model.value.trim()!==draft.model||
        (key.value&&key.value.trim()!==draft.key)))return null
      return coachPayload(select.value,draft,consent.checked,lang,round)
    },
    lock(locked){fieldset.disabled=locked},
    busy(pending){update();if(pending)get('test').disabled=true},
    dispose(){key.value='';consent.checked=false}
  }
}
