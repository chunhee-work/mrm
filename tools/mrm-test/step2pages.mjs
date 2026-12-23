// Fake Step 2 pages: Select Parts (dsp_selection), estimate details (dsp_details), case header (dsp_clmheader).
// The element names and page functions are the ones applyall / rows / setcmt / finish.py use on the live page (taken from those scripts,
// 2026-12-22). What happens to a row that was never saved is a guess that reproduces b19 (QCL288); see `newRow`.
import { esc, fuse, sleep } from './fake.mjs';

// cat: [[value '40@1111', name, bracket, list price or null (N/A)]]; lab: labels shown in the N (CL) and the R (CLR) column
export function newCase(o = {}) {
  return {
    cat: [], lab: [], misc: ['Other items', 'Electrical (check & diagnose)'],
    CP: new Set(), CL: new Set(), CLR: new Set(), CM: new Set(), rows: [], mrow: {}, paint: '',
    saves: { sel: 0, det: 0 }, forms: [], posted: [],
    lat: 80,             // server answer time, ms
    latSave: 0,          // > 0: answer time of a save, ms (otherwise `lat`)
    fill: 400,           // the price boxes are filled this long after the row elements exist (a getter can give every page load its own time)
    lateRows: 0,         // > 0: the second half of the rows is drawn this many ms after the page is there; PROWCNT counts them from the start (CDR332)
    noGroup: [],         // numbers of part groups the page does not know (oest.PGrp has no such entry)
    noClone: false,      // true: PCloneRow adds no row and throws nothing
    newRow: 'locked',    // 'locked': condition and comment typed on a row that was never saved are lost (b19); 'kept': they are saved
    shift: true,         // a manual row added in the middle moves the prices of the rows below it
    thatcham: true,      // a save with new ticks comes back with "Apply & Submit"
    reject: [],          // [['CP','40@1111']]: ticks that never stick
    needs: {},           // {'40@1111': [['CL','Door']]}: a Save without them brings Thatcham's round; its "Apply & Submit" ticks them (playbook 07: an untick of them does not stick)
    offGone: false,      // true: Next takes the row of a part that is not ticked any more off the estimate (not known from the live page; false: the row stays)
    lostNa: 0,           // the first n times Next opens an estimate that is there already, the rows without a list price are gone (playbook 08); the next Next adds them again
    // paint popup, as noted from the live page (memory/step2-paint-popup-method.md): Submit -> "Unsaved values will be reset. Confirm to proceed?"
    // OK -> retrieval (what was typed but not saved is gone) -> the row reads "anything" + "Retrieval completed!" OK
    popOk: 200,          // the first OK box comes this late, ms
    popGet: 300,         // the retrieval takes this long after that OK, ms
    popNav: 0,           // > 0: that OK answers with a new page this many ms later instead (a guess, not seen live)
    popGap: null,        // set by the page: ms between the popup's Submit and the next thing the script did (a manual row or Save)
    noMan: false,        // true: the page never shows #pwm_man0 and manual rows added after the popup's Submit do not reach the server (TBD5045)
    slowNew: 0,          // > 0: the first details save with new manual rows is stored this many ms after it was sent (the script may have left the page by then)
    staleNew: 0,         // the first n details pages after a save with new manual rows do not show them yet
    twiceNew: 0,         // the first n details saves with new manual rows store them twice
    dropNew: 0,          // the first n details saves with new manual rows lose those rows
    dropCmt: 0, dropQty: 0, dropPaint: 0, dropMisc: 0,   // the first n details saves lose this
    dropPrice: 0,        // the first n details saves without a new row lose the prices
    okSave: false,       // true: Save shows an OK box first, the form goes when it is pressed, and the box stays up until the new page is there
    ...o,
  };
}
const money = (v) => Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const url = (fa, id, root = 'MTRestinterface') => `/claims/index.cfm?fusebox=${root}&fuseaction=${fa}&caseid=${id}`;

function selectionPage(c, id, apply) {
  const box = (nm, v, lab, on) => `<span><input type=checkbox name=${nm} value="${esc(v)}" ${on ? 'checked' : ''}> ${esc(lab)}</span><br>`;
  return `<html><body><form id=f method=post action="${esc(url('act_selection', id))}"><input type=hidden name=act id=act>
<table><tr><td onclick="MClk('save')">Save</td><td onclick="MClk('next')">Next &gt;&gt;</td></tr></table>
<h3>Parts</h3>${c.cat.map(([v, n, b]) => box('CP', v, `${n}${b ? ` [${b}]` : ''} (${v.split('@')[1]})`, c.CP.has(v))).join('')}
<h3>N</h3>${c.lab.map((l) => box('CL', l, l, c.CL.has(l))).join('')}<h3>R</h3>${c.lab.map((l) => box('CLR', l, l, c.CLR.has(l))).join('')}
<h3>Misc</h3>${c.misc.map((l) => box('CM', l, l, c.CM.has(l))).join('')}
${apply ? '<div><input type=button value="Apply &amp; Submit" onclick="MClk(\'apply\')"></div>' : ''}</form>
<script>function MClk(a){document.getElementById('act').value=a;document.getElementById('f').submit();}</script></body></html>`;
}
function buildRows(c) {   // Next: one row per ticked catalogue part, in group order; rows already there stay
  if (c.offGone) c.rows = c.rows.filter((r) => r.manual || c.CP.has(r.v));
  if (c.lostNa > 0 && c.rows.length) { c.lostNa--; c.rows = c.rows.filter((r) => r.manual || r.list); return; }
  for (const [v, n, b, p] of c.cat) if (c.CP.has(v) && !c.rows.some((r) => r.v === v)) c.rows.push({ v, g: +v.split('@')[0], name: n, bracket: b || '', list: p, price: p || '', qty: '1', cond: '', cmt: '', manual: false, part: v.split('@')[1] });
  c.rows = c.rows.map((r, i) => [r, i]).sort((a, b) => a[0].g - b[0].g || a[1] - b[1]).map((x) => x[0]);
}
const miscRows = (c) => [...(c.paint ? ['Paintwork Materials'] : []), ...c.CM];

// runs in the page
const CLIENT = `
function PG(){}
var oest={PGrp:new Proxy({},{get:function(t,k){return NOGROUP.indexOf(String(k))<0?'Group '+String(k):undefined;}})},DEL={};
var $=function(id){return document.getElementById(id);},one=function(q){return document.querySelector(q);};
function FormStoreUpdate(e){e.setAttribute('data-stored','1');}
function AddCmmt(t,i){var e=$('PCM'+i);if(e){e.value='';return e;}e=document.createElement('input');e.className='clsCmmt';e.id='PCM'+i;e.onblur=function(){FormStoreUpdate(e);};$('PTDS'+i).appendChild(e);return e;}
function PQty(i,q){if(+q===0){DEL[i]=1;one('[name=PPT'+i+']').closest('tr').style.display='none';}}
function PCloneRow(){gap();if(NOCLONE)return;var g=$('PADDGP').getAttribute('KEY'),n=+$('PROWCNT').value+1;$('PROWCNT').value=n;
  var tr=document.createElement('tr');tr.setAttribute('data-g',g);tr.setAttribute('data-new','1');
  tr.innerHTML='<td>'+n+'</td><td id="PTDS'+n+'"><input id="PDS'+n+'" name="PDS'+n+'"></td><td><input name="PBT'+n+'" value="1"></td><td></td><td><input name="PPT'+n+'"></td><td></td>';
  var at=[].slice.call(document.querySelectorAll('#rows tr')).find(function(x){return +x.getAttribute('data-g')>+g;});$('rows').insertBefore(tr,at||null);
  $('PDS'+n).value=$('PADDDS').value;one('[name=PPT'+n+']').value=$('PADDPT').value;}
function PWEdit(){setTimeout(function(){var d=document.createElement('div');d.id='pop';
  d.innerHTML='<select id=slePNTMAN><option value="1">Sikkens</option><option value="-1">Other</option></select><input id=sleMANCUSTOM style="display:none"><input type=checkbox id=slePNTCONSUM checked><input type=button value=Submit onclick="PWSubmitConfirm()">';document.body.appendChild(d);},150);}
var POPT=0,POPG=null;function gap(){if(POPT&&POPG===null)POPG=Date.now()-POPT;}
function okBox(ms,then){setTimeout(function(){var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){b.remove();if(then)then();};document.body.appendChild(b);},ms);}
function PWSubmitConfirm(){if($('slePNTMAN').value!=='-1')return;var v=$('sleMANCUSTOM').value;$('pop').remove();POPT=Date.now();
  okBox(POPOK,function(){if(POPNAV){setTimeout(function(){location.href=location.href+'&setpaint='+v;},POPNAV);return;}
    setTimeout(function(){document.querySelectorAll('#rows tr[data-new]').forEach(function(t){t.remove();$('PROWCNT').value=+$('PROWCNT').value-1;});
      gPWM[0].manCustom=v;if($('pwm_man0'))$('pwm_man0').textContent=v;okBox(0);},POPGET);});}
function DSave(){gap();if(NOMAN&&POPT)document.querySelectorAll('#rows tr[data-new]').forEach(function(t){t.remove();});var o={rows:[],misc:{},paint:gPWM[0].manCustom,popGap:POPG};
  document.querySelectorAll('#rows tr').forEach(function(tr){var p=tr.querySelector('input[name^=PPT]'),i=p.name.slice(3),cm=$('PCM'+i),nm=$('PDS'+i);
    o.rows.push({k:tr.getAttribute('data-k'),isNew:tr.hasAttribute('data-new'),g:tr.getAttribute('data-g'),del:!!DEL[i],name:nm?nm.value:null,qty:one('[name=PBT'+i+']').value,price:p.value,
      cond:(one('[name=PDC'+i+']')||{}).value||'',cmt:cm&&cm.getAttribute('data-stored')?cm.value:null});});
  document.querySelectorAll('input[name^=MMI]').forEach(function(m){o.misc[m.closest('tr').cells[1].innerText.trim()]=m.value;});
  $('data').value=JSON.stringify(o);if(!OKSAVE){$('f').submit();return;}
  var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){$('f').submit();};document.body.appendChild(b);}
setTimeout(function(){PRICES.forEach(function(p,k){var e=one('[name=PPT'+(k+1)+']');if(e)e.value=p;});},FILL);
if(LATEROWS)document.addEventListener('DOMContentLoaded',function(){var t=[].slice.call(document.querySelectorAll('#rows tr')),from=Math.ceil(t.length/2);t=t.slice(from);t.forEach(function(x){x.remove();});
  setTimeout(function(){t.forEach(function(x,k){$('rows').appendChild(x);x.querySelector('input[name^=PPT]').value=PRICES[from+k];});},LATEROWS);});`;

let rowIds = 0;   // every row keeps one number: a form posted late updates its own rows, not the ones that stand at their places by then
function detailsPage(c, id) {
  const q = (s) => JSON.stringify(String(s ?? ''));
  const rows = c.rows.map((r, k) => { const i = k + 1; r.id = r.id || ++rowIds; return `<tr data-g="${r.g}" data-k="${r.id}"><td>${i}</td><td id="PTDS${i}">${esc(r.name)}${r.bracket ? `<span> [${esc(r.bracket)}]</span>` : ''}${r.manual ? `<input name="PPN${i}" value="">` : ''}${r.cmt ? `<input class="clsCmmt" id="PCM${i}" value="${esc(r.cmt)}" onblur="FormStoreUpdate(this)">` : ''}</td>
<td><input name="PBT${i}" value="${esc(r.qty)}"></td><td>${r.list ? `${money(r.list)} F` : ''}</td><td><input name="PPT${i}" value=""></td><td><input name="PDC${i}" value="${esc(r.cond)}"></td></tr>`; }).join('\n');
  // argument 4 = name, 7 = part number (empty = manual row), 14 = bracket
  const pg = c.rows.map((r) => `PG(${['0', '1', '2', '3', r.name, '5', '6', r.manual ? '' : r.part, '8', '9', '10', '11', '12', '13', r.bracket].map(q).join(',')});`).join('\n');
  const misc = miscRows(c).map((m, k) => `<tr><td>&gt;</td><td>${esc(m)}</td><td><input name="MMI${k + 1}" value="${esc(c.mrow[m] || '')}"></td></tr>`).join('');
  return `<html><body><script>var gPWM=[{manCustom:${q(c.paint)}}],PRICES=${JSON.stringify(c.rows.map((r) => r.price))},FILL=${c.fill},POPOK=${c.popOk},POPGET=${c.popGet},POPNAV=${c.popNav},NOMAN=${!!c.noMan},OKSAVE=${!!c.okSave},LATEROWS=${c.lateRows},NOGROUP=${JSON.stringify(c.noGroup)},NOCLONE=${!!c.noClone};${CLIENT}
${pg}</script><form id=f method=post action="${esc(url('act_details', id))}"><input type=hidden name=data id=data></form>
<table><tr><td onclick="DSave()">Save</td></tr></table>${c.noMan ? '' : `<span id=pwm_man0>${esc(c.paint)}</span>`}
<input id=PADDGP><input id=PADDDS><input id=PADDPT><input type=hidden id=PROWCNT name=PROWCNT value="${c.rows.length}">
<table><tbody id=rows>${rows}</tbody></table><input type=hidden name=MROWCNT value="${miscRows(c).length}"><table>${misc}</table></body></html>`;
}
function saveDetails(c, d) {
  if (d.popGap !== null && d.popGap !== undefined) c.popGap = d.popGap;
  const out = [], hasNew = d.rows.some((r) => r.isNew), lose = c.dropNew > 0 && hasNew;
  if (lose) c.dropNew--;
  for (const r of d.rows) {
    if (lose && r.isNew) continue;
    if (r.del) continue;
    if (r.isNew) { const k = c.newRow === 'kept'; out.push({ g: +r.g, name: r.name, bracket: '', list: null, price: r.price, qty: r.qty, cond: k ? r.cond : '', cmt: k ? (r.cmt || '') : '', manual: true, part: '', fresh: true }); continue; }
    const o = { ...c.rows.find((x) => x.id === +r.k), cond: r.cond };
    if (hasNew || !(c.dropPrice > 0)) o.price = r.price;
    if (!(c.dropQty > 0)) o.qty = r.qty;
    if (r.cmt !== null && !(c.dropCmt > 0)) o.cmt = r.cmt;
    out.push(o);
  }
  const sent = new Set(d.rows.filter((r) => !r.isNew).map((r) => +r.k));
  out.push(...c.rows.filter((r) => !sent.has(r.id)));   // a row this form never showed (another save made it) stays: rows sent twice show as double rows
  const from = out.findIndex((r) => r.fresh);
  if (c.shift && from >= 0) { const p = out.map((r) => r.price); for (let i = out.length - 1; i > from; i--) if (!out[i].fresh) out[i].price = p[i - 1]; }
  out.forEach((r) => delete r.fresh);
  c.rows = out; if (!(c.dropMisc > 0)) c.mrow = { ...c.mrow, ...d.misc }; if (!(c.dropPaint > 0)) c.paint = d.paint;
  c.dropCmt--; c.dropQty--; c.dropPaint--; c.dropMisc--; if (!hasNew) c.dropPrice--;
}

export function step2Routes(cases) {
  const at = (fa, handle) => ({ match: (u) => fuse(u) === fa, handle: async (rq) => { const id = rq.url.searchParams.get('caseid'), c = cases[id]; await sleep((/^act_/.test(fa) && c.latSave) || c.lat); return handle(c, id, rq); } });
  return [
    at('dsp_selection', (c, id) => selectionPage(c, id, false)),
    at('act_selection', (c, id, { body }) => {
      const f = new URLSearchParams(body.toString()), act = f.get('act');
      const t = Object.fromEntries(['CP', 'CL', 'CLR', 'CM'].map((k) => [k, new Set(f.getAll(k))]));
      c.forms.push({ act, ...Object.fromEntries(Object.entries(t).map(([k, v]) => [k, [...v]])) });
      for (const l of [...t.CL]) if (t.CLR.has(l)) (c.CL.has(l) ? t.CLR : t.CL).delete(l);   // one of the two per label: the older tick stays
      for (const [k, v] of c.reject) t[k].delete(v);
      if (act === 'save') {
        c.saves.sel++; const need = [...t.CP].flatMap((v) => c.needs[v] || []).filter(([k, v]) => !t[k].has(v));
        for (const [k, v] of need) t[k].add(v);
        if (c.thatcham && (need.length || [...t.CP].some((v) => !c.CP.has(v)))) return selectionPage({ ...c, ...t }, id, true);
      }
      Object.assign(c, t);
      if (act === 'next') { buildRows(c); return { location: url('dsp_details', id) }; }
      return selectionPage(c, id, false);
    }),
    at('dsp_details', (c, id, { url: u }) => { const v = u.searchParams.get('setpaint'); if (v) c.paint = v; if (c.newSaved && c.staleNew > 0) { c.staleNew--; return detailsPage({ ...c, rows: c.rows.filter((r) => !r.manual) }, id); } return detailsPage(c, id); }),
    at('act_details', async (c, id, { body }) => { c.saves.det++; const d = JSON.parse(new URLSearchParams(body.toString()).get('data')), isNew = d.rows.some((r) => r.isNew); c.posted.push(d);
      if (c.slowNew && isNew) { const ms = c.slowNew; c.slowNew = 0; await sleep(ms); }
      if (c.twiceNew > 0 && isNew) { c.twiceNew--; d.rows = d.rows.flatMap((r) => (r.isNew ? [r, { ...r }] : [r])); }
      saveDetails(c, d); if (isNew) c.newSaved = true; return { location: url('dsp_details', id) }; }),
    at('dsp_clmheader', (c) => `<html><body>Adj Rpt RM ${money(c.rows.reduce((a, r) => a + (+r.price || 0) * (+r.qty || 1), 0))}</body></html>`),
  ];
}
