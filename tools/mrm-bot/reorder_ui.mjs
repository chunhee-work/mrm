// reorder photos via the docview "Relabel/Reorder" page (UI click, sets the order boxes SDO*). node reorder_ui.mjs <cid> <ext> <map.json {"<current pos>":["<name now>",<new pos>]}> [save]
import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { pollUntil, clickOks, closeWindows } from './waitready.mjs';
const [,,CID,EXT,MF,MODE]=process.argv;const J=JSON.parse(readFileSync(MF,'utf8'));const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const ctx=b.contexts()[0];const page=await ctx.newPage();let pop=null;
// 2026-12-22 speed job: only the pages THIS run opened are closed (it used to close every page but pages()[0], other cases' tabs too);
// waits are polls with the old wait as ceiling, a ceiling that is hit is said on stdout before the last line.
const mine=[page];const track=p=>{mine.push(p);p.on('popup',track);};
page.on('popup',p=>{pop=p;track(p);});page.on('dialog',d=>d.accept().catch(()=>{}));
const ceil=(what,ms)=>console.log('waited',ms,'ms for',what,'- going on');
const LINK=()=>!!document.querySelector('input[type=password]')||[...document.querySelectorAll('a')].some(a=>/Relabel\/Reorder/.test(a.innerText||''));
const EXPECT=+process.env.EXPECT_ROWS||0;   // the photo list = the Relabel page with exactly this many rows (also under 21 photos)
try{await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'});
 if(!await pollUntil(page,LINK,{timeout:2500,settle:200}))ceil('the Relabel/Reorder links',2500);
 const links=page.locator('a:has-text("Relabel/Reorder")');const n=await links.count();let target=null;
 for(let i=n-1;i>=0;i--){pop=null;await links.nth(i).click();for(let k=0;k<20&&!pop;k++)await page.waitForTimeout(300);const tp=pop||page;
  await pollUntil(tp,(w)=>{const k=document.querySelectorAll('input[name^=ONM]').length;return document.readyState!=='loading'&&(w?k===w:k>20);},{timeout:2500,settle:300,arg:EXPECT});
  const c=await tp.evaluate(()=>document.querySelectorAll('input[name^=ONM]').length).catch(()=>0);if(EXPECT?c===EXPECT:c>20){target=tp;break;}if(pop)await pop.close().catch(()=>{});else await page.goBack();await pollUntil(page,LINK,{timeout:1500,settle:200});}
 if(!target){console.log('no photo page');process.exitCode=1;}
 else{const r=await target.evaluate((J)=>{const rows=[...document.querySelectorAll('input[name^=ONM]')].map(o=>{const tr=o.closest('tr');return {o,sdo:tr.querySelector('input[name^=SDO]')}});
  const bad=[];rows.forEach((x,i)=>{const k=String(i+1);if(!J[k]){bad.push(k+':no map');return;}if(x.o.value.trim()!==J[k][0])bad.push(k+':is '+x.o.value);if(+x.sdo.value!==i+1)bad.push(k+':sdo '+x.sdo.value);});
  if(rows.length!==Object.keys(J).length)bad.push('count '+rows.length);
  if(!bad.length)rows.forEach((x,i)=>{x.sdo.value=String(J[String(i+1)][1]);x.sdo.dispatchEvent(new Event('change',{bubbles:true}));x.sdo.dispatchEvent(new Event('blur'));});
  return {bad,n:rows.length};},J);
 console.log('rows',r.n,'bad',JSON.stringify(r.bad));
 if(MODE==='save'&&!r.bad.length){const clicked=await target.evaluate(()=>{const bs=[...document.querySelectorAll('input[type=button],button,input[type=submit]')].find(e=>/^\s*Save\s*$/i.test(e.value||e.innerText||''));if(bs)bs.click();return !!bs;});
  if(clicked){   // the old fixed 5 s: the save answers with an OK box (clickOks presses it); no box = the whole 5 s as before
   if(!await pollUntil(target,()=>[...document.querySelectorAll('input,button')].some(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null),{timeout:5000,settle:0}))ceil('the OK box after Save',5000);
   await clickOks(target,{max:3,gap:1200}).catch(()=>{});console.log('saved');}
  else{console.log('NOT SAVED: no Save button on the page');process.exitCode=1;}}
 }
}finally{await closeWindows(page);for(const p of mine)await p.close().catch(()=>{});await b.close();}   // only this script's own tabs: other cases share this Chrome
