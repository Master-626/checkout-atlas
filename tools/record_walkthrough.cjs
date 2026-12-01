// Developer utility: record a real Chromium session against the Relay report.
// Requires Node, Playwright, Chromium, and ffmpeg with libx264. No server.
// node tools/record_walkthrough.cjs path/to/demo.html output-dir NEW-scratch-dir
// Optional: CHROMIUM_PATH, FFMPEG. Captions and the pointer are outside the report.
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { spawnSync } = require('node:child_process');
const { chromium } = require('playwright');
const { performance } = require('node:perf_hooks');
const assert = require('node:assert/strict');
const sleep = t => new Promise(r => setTimeout(r,t));

async function main() {
  if (process.argv.length !== 5) throw Error('Expected report HTML, output dir and a new scratch dir');
  const [input,out,tmp] = process.argv.slice(2).map(p=>path.resolve(p));
  fs.mkdirSync(tmp);
  fs.mkdirSync(out,{recursive:true});
  const report = pathToFileURL(input).href;
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH || undefined});
  try {
    const context = await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:1,offline:true});
    const page = await context.newPage();
    const errors = []; page.on('pageerror', e => errors.push(String(e)));
    await page.goto(report);
    assert.equal(await page.locator('#k-commits').innerText(), '8');
    assert.equal(await page.locator('#k-active').innerText(), '1');
    assert.equal(await page.locator('#k-past').innerText(), '3');
    await page.screenshot({path:path.join(out,'workbench.png')});
    await page.setViewportSize({width:1280,height:900});
    const stage = path.join(tmp,'stage.html');
    fs.writeFileSync(stage,`<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;background:#123645;color:#f7f6ec;font-family:"Segoe UI",sans-serif}iframe{display:block;border:0;width:100vw;height:794px}
footer{height:106px;display:flex;align-items:center;gap:22px;padding:0 35px;border-top:4px solid #75b9a7}b{font:17px Consolas,monospace;color:#cae4d8;padding:12px;border:1px solid #689388;border-radius:5px}
strong{font-size:24px}p{margin:3px 0 0;font-size:18px;color:#dfe7e1}aside{pointer-events:none;position:fixed;z-index:10;left:100px;top:100px;width:19px;height:26px;filter:drop-shadow(0 1px 2px #08334299)}
</style><iframe title="Actual Relay offline report"></iframe><aside><svg viewBox="0 0 19 26"><path d="M2 2L17 14l-7 1-3 8z" fill="#fcfcf8" stroke="#234758" stroke-width="2"/></svg></aside>
<footer><b id="step"></b><div><strong id="heading"></strong><p id="caption"></p></div></footer>`);
    await page.goto(pathToFileURL(stage).href);
    await page.locator('iframe').evaluate((el,src)=>{el.src=src;},report);
    const app = page.frameLocator('iframe');
    await app.locator('#ledger button').first().waitFor();
    const frames = [];
    let running=true;
    const captions=[];
    let lastX=110,lastY=25,start;
    async function caption(step,heading,body) {
      await page.evaluate(([s,h,b])=>{
        document.getElementById('step').textContent=s;document.getElementById('heading').textContent=h;document.getElementById('caption').textContent=b;
      },[step,heading,body]);
      captions.push({at_s:start?Number(((performance.now()-start)/1000).toFixed(2)):0,heading,body});
    }
    async function go(target) {
      await target.scrollIntoViewIfNeeded();
      const box=await target.boundingBox(); assert(box);
      const x=box.x+Math.min(65,box.width/2), y=box.y+box.height/2;
      for(let i=1;i<=7;i++){
        const px=lastX+(x-lastX)*i/7, py=lastY+(y-lastY)*i/7;
        await page.mouse.move(px,py);
        await page.locator('aside').evaluate((el,[a,b])=>{el.style.left=a+'px';el.style.top=b+'px';},[px,py]);
        await sleep(53);
      }
      lastX=x;lastY=y;
    }
    await caption('01 / 05','Read the route','Eight first-parent commits, four risks observed, one still present at the release tip.');
    start=performance.now();
    const capture=(async()=>{
      while(running){
        const t=performance.now(),name='frame-'+String(frames.length).padStart(5,'0')+'.jpg';
        await page.screenshot({type:'jpeg',quality:93,path:path.join(tmp,name)});
        frames.push({t,name});await sleep(Math.max(1,160-(performance.now()-t)));
      }
    })();
    try {
      await sleep(2900);
      await caption('02 / 05','Filter the register','Show historical-only findings, then search for the export path.');
      const presence=app.locator('#presence');await go(presence);await presence.selectOption('past');
      assert.equal(await app.locator('#ledger button').count(),3);
      await sleep(1200);
      const search=app.locator('#search');await go(search);await search.click();await search.pressSequentially('exports',{delay:190});
      assert.equal(await app.locator('#ledger button').count(),1);
      assert.match(await app.locator('#detail').innerText(),/exports\/nightly:preview.csv/);
      await sleep(2200);
      await caption('03 / 05','Follow the first-parent evidence','This path reached main at the merge. Open that event to inspect its commit and tree.');
      const link=app.locator('#detail .linklike').filter({hasText:'Merge export preview'});await go(link);await sleep(850);await link.click();
      assert.match(await app.locator('#detail h2').innerText(),/Merge export preview/);
      await sleep(2600);
      await caption('04 / 05','Locate the repair','Search commit subjects to see exactly when the nightly filename became portable.');
      const cmSearch=app.locator('#search');await go(cmSearch);await cmSearch.click();await cmSearch.pressSequentially('Rename',{delay:180});
      assert.equal(await app.locator('#ledger button').count(),1);
      assert.match(await app.locator('#detail').innerText(),/Resolved/);
      await sleep(2900);
      await caption('05 / 05','Hand off remaining work','Filter on the planned disposition: the archived device path still has an owner and a next step.');
      const tab=app.locator('#tab-find');await go(tab);await tab.click();
      const status=app.locator('#status');await go(status);await status.selectOption('planned');
      assert.equal(await app.locator('#ledger button').count(),1);
      assert.match(await app.locator('#detail').innerText(),/release-eng/);
      assert.match(await app.locator('#detail').innerText(),/Rename the archived device path/);
      await sleep(3900);
    } finally { running=false; await capture; }
    const end=performance.now();
    const dur=(end-frames[0].t)/1000;
    assert(frames.length>45);assert.equal(errors.length,0,errors.join('; '));
    const manifest=['ffconcat version 1.0'];
    frames.forEach((frame,i)=>manifest.push(`file '${frame.name}'`, 'duration '+(((frames[i+1]?.t??end)-frame.t)/1000).toFixed(5)));
    manifest.push(`file '${frames.at(-1).name}'`);
    fs.writeFileSync(path.join(tmp,'frames.ffconcat'),manifest.join('\n')+'\n');
    const enc=spawnSync(process.env.FFMPEG||'ffmpeg',['-hide_banner','-loglevel','error','-y','-f','concat','-safe','1','-i','frames.ffconcat','-an','-vf','fps=24','-t',dur.toFixed(3),'-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',path.join(out,'walkthrough.mp4')],{cwd:tmp,stdio:'inherit'});
    if(enc.status!==0)throw enc.error||Error('ffmpeg failed');
    fs.writeFileSync(path.join(tmp,'recording.json'),JSON.stringify({frames:frames.length,duration_s:dur,browser:browser.version(),captions},null,2));
    console.log(JSON.stringify({frames:frames.length,duration_s:dur,captions:captions.length,offline:true}));
  } finally { await browser.close(); }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
