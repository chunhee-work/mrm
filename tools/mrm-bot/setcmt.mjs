import { chromium } from 'playwright-core';
import { readFileSync } from 'fs';
const [,,CID,EXT,SESSF,CMTF]=process.argv;const SESS=readFileSync(SESSF,'utf8').trim();const C=JSON.parse(readFileSync(CMTF,'utf8'));
const b=await chromium.connectOverCDP((process.env.CDP||'http://127.0.0.1:9222'));const page=await b.contexts()[0].newPage();page.on('dialog',async d=>{await d.accept().catch(()=>{});});
process.on('uncaughtException',async e=>{console.error((e&&e.stack)||e);try{await page.close();}catch{}process.exit(1);});// a throw must not leave this tab open in the shared Chrome (review r5)
const url=`https://www.merimen.com.my/claims/index.cfm?fusebox=MTRestinterface&fuseaction=dsp_details&caseid=${CID}&extid=${EXT}&tpins=0&${SESS}`;
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
// A plain key is the cell's first text, #n counted among rows of that first text (as before: apply_plan.py's "Door Striker#1" =
// catalogue row, "#2" = its manual copy). plan #246 E: a key starting with "=" is the FULL row text (rows.mjs field 4, bracket
// included), #n counted among rows of that same full text; finish.py sends the door hinge keys this way. The two never mix:
// the full text is read PDS first, as rows.mjs reads it, and counted only on rows with a price field (PPT), the rows rows.mjs lists, so the two agree (review 2026-12-05). A manual copy row's full text is the catalogue row's first text, so an unprefixed full-text match took the wrong row. Every key that matched no row is printed as NOT SET (it was skipped without a word before).
// 2026-12-06 (WYP5152 test, repo): the row's own bracket decides Upper/Lower (door hinge) and Front/Rear (regulator motor); the plan's comment only gives the side. Merged 2026-12-10 with the live full-text keys (= / NOT SET).
const r=await page.evaluate((C)=>{const fixc=(full,c)=>{c=String(c);if(/&/.test(c))return c;const sd=(c.match(/\b(LH|RH)\b/)||[])[1],br=(full.match(/\[([^\]]*)\]/)||[])[1]||'';if(!sd||!br)return c;
  if(/Door (Front|Rear) Hinge/i.test(full)){const m=br.match(new RegExp('\\b'+sd+'\\s+(Upper|Lower)\\b','i'));if(m)return m[1][0].toUpperCase()+m[1].slice(1).toLowerCase()+' '+sd;}
  if(/Door Regulator Motor/i.test(full)){const m=br.match(new RegExp('\\b'+sd+'([FR])\\b'));if(m)return (m[1]==='F'?'Front ':'Rear ')+sd;}return c;};
  const n=+document.querySelector('[name=PROWCNT]').value;const o=[];const used={};const seen={};const seenF={};for(let i=1;i<=n;i++){const td=document.getElementById('PTDS'+i)||document.getElementById('PDS'+i);if(!td){const pt0=document.querySelector('[name=PPT'+i+']');const c0=pt0&&pt0.closest('tr')&&pt0.closest('tr').cells[1];if(c0){const f0=c0.textContent.replace(/\s+/g,' ').trim();seenF[f0]=(seenF[f0]||0)+1;}continue;}const d=(td.tagName==='INPUT'?td.value:((td.childNodes[0]||{}).textContent||'')).trim();const fe=document.getElementById('PDS'+i)||td;const f=(fe.tagName==='INPUT'?fe.value:fe.textContent).replace(/\s+/g,' ').trim();seen[d]=(seen[d]||0)+1;const hasPt=!!document.querySelector('[name=PPT'+i+']');if(hasPt)seenF[f]=(seenF[f]||0)+1;const ks=(hasPt?['='+f+'#'+seenF[f],'='+f]:[]).concat([d+'#'+seen[d],d]);const k=ks.find(x=>x in C);if(k===undefined)continue;const cm=AddCmmt('P',String(i));cm.value=fixc(f,C[k]);if(typeof FormStoreUpdate==='function')FormStoreUpdate(cm);if(cm.onblur)cm.onblur();used[k]=1;o.push(d);}return {o,miss:Object.keys(C).filter(k=>!used[k])};},C);
console.log('comments set on',r.o.join(', '));for(const k of r.miss)console.log('NOT SET',k);
await page.evaluate(()=>{document.querySelectorAll('img').forEach(im=>im.style.pointerEvents='none');});await page.getByText('Save',{exact:true}).first().click({force:true}).catch(()=>{});await page.waitForTimeout(6000);
for(let i=0;i<3;i++){const ok=await page.evaluate(()=>{const t=[...document.querySelectorAll('input,button')].find(e=>/^OK$/.test((e.value||e.innerText||'').trim())&&e.offsetParent!==null);if(t){t.click();return true;}return false;});if(!ok)break;await page.waitForTimeout(1200);}
await page.goto(url,{waitUntil:'domcontentloaded'});await page.waitForTimeout(4500);
console.log('VERIFY',await page.evaluate(()=>[...document.querySelectorAll('input.clsCmmt')].map(c=>{const td=c.closest('td');return td.childNodes[0].textContent.trim()+' -> '+c.value}).join(' | ')));
await page.close();await b.close();
