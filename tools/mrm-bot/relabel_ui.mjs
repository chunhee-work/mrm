// relabel photos via the docview "Relabel/Reorder" link (UI click, no hand-built URL)
// node relabel_ui.mjs <cid> <extid> '{"9":["General View","Side View"]}' [save]
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { pollUntil, clickOks, closeWindows } from './waitready.mjs';
const [,,CID,EXT,JS,MODE]=process.argv;const J=JSON.parse(JS);const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];const page=await ctx.newPage();let pop=null;
// 2026-12-22 speed job: only the pages THIS run opened (its own page and every popup of it) are closed at the end. It used to close
// ctx.pages().slice(1): another case's applyall tab, saving in the next window, went with it. Waits are polls with the old wait as ceiling;
// a ceiling that is hit is said on stdout BEFORE the last line (phase_b reads the last line: "saved").
const mine=[page];const track=p=>{mine.push(p);p.on('popup',track);};
page.on('popup',p=>{pop=p;track(p);});page.on('dialog',d=>d.accept().catch(()=>{}));
const ceil=(what,ms)=>console.log('waited',ms,'ms for',what,'- going on');
const LINK=()=>!!document.querySelector('input[type=password]')||[...document.querySelectorAll('a')].some(a=>/Relabel\/Reorder/.test(a.innerText||''));
const EXPECT=+process.env.EXPECT_ROWS||0;   // the photo list = the Relabel page with exactly this many rows (also under 21 photos)
try{
 await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'});
 if(!await pollUntil(page,LINK,{timeout:2500,settle:200}))ceil('the Relabel/Reorder links',2500);
 const links=page.locator('a:has-text("Relabel/Reorder")');const n=await links.count();
 // the photos section's link is the one nearest to the photo rows: try each and pick the page whose ONM count matches the photo count
 let target=null;
 for(let i=n-1;i>=0;i--){pop=null;await links.nth(i).click();for(let k=0;k<20&&!pop;k++)await page.waitForTimeout(300);
  const tp=pop||page;await pollUntil(tp,(w)=>{const k=document.querySelectorAll('input[name^=ONM]').length;return document.readyState!=='loading'&&(w?k===w:k>20);},{timeout:2500,settle:300,arg:EXPECT});
  const c=await tp.evaluate(()=>[...document.querySelectorAll('input[name^=ONM]')].map(e=>e.value)).catch(()=>[]);
  console.log('link',i,'popup',!!pop,'ONM',c.length,c.slice(0,3));
  if(EXPECT?c.length===EXPECT:c.length>20){target=tp;break;} if(pop)await pop.close().catch(()=>{});else await page.goBack();await pollUntil(page,LINK,{timeout:1500,settle:200});}
 if(!target){console.log('no photo relabel page');}
 else{
  const r=await target.evaluate((J)=>{const onm=[...document.querySelectorAll('input[name^=ONM]')];const out=[],bad=[];
   for(const k in J){const e=onm[+k-1];if(!e){bad.push(k+':missing');continue;}if(e.value.trim()!==J[k][0]){bad.push(k+':is '+e.value);continue;}e.value=J[k][1];e.dispatchEvent(new Event('change',{bubbles:true}));out.push(k+'->'+J[k][1]);}
   return {out,bad};},J);
  console.log('set',r.out.length,'bad',JSON.stringify(r.bad));
  if(MODE==='save'&&!r.bad.length){const clicked=await target.evaluate(()=>{const bs=[...document.querySelectorAll('input[type=button],button,input[type=submit]')].find(e=>/^\s*Save\s*$/i.test(e.value||e.innerText||''));if(bs)bs.click();return !!bs;});
   if(clicked){   // the old fixed 4 s: the save answers with an OK box (clickOks presses it); no box = the whole 4 s as before
    if(!await pollUntil(target,()=>[...document.querySelectorAll('input,button')].some(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null),{timeout:4000,settle:0}))ceil('the OK box after Save',4000);
    await clickOks(target,{max:3,gap:1200}).catch(()=>{});console.log('saved');}
   else{console.log('NOT SAVED: no Save button on the page');process.exitCode=1;}}
 }
}finally{await closeWindows(page);for(const p of mine)await p.close().catch(()=>{});await b.close();}   // only this script's own tabs: other cases share this Chrome
