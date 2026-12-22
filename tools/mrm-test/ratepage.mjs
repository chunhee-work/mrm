// Fake Merimen estimate-details page (dsp_details, MTRestinterface) with the discount and labour-rate boxes, for disclabourpar.mjs.
// Element names come from disclabourpar.mjs: PARTDISCPC, SPCDISCPC, tab text "Labour", LRPRATE / LMTRATE / LPNRATE / LPARATE (only
// visible after the Labour tab is clicked), a "Save" text, an OK button after a save, "Std Betterment [x yr(s) - n%]" in the body.
// GUESS about the live page (taken from the comment in disclabourpar.mjs, review 2026-12-05): the boxes exist at load but the page's own
// script writes the stored values into them `fill` ms later, over anything typed before. A save answers after `lat` ms, then shows OK.
import { fuse, sleep } from './fake.mjs';

export function newRateCase(o = {}) {
  return {
    vals: { PARTDISCPC: '0', SPCDISCPC: '0', LRPRATE: '45', LMTRATE: '45', LPNRATE: '45', LPARATE: '45' },   // what Merimen holds
    saves: 0, posts: [], loads: 0, fill: 800, lat: 80,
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
<div id=lab style="display:none">${NAMES.slice(2).map((n) => `<input type=text name=${n} value="">`).join(' ')}</div>
<script>
var VALS=${JSON.stringify(c.vals)};
setTimeout(function(){for(var k in VALS){document.querySelector('[name='+k+']').value=VALS[k];}},${c.fill});
function DSave(){var p=new URLSearchParams();${JSON.stringify(NAMES)}.forEach(function(n){p.append(n,document.querySelector('[name='+n+']').value);});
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
      return { json: { ok: 1 } };
    } },
  ];
}
