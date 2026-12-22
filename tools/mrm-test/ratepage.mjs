// Fake Merimen estimate-details page (dsp_details, MTRestinterface) with the discount and labour-rate boxes, for disclabourpar.mjs.
// Element names come from disclabourpar.mjs: PARTDISCPC, SPCDISCPC, tab text "Labour", LRPRATE / LMTRATE / LPNRATE / LPARATE (only
// visible after the Labour tab is clicked), a "Save" text, "Std Betterment [x yr(s) - n%]" in the body.
// SEEN in the live run of b20 (2026-12-22): a NEW case has nothing stored, its six boxes stay empty; after Save no OK box comes. That a new
// page comes instead is taken from the other writers of this page (saveDetails in waitready.mjs).
// GUESS about the live page (taken from the comment in disclabourpar.mjs, review 2026-12-05): the boxes exist at load but the page's own
// script writes the stored values into them `fill` ms later, over anything typed before. A save answers after `lat` ms: answer 'page' = a new
// page, 'ok' = an OK box on the same page. `price` = the case has a part row (PPT1): its price is filled by the same script at the same time, and
// Save posts the whole form, so a save made before that posts an empty price.
import { fuse, sleep } from './fake.mjs';

export function newRateCase(o = {}) {
  return {
    vals: { PARTDISCPC: '0', SPCDISCPC: '0', LRPRATE: '45', LMTRATE: '45', LPNRATE: '45', LPARATE: '45' },   // what Merimen holds
    saves: 0, posts: [], loads: 0, fill: 800, lat: 80, answer: 'page', price: '',
    drop: 0,               // the first n saves are answered but not stored
    betterment: '5.0 yr(s) - 30%',
    ...o,
  };
}
const NAMES = ['PARTDISCPC', 'SPCDISCPC', 'LRPRATE', 'LMTRATE', 'LPNRATE', 'LPARATE'];
const url = (fa, id) => `/claims/index.cfm?fusebox=MTRestinterface&fuseaction=${fa}&caseid=${id}`;

function page(c, id) {
  return `<html><body><div>Std Betterment [${c.betterment}]</div>
<div>Part Disc % <input type=text name=PARTDISCPC value=""> Spc Disc % <input type=text name=SPCDISCPC value=""></div>
<table><tr><td onclick="document.getElementById('lab').style.display='block'">Labour</td><td onclick="DSave()">Save</td></tr></table>
${c.price ? '<div>Door <input type=text name=PPT1 value=""></div>' : ''}
<div id=lab style="display:none">${NAMES.slice(2).map((n) => `<input type=text name=${n} value="">`).join(' ')}</div>
<script>
var VALS=${JSON.stringify(c.price ? { ...c.vals, PPT1: c.price } : c.vals)};
setTimeout(function(){for(var k in VALS){document.querySelector('[name='+k+']').value=VALS[k];}},${c.fill});
function DSave(){var p=new URLSearchParams();${JSON.stringify(NAMES)}.forEach(function(n){p.append(n,document.querySelector('[name='+n+']').value);});
  var pr=document.querySelector('[name=PPT1]');if(pr)p.append('PPT1',pr.value);
  if(${JSON.stringify(c.answer)}==='page'){var f=document.createElement('form');f.method='POST';f.action='${url('act_save', id)}';p.forEach(function(v,k){var h=document.createElement('input');h.type='hidden';h.name=k;h.value=v;f.appendChild(h);});
    document.body.appendChild(f);f.submit();return;}
  fetch('${url('act_save', id)}',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:p.toString()}).then(function(){
    var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){b.remove();};document.body.appendChild(b);});}
</script></body></html>`;
}

export function rateRoutes(cases) {
  const get = (u) => cases[u.searchParams.get('caseid')];
  return [
    { match: (u) => fuse(u) === 'dsp_details' && get(u), handle: ({ url: u }) => { const c = get(u); c.loads++; return page(c, u.searchParams.get('caseid')); } },
    { match: (u, m) => fuse(u) === 'act_save' && m === 'POST' && get(u), handle: async ({ url: u, body }) => {
      const c = get(u), q = Object.fromEntries(new URLSearchParams(body.toString())); await sleep(c.lat);
      c.posts.push(q); c.saves++;
      if (c.saves > c.drop) c.vals = { ...c.vals, ...q };
      return c.answer === 'page' ? { location: url('dsp_details', u.searchParams.get('caseid')) } : { json: { ok: 1 } };
    } },
  ];
}
