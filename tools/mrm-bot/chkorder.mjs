import { chromium } from 'playwright-core'; import { readFileSync } from 'fs'; import { pollUntil } from './waitready.mjs';
const [,,PLATE,CID,EXT]=process.argv;const SESS=readFileSync(process.env.SESSF||'session_base.txt','utf8').trim();const P=JSON.parse(readFileSync('photoplan.json','utf8'))[PLATE].map(x=>x[2]);
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();
process.on('uncaughtException',async e=>{console.error(String((e&&e.message)||e).split('\n')[0].replace(/https?:\S+/g,'<url>'));try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
await page.goto(`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_docview&domainid=1&objid=${CID}&extid=${EXT}&corole=4&${SESS}`,{waitUntil:'domcontentloaded'});
// 2026-12-22 speed job: the fixed 3 s wait became a poll. It ends early ONLY when the login form shows or the whole plan is on the page in order
// (a half-drawn, short or empty list is never believed earlier: the 3 s ceiling is the old wait). Nothing is printed about it: callers read the last line of stdout + stderr.
await pollUntil(page,(P)=>{if(document.querySelector('input[type=password]'))return true;const t=document.body.innerText.replace(/\s+/g,' ');const seg=t.slice(t.indexOf('Thumbnail Print'),t.indexOf('Documentation 1 per page'));const L=[...seg.matchAll(/\d+ \d\d\/\d\d\/\d\d \d\d:\d\d (.+?) Load JPG/g)].map(m=>m[1]);return L.length===P.length&&P.every((n,i)=>n===L[i]);},{timeout:3000,settle:200,arg:P});
// 2026-12-02 (WYP5152 test: 4 photos in Merimen read as 0): a lapsed session shows the login page, which has no photo list and read
// as "0 photos". Say LOGGEDOUT instead (mrm.safe logs in again / the worker puts the job back), never a count.
if(await page.evaluate(()=>!!document.querySelector('input[type=password]')).catch(()=>false)){console.log(PLATE,'LOGGEDOUT: the photo list page shows the Merimen login');await page.close();await b.close();process.exit(0);}
const t=await page.evaluate(()=>document.body.innerText.replace(/\s+/g,' '));
// review 2026-12-18: a session-timeout page has no password box and no photo list either: it read as "photos 0" and the whole
// set could be uploaded a second time. Only when the photo list itself is absent; same words as adjtotal.mjs.
if(!/Thumbnail Print/.test(t)&&/Not Logged|Session Timeout|Please login|User Not Logged/i.test(t)){console.log(PLATE,'LOGGEDOUT: the photo list page shows a logged-out message');await page.close();await b.close();process.exit(0);}
// review r4: any other page without the list (blank, an error page, still loading) also read as "photos 0". The list page is
// known by a document row or its own Upload Documents button; without them no count line is printed (the callers read that as
// "not read": photos.py uploads nothing, phase_b.py is put back).
if(!/Thumbnail Print/.test(t)&&!/Load (PDF|JPG)/.test(t)&&!/Upload Documents/i.test(t)&&!(await page.evaluate(()=>[...document.querySelectorAll('input')].some(e=>/Upload Documents/i.test(e.value||''))).catch(()=>false))){console.log(PLATE,'UNREADABLE: the photo list page did not load');await page.close();await b.close();process.exit(0);}
const seg=t.slice(t.indexOf('Thumbnail Print'),t.indexOf('Documentation 1 per page'));
const L=[...seg.matchAll(/\d+ \d\d\/\d\d\/\d\d \d\d:\d\d (.+?) Load JPG/g)].map(m=>m[1]);
const bad=P.map((n,i)=>n===L[i]?null:i+1+':'+n+'≠'+L[i]).filter(Boolean);// 2026-11-04: photos are uploaded in plan order, so walk both lists; a plan photo with no match is MISSING (batch 9: 3 photos silently dropped)
{const miss=[];let j=0;P.forEach((n,i)=>{if(L[j]===n)j++;else miss.push(i);});if(L.length<P.length)console.log(PLATE,'MISSING',miss.join(','));}
console.log(PLATE,'photos',L.length,'plan',P.length,'mismatch',bad.length,bad.slice(0,5).join(' | '));
if(process.env.LABELS_OUT){(await import('fs')).writeFileSync(process.env.LABELS_OUT,JSON.stringify(L));}// 2026-11-12: phase_b reads Merimen's real order to heal an out-of-order upload
await page.close();await b.close();
