// Fake Merimen pages for creating a claim (createpar2_sinar.mjs): the form (dsp_clmreg) with its workshop popup, the answer to Next
// (act_clmreg), the Manager / Adjuster page (dsp_adjclmref) and the case header (dsp_clmheader). One scenario per session: the script
// adds the session text to its first URL, every link and form of a scenario carries it on (`sid`).
// Element names and page functions are the ones the script uses. SEEN on the live form (screenshots creg_<PLATE>.png, 7 s after Next):
//   - "must have Handling Insurer indicated" and two more hints are FIXED texts, there before anything is typed: not an answer;
//   - Next stands at the top and at the bottom; after it "Contacting ZURICH for policy enquiries, please wait ..." can come, then a box
//     "Policy not found!" with OK (memory notes), and only then the form goes out;
//   - an empty Branch or Model: the form stays, the cursor stands in that field;
//   - no Damage Type, Loss Description or vehicle class row (`dam`, `vehClass` add them); the claimant's insurer and policy number are
//     greyed out until TPOWN is ticked.
// GUESSES about the live page:
//   - the branch / damage type / model lists are asked from the server when the field above changes; a new list empties the choice;
//   - an empty required field gives an alert; the box after Next sends the form by itself when the enquiry is over;
//   - the popup's search answers in place (`reload` = as a new page); a click on a row fills the form through the opener and closes it;
//   - a refusal by Merimen comes back as the form with the text on top; the case exists as soon as the POST has arrived, so a browser
//     that stops waiting undoes nothing; calling SubmitEntry() twice sends the form twice.
import { esc, fuse, sleep } from './fake.mjs';

const INS = [['10', 'ZURICH'], ['20', 'LONPAC'], ['64', 'TOKIO MARINE']], MAN = [['31', 'PERODUA'], ['32', 'PROTON']];
const LISTS = {
  ddlbINSCOID: { 10: [['1001', 'KUALA LUMPUR'], ['1002', 'HQ']], 20: [['2001', 'HQ']], 64: [['6401', 'HQ']] },
  ddlbDAMTYPE: { TP: [['C', 'Collision'], ['F', 'Flood']] },
  ddlbModel: { 31: [['M1', 'Myvi 1.5'], ['M2', 'Axia 1.0']], 32: [['P1', 'Saga 1.3']] },
};
export function newForm(o = {}) {
  return {
    lat: 60,                    // server time of a page, ms
    login: false,               // the register page answers with the login form (the session is gone)
    noForm: false,              // the register page answers with an error page
    popLogin: false,            // the workshop popup answers with the login form
    searchBad: '', bads: 9,     // the first `bads` Searches of the popup fail: '500' (its request gets that status) | 'page' (an error page, needs `reload`) | 'login' (the login form, needs `reload`)
    slow: {},                   // {key: ms}: the list asked with this key (insurer, make, text typed in the workshop search) comes this much later
    broken: false,              // the Manager page breaks every look-up in it: the script fails AFTER the form went out
    init: 0,                    // >0: the insurer list is put in by the page's own script this long after load
    branch: 300, model: 300,    // server time of the list that depends on the insurer / on the make
    dam: 0,                     // >0: the Damage Type and Loss Description rows exist and the damage list takes this long
    damWs: 0,                   // >0: choosing the workshop asks the damage list again, which comes this much later (playbook 02: the choice is gone then)
    twice: 0,                   // >0: the BRANCH list comes a second time this long after the first (the choice made in between is gone)
    vehClass: false, branches: null,   // branches: another branch list
    nextTag: 'a',               // 'input': Next is a real button
    noPopup: false, pop: 200, search: 300, reload: false, wsFill: 200,
    first: [['88888', 'A1 MOTOR']],    // rows of the popup before a search
    rows: [['29709', 'BENGKEL KERETA SINAR GEMILANG'], ['72619', 'EXTREME AUTO CAR CARE SDN BHD'], ['70382', 'LEE KEAN HIN MOTOR'], ['22209', 'VP AIRBRESH']],
    lose: false,                // the page drops the chosen workshop when the make is chosen
    enquiry: 0,                 // how long "Contacting ZURICH ..." stays after Next
    block: 0,                   // Next asks the server with a request that holds the whole page for this long, then sends the form
    okBefore: '', okStays: false,      // a box with OK before the form goes out; okStays: it stays on the screen after the press
    okThen: '', okGap: 400,     // a second message after that OK, in the SAME box (the same button, hidden in between for okGap ms; 0 = never hidden)
    okBusy: '',                 // after that OK the box says this (its OK stays) while the form is sent only 1.5 s later
    mute: false,                // Next does nothing at all: the form is never sent
    answer: 'ok',               // 'ok' | 'msg' (refused) | 'dup' | '500' | 'okAfter' (an OK page before the Manager page) | 'between' (a page that moves on by itself after `between` ms) | 'none' (the case is made, no page comes back)
    between: 2500,
    msg: 'Policy number is invalid.', next: 300, confirm: 300, onPost: null,
    names: 300, save: 300, idIn: 'url',   // 'body': the case number stands in a link only
    id: 7000000, loads: [], posts: [], confirms: [], saves: [], made: [],
    ...o,
  };
}
const at = (fa, sid, more = '') => `/claims/index.cfm?fusebox=MTRclaim&fuseaction=${fa}&sid=${sid}${more}`;
const options = (l) => `<option value=""></option>${l.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('')}`;
const sel = (n, l = [], more = '') => `<select name=${n} ${more}>${options(l)}</select>`;
const txt = (n, more = '') => `<input type=text name=${n} ${more}>`;
const rad = (n, vals, on) => vals.map((v) => `<input type=radio name=${n} value=${v} ${v === on ? 'checked' : ''}>${v}`).join(' ');
const row = (label, ...c) => `<tr><td>${label}</td><td>${c.join(' ')}</td></tr>`;

// runs in the page (no backslash, backtick or dollar-brace in here)
const CLIENT = `
var busy=0,Q=function(n){return document.querySelector('[name='+n+']');};
function opts(n,l){var s=Q(n);if(s)s.innerHTML='<option value=""></option>'+l.map(function(x){return '<option value="'+x[0]+'">'+x[1]+'</option>';}).join('');}
function ask(list,key,ms){return fetch(C.list+'&list='+list+'&key='+encodeURIComponent(key)+'&ms='+ms).then(function(r){return r.json();});}
function chain(n,key,ms){ask(n,key,ms).then(function(l){opts(n,l);if(C.twice&&n==='ddlbINSCOID')setTimeout(function(){opts(n,l);},C.twice);});}
function rep(id,t){Q('ddlbREPCOID').value=id;Q('ddlbREPCOIDTEXT').value=t;}
function setWs(id,t){setTimeout(function(){rep(id,t);if(C.damWs)chain('ddlbDAMTYPE',Q('ddlbCLAIMTYPE').value,C.damWs);},C.wsFill);}
function ws(){if(!C.noPopup)window.open(C.popup,'_blank','width=500,height=400');}
function own(on){Q('ddlb3INSCOID').disabled=!on;Q('sleTPPOLNO').disabled=!on;}
function box(t,ok){var d=document.createElement('div');d.innerHTML='<b>Note</b><div></div>';d.lastChild.textContent=t;
  if(ok){var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){if(!C.okStays)d.remove();ok();};d.appendChild(b);}
  document.body.appendChild(d);return d;}
function sameBox(t,ok){var d=document.getElementById('mb');
  if(!d){d=document.createElement('div');d.id='mb';d.innerHTML='<b>Note</b><div></div><input type=button value=OK>';document.body.appendChild(d);}
  d.children[1].textContent=t;d.style.display='';d.lastChild.onclick=function(){d.style.display='none';ok();};}
function send(){document.getElementById('f').submit();}
function SubmitEntry(){if(busy||C.mute)return;
  var bad=[].slice.call(document.querySelectorAll('[chkrequired]')).find(function(e){return !e.disabled&&!e.value;});
  if(bad){bad.focus();alert(bad.getAttribute('chkrequired')+' is required.');return;}
  if(C.block){var x=new XMLHttpRequest();x.open('GET',C.list+'&list=enquiry&key=&ms='+C.block,false);x.send();}
  var go=function(){if(C.okBusy)sameBox(C.okBefore,function(){setTimeout(send,1500);sameBox(C.okBusy,send);});
    else if(C.okThen)sameBox(C.okBefore,function(){var next=function(){sameBox(C.okThen,send);};if(C.okGap)setTimeout(next,C.okGap);else next();});else if(C.okBefore)box(C.okBefore,send);else send();};
  if(!C.enquiry){go();return;}
  busy=1;var d=box('Contacting ZURICH for policy enquiries, please wait for a moment...');
  ask('enquiry','',C.enquiry).then(function(){busy=0;d.remove();go();});}
if(C.init)setTimeout(function(){opts('ddlbInsurer',C.ins);},C.init);`;

function formPage(q, sid, err) {
  const C = { ...q, loads: 0, posts: 0, confirms: 0, saves: 0, made: 0, ins: INS, list: at('ajx_list', sid), popup: at('dsp_workshop', sid) };
  const next = q.nextTag === 'input' ? '<input type=button value="Next (Enter Details) &gt;&gt;" onclick="SubmitEntry()">'
    : '<a href="#" onclick="SubmitEntry();return false;">Next (Enter Details) &gt;&gt;</a>';
  return `<html><body>${err ? `<div>${esc(q.msg)}</div>` : ''}
<div>Message From PIAM KFK Committees: all TP claims created <font color=red>must have Handling Insurer indicated</font></div>
<div>Note: Insurance Company cannot be changed, please fill it in carefully</div><span>Cannot change after notification! Click here for why</span>
<div>${next}</div><form id=f method=post action="${esc(at('act_clmreg', sid))}"><input type=hidden name=sleCURINSCOID><table>
${row('Insurance Company', sel('ddlbInsurer', q.init ? [] : INS, 'chkrequired="Insurance Company" onchange="chain(\'ddlbINSCOID\',this.value,C.branch)"'))}
${row('Branch', sel('ddlbINSCOID', [], 'chkrequired="Branch"'))}
${row('Claim Type', sel('ddlbCLAIMTYPE', [['OD', 'Own Damage'], ['TP', 'Third Party Vehicle Damage (TP)']], 'onchange="if(C.dam)chain(\'ddlbDAMTYPE\',this.value,C.dam)"'))}
${q.dam ? row('Damage Type', sel('ddlbDAMTYPE')) + row('Loss Description', '<textarea name=mleLossDesc></textarea>') : ''}
${q.vehClass ? row('Insured Vehicle Class', sel('ddlbVEHCLASS', [['1', 'Private'], ['2', 'Private/Company'], ['3', 'Commercial']])) + row('Class (TMI)', sel('ddlbVehClass_TMI', [['P', 'Private'], ['C', 'Commercial']])) : ''}
${row('Accident', txt('sleACCDATE'), sel('sleACCTIME', [['9', '09:00-09:59 (Morning)'], ['10', '10:00-10:59 (Morning)'], ['11', '11:00-11:59 (Morning)']]))}
${row('Claimant', rad('sleCLMnmsel', [2, 1, 3], 2), txt('sleCLMnm'), rad('sleCLMID1cel', [2, 1], 2), txt('sleCLMID1'))}
${row('Vehicle', txt('sleREGNO'), txt('sleCHANO'))}
${row('Workshop', '<input type=hidden name=ddlbREPCOID>', txt('ddlbREPCOIDTEXT', 'readonly'), '<input type=button id=MTRworkshopbtn value="Lookup..." onclick="ws()">')}
${row('Policy', txt('slePOLNO'), '<input type=checkbox name=siISCOVERNOTE value=1>', txt('slePOLFROM'), txt('slePOLTO'), sel('ddlbNEWPOL', [['1', 'Yes'], ['2', 'No']]))}
${row('Insured', rad('sleInmsel', [2, 1], 2), txt('sleInm'), rad('sleIID1cel', [2, 1], 2), rad('sleIID1sel', [1, 2, 3], 1), txt('sleIID1'), txt('sleIPhone1'))}
${row('Third party', rad('sleTPnmsel', [2, 1], 2), txt('sleTPnm'), rad('sleTPID1cel', [2, 1], 2), txt('sleTPID1'), txt('sleTPREGNO'))}
${row('Own policy', '<input type=checkbox id=TPOWN name=TPOWN value=1 onclick="own(this.checked)">', sel('ddlb3INSCOID', INS, 'chkrequired="Claimant insurer" disabled'), txt('sleTPPOLNO', 'chkrequired="Claimant policy" disabled'))}
${row('Estimation', sel('sleINITIALEST_DD', [['1', '0 - 10,000'], ['2', '10,000 - 12,500']]), sel('ddlbPOLCOVER', [['CO', 'Comprehensive'], ['TF', 'TP, Fire & Theft']]))}
${row('Make', sel('ddlbMan', MAN, 'chkrequired="Make" onchange="chain(\'ddlbModel\',this.value,C.model);if(C.lose)rep(\'\',\'\')"'))}
${row('Model', sel('ddlbModel', [], 'chkrequired="Model"'))}
</table></form><div>${next}</div><script>var C=${JSON.stringify(C)};${CLIENT}</script></body></html>`;
}
const wsRow = ([id, t]) => `<tr data-id="${id}"><td>${esc(t)}</td></tr>`;
const found = (q, kw) => q.rows.filter(([, t]) => t.toLowerCase().includes(kw.trim().toLowerCase()));
function popupPage(q, sid, kw) {
  return `<html><body><input type=text name=MTRworkshopslcFilter value="${esc(kw || '')}"><input type=button value="Search" onclick="go()">
<table><tbody id=rows>${(kw === null ? q.first : found(q, kw)).map(wsRow).join('')}</tbody></table>
<script>var L=document.getElementById('rows');
function go(){var k=encodeURIComponent(document.querySelector('[name=MTRworkshopslcFilter]').value);
  if(${!!q.reload}){location.href='${at('dsp_workshop', sid)}&kw='+k;return;}
  fetch('${at('ajx_list', sid)}&list=ws&key='+k+'&ms=${q.search}').then(function(r){return r.json();}).then(function(l){
    L.innerHTML=l.map(function(x){return '<tr data-id="'+x[0]+'"><td>'+x[1]+'</td></tr>';}).join('');});}
L.addEventListener('click',function(e){var t=e.target.closest('tr');if(!t)return;opener.setWs(t.getAttribute('data-id'),t.textContent.trim());setTimeout(function(){window.close();},100);});
</script></body></html>`;
}
const DUP = (sid) => `<html><body><div>There is already an active claim for this vehicle within 1 day. Please CONFIRM that this is NOT the same claim.</div>
<form id=f method=post action="${esc(at('act_clmreg', sid, '&confirm=1'))}"><input type=hidden name=CHKCONFIRM value=CONFIRM></form>
<a href="#" onclick="MAClk();return false;">Next (Enter Details) &gt;&gt;</a><script>function MAClk(){document.getElementById('f').submit();}</script></body></html>`;
// values are numbers, as in a live list; the name asked for is not the first one ("(ALT) NAME" is the alternate spelling)
const MGR = [['901', '(ALT) VINCENT KANG'], ['902', 'VINCENT KANG'], ['903', 'OTHER MANAGER']], ADJ = [['911', '(ALT) Terrence Chia'], ['912', 'Terrence Chia'], ['913', 'OTHER ADJUSTER']];
const link = (sid, id) => `<a href="${esc(at('dsp_clmheader', sid, `&caseid=${id}&extid=1`))}">Claim</a>`;
const adjPage = (q, sid, id) => `<html><body>${q.idIn === 'body' ? link(sid, id) : ''}<form id=f method=post action="${esc(at('act_adjclmref', sid, `&ref=${id}`))}">
${sel('ddlbMGRNAME')}${sel('ddlbADJNAME')}</form><script>${q.broken ? "document.querySelector=function(){throw new Error('page broken');};" : ''}function SaveReport(n){document.getElementById('f').submit();}
setTimeout(function(){document.querySelector('[name=ddlbMGRNAME]').innerHTML='${options(MGR)}';document.querySelector('[name=ddlbADJNAME]').innerHTML='${options(ADJ)}';},${q.names});</script></body></html>`;

const ERROR = '<html><body>Error Occurred While Processing Request</body></html>';
const LOGIN = '<html><body><div>Please login</div><form><input type=text name=UserID><input type=password name=Password></form></body></html>';

export function createRoutes(forms) {
  const on = (fa, method, handle) => ({
    match: (u, m) => fuse(u) === fa && m === method && !!forms[u.searchParams.get('sid')],
    handle: (rq) => { const sid = rq.url.searchParams.get('sid'); return handle(forms[sid], sid, rq.url.searchParams, rq.body); },
  });
  const field = (body) => Object.fromEntries(new URLSearchParams(body.toString()));
  const go = (q, sid, id) => at('dsp_adjclmref', sid, q.idIn === 'body' ? `&ref=${id}` : `&caseid=${id}&extid=1`);
  return [
    on('dsp_clmreg', 'GET', async (q, sid, p) => { q.loads.push(p.toString()); await sleep(q.lat); return q.login ? LOGIN : q.noForm ? ERROR : formPage(q, sid, p.get('err')); }),
    on('ajx_list', 'GET', async (q, sid, p) => {
      const n = p.get('list'), key = p.get('key'); await sleep(+p.get('ms') + (q.slow[key] || 0));
      if (n === 'ws' && q.searchBad && q.bads-- > 0) return { status: 500, html: ERROR };
      return { json: n === 'ws' ? found(q, key) : (n === 'ddlbINSCOID' && q.branches) || LISTS[n]?.[key] || [] };
    }),
    on('dsp_workshop', 'GET', async (q, sid, p) => { const kw = p.get('kw'); await sleep(kw === null ? q.pop : q.search); return q.popLogin || kw !== null && q.searchBad === 'login' ? LOGIN : kw !== null && q.searchBad === 'page' ? ERROR : popupPage(q, sid, kw); }),
    on('act_clmreg', 'POST', async (q, sid, p, body) => {
      const again = p.has('confirm'), how = again ? 'ok' : q.answer, data = field(body);
      (again ? q.confirms : q.posts).push(data); q.onPost?.(q, data);
      if (how !== 'msg' && how !== 'dup') q.made.push(++q.id);
      const id = q.id; await sleep(again ? q.confirm : q.next);
      if (how === 'msg') return { location: at('dsp_clmreg', sid, '&err=1') };
      if (how === 'dup') return DUP(sid);
      if (how === 'none') return { status: 204, html: '' };   // the browser keeps the page it has: the form stays on the screen
      if (how === '500') return { status: 500, html: ERROR };
      if (how === 'okAfter') return `<html><body><div>Claim registered.</div><input type=button value="OK" onclick="location.href='${go(q, sid, id)}'"></body></html>`;
      if (how === 'between') return `<html><body>Saving the claim<script>setTimeout(function(){location.href='${go(q, sid, id)}';},${q.between});</script></body></html>`;
      return { location: go(q, sid, id) };
    }),
    on('dsp_adjclmref', 'GET', async (q, sid, p) => { await sleep(q.lat); return adjPage(q, sid, p.get('caseid') || p.get('ref')); }),
    on('act_adjclmref', 'POST', async (q, sid, p, body) => {
      const id = p.get('ref'); q.saves.push(field(body)); await sleep(q.save);
      return { location: at('dsp_clmheader', sid, q.idIn === 'body' ? `&ref=${id}` : `&caseid=${id}&extid=1`) };
    }),
    on('dsp_clmheader', 'GET', async (q, sid, p) => { await sleep(q.lat); return `<html><body>Claim header ${link(sid, p.get('caseid') || p.get('ref'))}</body></html>`; }),
  ];
}
