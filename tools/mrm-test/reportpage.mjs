// Fake Merimen Adjuster Report page (dsp_estmain) for reportpar.mjs. Only the boxes the tests look at are here; every other box the
// script types into is missing, which the script's helpers (T, SV, radio...) skip with 0, as on a template that lacks it.
// Names come from reportpar.mjs. GUESSES about the live page (the b19 log shows only the symptom "ddlbLossDesc=sel" after a refused save):
//   - the page's own script is ready `init` ms after load: it then fills the Manager / Adjuster lists and clears the text boxes
//     (so a name typed before that is lost);
//   - ddlbCollType gets its list `collLate` ms after ddlbDAMTYPE changes; ddlbLossDesc gets its list `lossLate` ms after ddlbCollType
//     changes (an empty list before that: nothing to select); a City list comes `cityLate` ms after its State changes;
//     `keep` = a report filled before: every City list already holds its cities and stays until the refill, which drops the pick (guess);
//   - choosing a City empties the postcode of that address (playbook 04: "a city change clears the postcode");
//   - `colour` = the colour the page already holds (picked by a person or an earlier save);
//   - `people` = Merimen refuses a save with no Manager or Adjuster and shows the empty one red; `noLists` = the two lists never fill;
//     `broken` = Merimen answers with an error page instead of the form;
//   - AddLD copies the chosen loss description into mleLossDesc after 250 ms;
//   - SaveReport(1) asks the server: no loss description = refused "Circumstances of Accident/Loss should be specified." (b19 text);
//     `bounce` = the first n saves are refused with an OK message, Merimen empties `clear` (sleODO, which is red: a save that does not
//     stick, and the red box the script fills again; a radio name = none of them is chosen any more); otherwise the page moves to dsp_selection.
import { fuse, sleep } from './fake.mjs';

export function newRepCase(o = {}) {
  return { init: 400, collLate: 300, lossLate: 300, cityLate: 300, bounce: 0, bounced: 0, clear: ['sleODO'], posts: [], saved: null, saves: 0, lat: 100, ...o };
}
const STATES = { Selangor: ['Shah Alam', 'Klang'], Johor: ['Johor Bahru', 'Muar'] };
const PAIRS = [['ddlbIState', 'ddlbICity', 'sleIPostCode'], ['ddlbDState', 'ddlbDCity', 'sleDPostCode'], ['ddlbCLMState', 'ddlbCLMCity', 'sleCLMPostCode'], ['ddlbCMDState', 'ddlbCMDCity', 'sleCMDPostCode'], ['ddlbLossState', 'ddlbLOSSCITY', 'sleAPcode']];
const TEXTS = [...PAIRS.map((p) => p[2]), 'sleFILENO', 'sleASGMT', 'sleINSPECT', 'sleNUM_REPDAYS', 'sleRESERVE', 'slePoliceRef', 'slePOLICERPTDT', 'vaCDPOLICESTATION', 'sleAccPlace', 'sleInm', 'sleIID1', 'sleODO', 'sleENGNO'];
const url = (fa, id) => `/claims/index.cfm?fusebox=MTRadjuster&fuseaction=${fa}&caseid=${id}`;
const RED = 'style="background:rgb(255,153,153)"';

function page(c, id) {
  const sel = (n, red) => `<select name=${n} ${red ? RED : ''}><option value="">`;   // options are added by the script below
  return `<html><body><form id=f>
${TEXTS.map((n) => `<input type=text name=${n} value="" ${n === 'sleODO' ? RED : ''}>`).join('\n')}
<input type=radio name=rdInsuredGstReg value=1>Yes<input type=radio name=rdInsuredGstReg value=0>No
<textarea name=mleINSPECTAT></textarea><textarea name=mleLossDesc></textarea><input type=button name=AddLD value=Add>
${['ddlbMGRNAME', 'ddlbADJNAME'].map((n) => sel(n, c.people)).join('</select>\n')}</select>
${['ddlbFault', 'ddlbDAMTYPE', 'ddlbCollType', 'ddlbLocClaim', 'ddlbCOLORID'].map((n) => sel(n)).join('</select>\n')}</select>
${sel('ddlbLossDesc', true)}</select>
${PAIRS.map(([s, t]) => sel(s, true) + '</select>' + sel(t, true) + '</select>').join('\n')}
</form>
<script>
var C=${JSON.stringify({ ...c, posts: undefined })},STATES=${JSON.stringify(STATES)},PAIRS=${JSON.stringify(PAIRS)},Q=function(n){return document.querySelector('[name='+n+']');};
function opts(n,list){var s=Q(n);s.innerHTML='<option value=""></option>'+list.map(function(x){return '<option value="'+x+'">'+x+'</option>';}).join('');}
opts('ddlbFault',['Third Party','Insured']);opts('ddlbDAMTYPE',['Collision','Others']);opts('ddlbLocClaim',['City Road','Highway']);opts('ddlbCOLORID',['Blue','Silver','White']);Q('ddlbCOLORID').value=C.colour||'';
PAIRS.forEach(function(p){opts(p[0],Object.keys(STATES));opts(p[1],C.keep?[].concat.apply([],Object.keys(STATES).map(function(k){return STATES[k];})):[]);
  Q(p[0]).addEventListener('change',function(){var st=Q(p[0]).value;if(!C.keep)opts(p[1],[]);setTimeout(function(){opts(p[1],STATES[st]||[]);},C.cityLate);});
  Q(p[1]).addEventListener('change',function(){Q(p[2]).value='';});});
opts('ddlbCollType',[]);opts('ddlbLossDesc',[]);
Q('ddlbDAMTYPE').addEventListener('change',function(){opts('ddlbCollType',[]);opts('ddlbLossDesc',[]);setTimeout(function(){opts('ddlbCollType',['Private','Commercial']);},C.collLate);});
Q('ddlbCollType').addEventListener('change',function(){opts('ddlbLossDesc',[]);setTimeout(function(){opts('ddlbLossDesc',['Hit from rear','Hit from side']);},C.lossLate);});
Q('AddLD').addEventListener('click',function(){setTimeout(function(){var s=Q('ddlbLossDesc');if(s.value)Q('mleLossDesc').value=s.value;},250);});
setTimeout(function(){if(!C.noLists){opts('ddlbMGRNAME',['Other Manager','VINCENT KANG']);opts('ddlbADJNAME',['Other Adjuster','Terrence Chia']);}
  document.querySelectorAll('input[type=text],textarea').forEach(function(e){e.value='';});},C.init);
function show(msg){var d=document.createElement('div');d.id='dlg';d.innerHTML='<table><tr><td>'+msg+'</td></tr><tr><td><input type=button value="OK"></td></tr></table>';document.body.appendChild(d);
  d.querySelector('input').onclick=function(){d.remove();};}
function SaveReport(n){var p=new URLSearchParams();document.querySelectorAll('input[type=text],textarea,select,input[type=radio]:checked').forEach(function(e){p.append(e.name,e.value);});
  fetch('${url('act_report', id)}',{method:'POST',headers:{'content-type':'application/x-www-form-urlencoded'},body:p.toString()}).then(function(r){return r.json();}).then(function(j){
    if(j.ok){location.href='${url('dsp_selection', id)}';return;}(j.clear||[]).forEach(function(x){document.getElementsByName(x).forEach(function(e){if(e.type==='radio')e.checked=false;else e.value='';});});show(j.msg);});}
</script></body></html>`;
}

export function repRoutes(cases) {
  const get = (u) => cases[u.searchParams.get('caseid')];
  return [
    { match: (u) => fuse(u) === 'dsp_estmain' && get(u), handle: ({ url: u }) => get(u).broken ? '<html><body>An error occurred while processing your request.</body></html>' : page(get(u), u.searchParams.get('caseid')) },
    { match: (u) => fuse(u) === 'dsp_selection' && get(u), handle: () => '<html><body>Select Parts</body></html>' },
    { match: (u, m) => fuse(u) === 'act_report' && m === 'POST' && get(u), handle: async ({ url: u, body }) => {
      const c = get(u), q = Object.fromEntries(new URLSearchParams(body.toString())); await sleep(c.lat);
      let j;
      if (c.people && !(q.ddlbMGRNAME && q.ddlbADJNAME)) j = { ok: 0, msg: 'Manager and Adjuster should be specified.', clear: [] };
      else if (!q.ddlbLossDesc) j = { ok: 0, msg: 'Circumstances of Accident/Loss should be specified.', clear: [] };
      else if (c.bounced < c.bounce) { c.bounced++; j = { ok: 0, msg: 'Save failed, a box was emptied.', clear: c.clear }; }
      else { c.saved = q; c.saves++; j = { ok: 1 }; }
      c.posts.push({ ok: j.ok, ...q }); return { json: j };
    } },
  ];
}
