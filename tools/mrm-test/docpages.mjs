// Fake document pages for uploadpar / uploadphotos / chkorder (one module for the three scripts: they open the same pages).
// Element names and texts are the ones the three scripts read on the live page (taken from the scripts, 2026-12-22):
//   dsp_docview   "Upload Documents" button, "Thumbnail Print" ... "Documentation 1 per page" with one row per document
//                 (N, date, name, "Load PDF" / "Load JPG" link to SVCDOCAttView), a login form (input[type=password]) when the session lapsed
//   dsp_docupload input[type=file], per file a row .template-upload with select[name=FTYPE] + input[name=FDESC], a Start upload button,
//                 a finished row becomes .template-download "Ok <file> Successful"
// GUESSES about the live page (the scripts do not tell): the rows of the upload page are drawn some ms AFTER the files are chosen (form* below);
// an empty list still shows the "Thumbnail Print" / "Documentation 1 per page" texts; the list may show a new document some time after the
// upload page reported it (listLag); a document Merimen drops is reported "Successful" by the page and never shows in the list (CEW7805);
// a photo that does not arrive is the same. Do not put PDFs and photos in ONE case: chkorder's regex would run the two lists together.
import { esc, fuse, sleep } from './fake.mjs';

export function newDocCase(o = {}) {
  return {
    pdfs: [], photos: [],      // what the server holds: {desc, type, file, t}
    posts: [],                 // every upload request the server got (a file sent twice shows here)
    loggedOut: false,
    listLag: 0,                // ms before an uploaded item shows in the list
    landMs: 800,               // a document: ms from Start upload to it being stored
    rowMs: 20,                 // a photo: ms the server needs per photo
    formMs: 600,               // ms from choosing the files to the first row of the upload page
    fillEach: 10,              // ms between two rows being drawn
    readyEach: 0,              // ms per row until its own Start button works (the page is still reading that photo); Start upload skips a row before that
    neverReady: [],            // [upload page, row]: on that upload page (1 = the first; 0 = every one) that row's Start button never works
    skipFrom: 0,               // Start upload leaves the rows from this one on unsent, though their Start buttons work
    dropFiles: new Set(),      // file base names that are never stored (and nobody says so)
    refuseFiles: new Set(),    // file base names the server refuses while the session is alive: their rows end as an error
    scriptMs: 0,               // ms until the upload page's own script is there (the file box is in the page before it)
    paint: null,               // [[ms, rows shown]]: the list is drawn by script, step by step
    paintFirst: null,          // the same, for the first list page only (the footer text is there before the rows)
    logoutAfterListed: false,  // the list page that first shows a document is the last good one: the session lapses after it
    logoutAtUpload: 0,         // the n-th upload page that is opened finds the session lapsed
    logoutAfterPosts: 0,       // after this many photos are stored the session lapses
    failUpload: [],            // these openings of the upload page (1 = the first) fail in the browser (no answer from the server)
    finishAs: '',              // finished rows show this file name
    stallAfterPosts: 0,        // after this many photos are stored the server never answers an upload again
    header: false,             // a table header row that carries the words "Load PDF / Load JPG" (listdocs_pdf.mjs says the live page has one)
    nofoot: false,             // the list page has no "Documentation 1 per page" text (a guess for an empty list)
    uploads: 0, reads: 0,
    ...o,
  };
}

const LOGIN = '<html><body><form>Merimen Login <input type=password name=PW></form></body></html>';
const DOC_TYPES = [['1', 'Report'], ['32', 'Other'], ['5', 'Police report']];
const PHOTO_TYPES = [['1', '4 angles of vehicle photos'], ['2', 'Odometer Reading'], ['3', 'Chassis Number'], ['4', 'Engine view'], ['9', 'Photographs of Damaged Parts'], ['32', 'Other']];
const upUrl = (cid, cls) => `/claims/index.cfm?fusebox=SVCdoc&fuseaction=dsp_docupload&domainid=1&objid=${cid}&corole=4&docclassid=${cls}&maxno=20&BCO_FLAGMODE=ADD&SHOWLABEL=0&nolayout=1&sid=fake`;

// (the fuseaction here is a made-up name: the real one is never built by hand, the scripts only click the link)
const manageUrl = (cid, which) => `/claims/index.cfm?fusebox=MTRdoc&fuseaction=dsp_manage_fake&domainid=1&objid=${cid}&which=${which}&sid=fake`;
// the Relabel/Reorder popup: one row per document (docs link: the PDFs, photos link: the photos), name box ONM<i>, order box SDO<i>, Save -> an OK box 300 ms later
function managePage(c, cid, which) {
  if (c.loggedOut) return LOGIN;
  const xs = which === 'photos' ? c.photos : c.pdfs;
  const rows = xs.map((x, i) => `<tr><td><input name="ONM${i + 1}" value="${esc(x.desc)}"><input name="SDO${i + 1}" value="${i + 1}"></td></tr>`).join('');
  return `<html><body><table>${rows}</table><input type=button value=Save onclick="sv()">
<script>function sv(){var o=[].slice.call(document.querySelectorAll('input[name^=ONM]')).map(function(e){return e.value;}),s=[].slice.call(document.querySelectorAll('input[name^=SDO]')).map(function(e){return +e.value;});
fetch('/claims/rl?cid=${cid}&which=${which}',{method:'POST',body:JSON.stringify({onm:o,sdo:s})}).then(function(){setTimeout(function(){var b=document.createElement('input');b.type='button';b.value='OK';b.onclick=function(){b.remove();};document.body.appendChild(b);},300);});}</script></body></html>`;
}

function docview(c, cid) {
  if (c.loggedOut) return LOGIN;
  c.reads++;
  const now = Date.now(), seen = (xs) => xs.filter((x) => now - x.t >= c.listLag);
  const row = (n, x, k) => `<tr><td>${n}</td><td>01/12/26 10:${String(n % 60).padStart(2, '0')}</td><td>${esc(x.desc)}</td><td><a href="/claims/index.cfm?fuseaction=SVCDOCAttView&id=${k}${n}">Load ${k === 'p' ? 'PDF' : 'JPG'}</a></td></tr>`;
  const R = [...seen(c.pdfs).map((x, i) => row(i + 1, x, 'p')), ...seen(c.photos).map((x, i) => row(i + 1, x, 'j'))];
  const paint = c.reads === 1 && c.paintFirst || c.paint;
  const body = paint
    ? `<table id=list></table><script>var R=${JSON.stringify(R)};${JSON.stringify(paint)}.forEach(function(s){setTimeout(function(){document.getElementById('list').innerHTML=R.slice(0,s[1]).join('');},s[0]);});</script>`
    : `<table id=list>${R.join('')}</table>`;
  const html = `<html><body><div>Case ${esc(cid)}</div><input type=button value="Upload Documents" onclick="window.open('${esc(upUrl(cid, 1))}')"><div>Thumbnail Print</div>${c.header ? '<table><tr><td>No.</td><td>Date</td><td>Document</td><td>Load PDF / Load JPG</td></tr></table>' : ''}${body}${c.nofoot ? '' : '<div>Documentation 1 per page</div>'}${['docs', 'photos'].map((w) => `<a href="#" onclick="window.open('${esc(manageUrl(cid, w))}');return false">Relabel/Reorder</a>`).join(' ')}</body></html>`;
  if (c.logoutAfterListed && R.length) c.loggedOut = true;
  return html;
}

function uploadPage(c, cid, cls) {
  c.uploads++;
  if (c.failUpload.includes(c.uploads)) return { status: 204, html: '' };   // Playwright's goto throws net::ERR_ABORTED
  if (c.logoutAtUpload && c.uploads >= c.logoutAtUpload) c.loggedOut = true;
  if (c.loggedOut) return LOGIN;
  const opts = (cls === '1' ? DOC_TYPES : PHOTO_TYPES).map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join('');
  const js = `var OPTS=${JSON.stringify(opts)},CLS=${JSON.stringify(cls)},CID=${JSON.stringify(cid)};
var inp=document.querySelector('input[type=file]');
inp.addEventListener('change',function(){setTimeout(function(){var fl=inp.files,i=0;(function nx(){if(i>=fl.length)return;var d=document.createElement('div');d.className='template-upload';d.setAttribute('data-name',fl[i].name);
  d.innerHTML='<select name="FTYPE">'+OPTS+'</select><input name="FDESC"><button class="start" disabled>Start</button>';(function(b,ms){if(ms)setTimeout(function(){b.disabled=false;},ms);else b.disabled=${JSON.stringify(c.neverReady)}[1]===i&&${!c.neverReady[0] || c.neverReady[0] === c.uploads};})(d.querySelector('.start'),(i+1)*${c.readyEach});document.getElementById('rows').appendChild(d);i++;setTimeout(nx,${c.fillEach});})();},${c.formMs});});
async function go(){var rows=[].slice.call(document.querySelectorAll('.template-upload')).filter(function(r,i){return !r.querySelector('.start').disabled&&!(${c.skipFrom}&&i>=${c.skipFrom});});
  rows.forEach(function(r){r.querySelector('.start').disabled=true;});
  for(var i=0;i<rows.length;i++){var r=rows[i],s=r.querySelector('select[name=FTYPE]'),t=s.options[s.selectedIndex].text.trim(),d=r.querySelector('input[name=FDESC]').value,nm=r.getAttribute('data-name');
    var res=await fetch('/claims/up?cid='+CID+'&cls='+CLS,{method:'POST',body:JSON.stringify({type:t,desc:d,file:nm})}).then(function(x){return x.json();}).catch(function(){return {ok:false};});
    var n=document.createElement('div');n.className='template-download'+(res.ok?'':' error');n.textContent=(res.ok?'Ok ':'Error ')+(${JSON.stringify(c.finishAs)}||nm)+(res.ok?' Successful':'');r.replaceWith(n);}}`;
  if (c.scriptMs) c.uploadJs = js;
  return `<html><body><input type=file id=FilesID multiple><button class="start" onclick="go()">Start upload</button><div id=rows></div>
${c.scriptMs ? `<script async src="/claims/up.js?cid=${esc(cid)}"></script>` : `<script>${js}</script>`}</body></html>`;
}

export function docRoutes(cases) {
  const cid = (u) => u.searchParams.get('objid') ?? u.searchParams.get('cid');
  return [
    { match: (u, m) => u.pathname === '/claims/up' && m === 'POST',
      handle: async ({ url, body }) => {
        const c = cases[cid(url)], cls = url.searchParams.get('cls'), q = JSON.parse(body.toString());
        c.posts.push({ cls, ...q });
        if (c.stallAfterPosts && c.photos.length >= c.stallAfterPosts) await new Promise(() => {});
        if (c.loggedOut) return { json: { ok: false, login: true } };
        if (c.refuseFiles.has(q.file)) { await sleep(cls === '1' ? c.landMs : c.rowMs); return { json: { ok: false } }; }
        if (c.dropFiles.has(q.file)) { await sleep(cls === '1' ? c.landMs : c.rowMs); return { json: { ok: true } }; }   // "Successful", never stored
        await sleep(cls === '1' ? c.landMs : c.rowMs);
        (cls === '1' ? c.pdfs : c.photos).push({ desc: q.desc, type: q.type, file: q.file, t: Date.now() });
        if (cls === '2' && c.logoutAfterPosts && c.photos.length >= c.logoutAfterPosts) c.loggedOut = true;
        return { json: { ok: true } };
      } },
    { match: (u) => u.pathname === '/claims/up.js',
      handle: async ({ url }) => { const c = cases[cid(url)]; await sleep(c.scriptMs); return { html: c.uploadJs, headers: { 'content-type': 'text/javascript' } }; } },
    { match: (u, m) => u.pathname === '/claims/rl' && m === 'POST',
      handle: ({ url, body }) => {   // Save: new names, then the items in the order of the SDO boxes (stable)
        const c = cases[cid(url)], q = JSON.parse(body.toString()), xs = url.searchParams.get('which') === 'photos' ? c.photos : c.pdfs;
        const nw = xs.map((x, i) => [{ ...x, desc: q.onm[i] }, q.sdo[i], i]).sort((a, b) => a[1] - b[1] || a[2] - b[2]).map((a) => a[0]);
        xs.splice(0, xs.length, ...nw); c.saves = (c.saves || 0) + 1;
        return { json: { ok: true } };
      } },
    { match: (u) => fuse(u) === 'dsp_manage_fake', handle: ({ url }) => (cases[cid(url)] ? managePage(cases[cid(url)], cid(url), url.searchParams.get('which')) : { status: 404, html: 'no case' }) },
    { match: (u) => fuse(u) === 'dsp_docview', handle: ({ url }) => (cases[cid(url)] ? docview(cases[cid(url)], cid(url)) : { status: 404, html: 'no case' }) },
    { match: (u) => fuse(u) === 'dsp_docupload', handle: ({ url }) => (cases[cid(url)] ? uploadPage(cases[cid(url)], cid(url), url.searchParams.get('docclassid')) : { status: 404, html: 'no case' }) },
  ];
}
