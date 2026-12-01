// Drive the actual self-contained file in a fresh browser profile, with no npm dependencies.
// This smoke test only connects to the disposable browser it just launched.
const {spawn}=require('node:child_process'), fs=require('node:fs'), os=require('node:os'), path=require('node:path');
const {pathToFileURL}=require('node:url'), assert=require('node:assert/strict');
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function until(fn, seconds=12){let last;for(let i=0;i<seconds*10;i++){try{const value=await fn();if(value)return value}catch(e){last=e}await pause(100)}throw last||new Error('browser condition timed out')}
async function main(){
 const [exe,html]=process.argv.slice(2), dir=fs.mkdtempSync(path.join(os.tmpdir(),'atlas-chromium-'));
 const args=['--headless','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-extensions','--disable-gpu','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--user-data-dir='+dir,'about:blank'];
 if(process.getuid?.()===0)args.unshift('--no-sandbox');
 const browser=spawn(exe,args,{stdio:'ignore',windowsHide:true});let ws,send;
 try{
   const port=await until(()=>fs.readFileSync(path.join(dir,'DevToolsActivePort'),'utf8').split(/\r?\n/)[0]);
   const targets=await until(async()=>{const v=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();return v.find(t=>t.type==='page')});
   ws=new WebSocket(targets.webSocketDebuggerUrl);const jobs=new Map(),unexpected=[],failures=[];let seq=0;
   ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&jobs.has(m.id)){const [ok,no]=jobs.get(m.id);jobs.delete(m.id);m.error?no(Error(m.error.message)):ok(m.result)}
     if(m.method==='Network.requestWillBeSent'&&/^https?:/.test(m.params.request.url))unexpected.push(m.params.request.url);
     if(m.method==='Runtime.exceptionThrown')failures.push(m.params.exceptionDetails.text)};
   await new Promise((ok,no)=>{ws.onopen=ok;ws.onerror=no});
   send=(method,params={})=>new Promise((ok,no)=>{jobs.set(++seq,[ok,no]);ws.send(JSON.stringify({id:seq,method,params}))});
   const run=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
   await send('Page.enable');await send('Network.enable');await send('Runtime.enable');await send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});await send('Page.navigate',{url:pathToFileURL(html).href});
   await until(()=>run('document.querySelector("#ledger button")!==null'));
   const txt=id=>run('document.getElementById('+JSON.stringify(id)+').textContent');
   const click=sel=>run('document.querySelector('+JSON.stringify(sel)+').click()');
   const change=async(id,value,event='change')=>run('(()=>{const el=document.getElementById('+JSON.stringify(id)+');el.value='+JSON.stringify(value)+';el.dispatchEvent(new Event('+JSON.stringify(event)+'));})()');
   assert.match(await txt('scope'),/observations, not proven introductions/);
   assert.match(await txt('detail'),/Observed at boundary/);assert.match(await txt('detail'),/\\x80/);
   assert.equal(await run('window.injected||0'),0);assert.equal(await run('document.querySelectorAll("img").length'),0);
   await change('presence','active');assert.match(await txt('ledger'),/No matching records/);
   await click('#reset');await change('search','engineering','input');assert.match(await txt('matched'),/^1 finding/);
   await change('rule','non-utf8');await change('status','accepted');assert.match(await txt('ledger'),/No matching records/);
   await click('#reset');await click('#detail .event:last-child .linklike');assert.match(await txt('detail'),/Publish release/);
   assert.match(await txt('detail'),/Resolved/);await click('#detail .event .linklike');assert.match(await txt('detail'),/Rename before packaging/);
   await click('#tab-commit');await change('search','Import','input');assert.match(await txt('detail'),/Import\\u202earchive/);
   await send('Emulation.setDeviceMetricsOverride',{width:375,height:812,deviceScaleFactor:1,mobile:true});
   assert.equal(await run('document.documentElement.scrollWidth<=innerWidth'),true);
   assert.deepEqual(unexpected,[]);assert.deepEqual(failures,[]);
   console.log('Browser: file://, offline, CSP, boundary copy, search/filter, bidirectional drill-down and mobile width passed');
 }finally{
   if(ws?.readyState===1&&send){send('Browser.close').catch(()=>{});await pause(350);ws.close()}
   if(browser.exitCode===null){browser.kill();await pause(350)}
   fs.rmSync(dir,{recursive:true,force:true,maxRetries:6,retryDelay:120});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
