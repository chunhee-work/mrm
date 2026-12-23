// Fake Merimen estimate page, Narratives tab (dsp_estmain), for narrpar.mjs.
// Element names come from narrpar.mjs: tab = [onclick*="mseClick"] with text "Narratives", cbxNarr (checkbox, value = slot),
// mlePara<slot> (textarea), AWTitle<slot> on every slot (playbook 05; only 530 and 550 get another title), SaveReport(1).
// SEEN in the live run of b20 (2026-12-22): our own titles never stood in every slot's title box, and after SaveReport(1) no OK box came. That
// every slot has a preset title of its own (530: MARKET VALUE; the other texts below are examples) and that the page moves on to dsp_selection
// is taken from that and from reportpar.mjs (same call, same site).
// GUESSES about the live page (not seen by me; they stand for "the page's own script fills the form late"):
//   - the tab does nothing before the page's script is ready (`tabInit` ms after load);
//   - after the tab opens, each slot's checkbox + textarea is drawn one by one, `gap` ms apart (the page script, not the script
//     under test, draws them), and a paragraph drawn late shows the STORED text. Today's script skips a slot whose textarea is
//     not there yet (`if(para)`), so a save made too early posts a half-filled form: this fake records exactly what is posted.
//   - a save answers after `lat` ms: answer 'page' = the page moves on (live), 'ok' = an OK box on the same page (how a refusal shows), 'none' = nothing shows;
//   - an empty slot shows its template text ("... xxx ...", memory notes) until something is stored; `upper` = Merimen stores the text in capitals;
//   - the report's own fields are in the same form (SaveReport posts all of them); its Manager and Adjuster lists are filled `people` ms after load
//     with the saved names (null = never), as on the report page.
import { fuse, sleep } from './fake.mjs';

export const SLOTS = [500, 510, 520, 530, 540, 550];
export const PRESET = { 500: 'ACCIDENT', 510: 'INSPECTION', 520: 'PARTS', 530: 'MARKET VALUE', 540: 'BETTERMENT', 550: 'SETTLEMENT' };
export function newNarrCase(o = {}) {
  return {
    stored: {}, checked: new Set(), titles: {},   // what Merimen holds
    saves: 0, posts: [], loads: 0,                // posts: every form a SaveReport sent, as {checked:[...], para:{slot:text}, title:{...}}
    tabInit: 500, gap: 250, lat: 80, answer: 'page',
    late: 0,                                      // ms from a slot's box to its text
    drop: 0,                                      // the first n saves are answered "saved" but not stored (a save that does not stick)
    tickOnly: 0,                                  // the first n saves keep the ticks and lose the texts and titles
    upper: false, people: 300,
    ...o,
  };
}
const url = (fa, id) => `/claims/index.cfm?fusebox=MTRadjuster&fuseaction=${fa}&caseid=${id}`;

function page(c, id) {
  return `<html><body><div><span onclick="mseClick('narr')">Narratives</span> <span onclick="mseClick('other')">Other tab</span></div>
<select name=ddlbMGRNAME><option value=""></option></select><select name=ddlbADJNAME><option value=""></option></select>
<div id=panel style="display:none"></div>
<script>
if(${c.people !== null})setTimeout(function(){document.querySelectorAll('select').forEach(function(s,i){s.innerHTML='<option value=""></option><option value="90'+i+'" selected>A name</option>';});},${c.people});
var STORED=${JSON.stringify(c.stored)},CHK=${JSON.stringify([...c.checked])},TIT=${JSON.stringify({ ...PRESET, ...c.titles })},ANSWER=${JSON.stringify(c.answer)},SLOTS=${JSON.stringify(SLOTS)},INIT=false,SHOWN=false;
setTimeout(function(){INIT=true;},${c.tabInit});
function mseClick(w){if(!INIT||w!=='narr'||SHOWN)return;SHOWN=true;document.getElementById('panel').style.display='block';
  SLOTS.forEach(function(s,i){setTimeout(function(){draw(s);},${c.gap}*(i+1));});}
function draw(s){var d=document.createElement('div');
  d.innerHTML='<input type=checkbox name=cbxNarr value="'+s+'"'+(CHK.indexOf(String(s))>=0?' checked':'')+'> <textarea name=mlePara'+s+'></textarea>'+
    '<input type=text name=AWTitle'+s+' value="">';
  document.getElementById('panel').appendChild(d);var t=STORED[s]||'Template text of slot '+s+': xxx ...',a=d.querySelector('textarea');if(${c.late})setTimeout(function(){if(!a.value)a.value=t;},${c.late});else a.value=t;d.querySelector('[name=AWTitle'+s+']').value=TIT[s];}
function SaveReport(n){var p=new URLSearchParams();
  document.querySelectorAll('input[name=cbxNarr]').forEach(function(e){if(e.checked)p.append('cbxNarr',e.value);});
  document.querySelectorAll('textarea,input[name^=AWTitle],select').forEach(function(e){p.append(e.name,e.value);});
  if(ANSWER==='page'){var f=document.createElement('form');f.method='POST';f.action='${url('act_save', id)}';p.forEach(function(v,k){var h=document.createElement('input');h.type='hidden';h.name=k;h.value=v;f.appendChild(h);});
    document.body.appendChild(f);f.submit();return;}
  fetch('${url('act_save', id)}',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:p.toString()}).then(function(){if(ANSWER==='none')return;
    var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){b.remove();};document.body.appendChild(b);});}
</script></body></html>`;
}

export function narrRoutes(cases) {
  const get = (u) => cases[u.searchParams.get('caseid')];
  return [
    { match: (u) => fuse(u) === 'dsp_estmain' && get(u), handle: ({ url: u }) => { const c = get(u); c.loads++; return page(c, u.searchParams.get('caseid')); } },
    { match: (u, m) => fuse(u) === 'act_save' && m === 'POST' && get(u), handle: async ({ url: u, body }) => {
      const c = get(u), q = new URLSearchParams(body.toString()); await sleep(c.lat);
      const post = { checked: q.getAll('cbxNarr'), para: {}, title: {}, who: [q.get('ddlbMGRNAME'), q.get('ddlbADJNAME')] };
      for (const [k, v] of q) { if (k.startsWith('mlePara')) post.para[k.slice(7)] = v; else if (k.startsWith('AWTitle')) post.title[k.slice(7)] = v; }
      c.posts.push(post); c.saves++;
      if (c.saves > c.drop) {
        c.checked = new Set(post.checked);
        if (c.saves > c.tickOnly) { Object.assign(c.stored, c.upper ? Object.fromEntries(Object.entries(post.para).map(([k, v]) => [k, v.toUpperCase()])) : post.para); Object.assign(c.titles, post.title); }
      }
      return c.answer === 'page' ? { location: url('dsp_selection', u.searchParams.get('caseid')) } : { json: { ok: 1 } };
    } },
    { match: (u) => fuse(u) === 'dsp_selection' && get(u), handle: () => '<html><body>Parts selection</body></html>' },
  ];
}
