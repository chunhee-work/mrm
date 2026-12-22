"""A small stand-in for Merimen's Select Parts / estimate details pages, served over HTTPS so the real tools/mrm-bot scripts
(applyall.mjs, rows.mjs, selcheck.mjs) can run against it through a Chrome with --host-resolver-rules. Only what those scripts touch
is modelled: checkboxes CP/CL/CLR/CM + Save + Next on dsp_selection; rows (catalogue PTDS text, unsaved manual PDS input, saved manual
PTDS text + PPN), PDC/PBT/PPT, comments (input.clsCmmt, AddCmmt), PCloneRow, PQty, misc MMI rows and Save on dsp_details; the total
on dsp_clmheader. A labour quirk is modelled too: N "Front Pillar Outer RH" never sticks while N "Bodyside Section Front RH" is
ticked (WYP5152, 2026-12-06)."""
import html
import json
import os
import ssl
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CAT = [("100@1", "Door Front RH"), ("100@2", "Door Striker [FRT & RR Same]"), ("100@3", "Door Regulator Motor [LHF & RHR same]"),
       ("10@4", "Bumper Front Cover")]
LAB = ["Bodyside Section Front RH", "Front Pillar Outer RH", "Door Front RH"]
MISC = ["Electrical (check & diagnose)", "Paintwork Materials"]


class State:
    def __init__(self):
        self.sel = {"CP": set(), "CL": set(), "CLR": set(), "CM": set()}
        self.rows = []  # {"name","full","kind","price","qty","cond","cmt","group","cp"}
        self.misc = {m: "0.00" for m in MISC}
        self.saves = {"sel": 0, "det": 0}
        self.thatcham = {}  # {"CLR": [...]}: what Thatcham's Apply & Submit ticks by itself at the next Save of Select Parts, once

    def sync_rows(self):
        have = {r["cp"] for r in self.rows if r["cp"]}
        for v, full in CAT:
            if v in self.sel["CP"] and v not in have:
                self.rows.append({"name": full.split(" [")[0], "full": full, "kind": "catalogue", "price": "120.00", "qty": "1",
                                  "cond": "", "cmt": "", "group": v.split("@")[0], "cp": v})
        self.rows = [r for r in self.rows if not r["cp"] or r["cp"] in self.sel["CP"]]


def sel_page(st):
    def box(nm, val, label):
        on = " checked" if (val if nm == "CP" else label) in st.sel[nm] else ""
        return f'<span><input type=checkbox name={nm} value="{html.escape(val)}"{on}>{html.escape(label)}</span><br>'
    body = "".join(box("CP", v, l) for v, l in CAT) + "".join(box("CL", f"0/1@{i}", l) + box("CLR", f"2/1@{i}", l) for i, l in enumerate(LAB))
    body += "".join(box("CM", f"m{i}", m) for i, m in enumerate(MISC))
    return f"""<html><body>{body}<table><tr><td onclick="MClk(event,'save')">Save</td><td onclick="MClk(event,'next')">Next &gt;&gt;</td></tr></table>
<script>
function lab(c){{let t='';let n=c.nextSibling;while(n&&!(n.tagName==='INPUT'||n.tagName==='BR')){{t+=n.textContent||'';n=n.nextSibling;}}return t.trim();}}
async function MClk(ev,what){{
  if(what==='next'){{location.href=location.href.replace('dsp_selection','dsp_details');return;}}
  const o={{}};for(const nm of ['CP','CL','CLR','CM'])o[nm]=[...document.querySelectorAll('input[name='+nm+']')].filter(c=>c.checked).map(c=>nm==='CP'?c.value:lab(c));
  await fetch('/save_sel',{{method:'POST',body:JSON.stringify(o)}});location.reload();}}
</script></body></html>"""


def det_page(st):
    st.sync_rows()
    tr = []
    for i, r in enumerate(st.rows, 1):
        cm = f'<input class=clsCmmt id=PCM{i} value="{html.escape(r["cmt"])}">' if r["cmt"] else ""
        if r["kind"] == "manual" and r.get("unsaved"):
            name = f'<td><input id=PDS{i} value="{html.escape(r["full"])}">{cm}</td>'
        else:
            nm, br = (r["full"].split(" [", 1) + [""])[:2]   # Merimen draws the [bracket] apart from the name (rows.mjs: first text = name)
            name = f'<td id=PTDS{i}>{html.escape(nm)}{(" <span>[" + html.escape(br) + "</span>") if br else ""}{cm}</td>' + (f'<td><input name=PPN{i} value=""></td>' if r["kind"] == "manual" else "")
        tr.append(f'<tr data-g="{r["group"]}"><td><input name=PPT{i} value="{r["price"]}"></td>{name}<td><input name=PBT{i} value="{r["qty"]}"></td>'
                  f'<td><input name=PDC{i} value="{html.escape(r["cond"])}"></td></tr>')
    misc = "".join(f'<tr><td>{html.escape(m)}</td><td><input name=MMI{k} value="{p}"></td></tr>' for k, (m, p) in enumerate(st.misc.items(), 1))
    return f"""<html><body><input name=PROWCNT id=PROWCNT value={len(st.rows)}><table id=t>{''.join(tr)}</table>
<input name=MROWCNT value={len(st.misc)}><table id=m>{misc}</table>
<input id=PADDGP><input id=PADDDS><input id=PADDPT><a onclick="doSave()">Save</a>
<script>
function PWEdit(){{}}
var oest={{PGrp:{{'10':'Front Panel','100':'Front Door RH','130':'Undercarriage'}}}};window.gPWM=[{{manCustom:'anything'}}];
function PCloneRow(){{const c=document.getElementById('PROWCNT');const i=+c.value+1;c.value=i;const tr=document.createElement('tr');
  tr.dataset.g=document.getElementById('PADDGP').getAttribute('KEY');tr.dataset.new='1';
  tr.innerHTML='<td><input name=PPT'+i+' value="'+document.getElementById('PADDPT').value+'"></td><td><input id=PDS'+i+' value="'+document.getElementById('PADDDS').value+'"></td><td><input name=PBT'+i+' value=1></td><td><input name=PDC'+i+' value=""></td>';
  document.getElementById('t').appendChild(tr);}}
function AddCmmt(k,i){{let c=document.getElementById('PCM'+i);if(c)return c;const e=document.getElementById('PTDS'+i)||document.getElementById('PDS'+i).parentElement;
  c=document.createElement('input');c.className='clsCmmt';c.id='PCM'+i;e.appendChild(c);return c;}}
function PQty(i,v){{document.querySelector('[name=PBT'+i+']').value=String(v);}}
async function doSave(){{const n=+document.getElementById('PROWCNT').value;const rows=[];
  for(let i=1;i<=n;i++){{const pt=document.querySelector('[name=PPT'+i+']');const tr=pt.closest('tr');const d=document.getElementById('PDS'+i);
    rows.push({{i,new:!!tr.dataset.new,g:tr.dataset.g,desc:d?d.value:null,price:pt.value,qty:document.querySelector('[name=PBT'+i+']').value,
      cond:document.querySelector('[name=PDC'+i+']').value,cmt:(document.getElementById('PCM'+i)||{{}}).value||''}});}}
  const misc=[...document.querySelectorAll('[name^=MMI]')].map(m=>m.value);
  await fetch('/save_det',{{method:'POST',body:JSON.stringify({{rows,misc}})}});location.reload();}}
</script></body></html>"""


def make_handler(st):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, ctype="text/html"):
            b = body.encode()
            self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            q = parse_qs(urlparse(self.path).query)
            fa = (q.get("fuseaction") or [""])[0]
            cid = (q.get("caseid") or [""])[0]
            if len(cid) == 6 and cid.startswith("77") and fa in ("dsp_details", "dsp_clmheader", "dsp_estmain"):
                # read-only check pages (vmodel / adjtotal / pinkchk tests): one stand-in page per case; 7799 = a dropped connection
                if cid == "779999":
                    self.close_connection = True; self.connection.close(); return
                if cid == "779998":  # Merimen's logged-out page
                    return self._send("<html><body>User Not Logged In, please login</body></html>")
                if cid == "779997":  # a page that loads but has none of the content the scripts wait for
                    return self._send("<html><body>blank</body></html>")
                if fa == "dsp_clmheader":
                    return self._send(f"<html><body>Claim Subfolder Adj Rpt RM{cid[-1]},234.56</body></html>")
                if fa == "dsp_details":
                    return self._send(f"<html><body><div>Vehicle Model : MODEL-{cid} [2015-2019]</div></body></html>")
                return self._send(f"<html><body><input name=pinkone style='background:rgb(242,204,204)'>"
                                  f"<input name=vaCDPOLICESTATION value='PS-{cid}'></body></html>")
            if fa == "dsp_selection":
                return self._send(sel_page(st))
            if fa == "dsp_details":
                return self._send(det_page(st))
            if fa == "dsp_clmheader":
                return self._send("<html><body>Claim Subfolder Adj Rpt RM6,543.21</body></html>")
            return self._send("<html><body>home</body></html>")

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or "{}")
            if self.path == "/save_sel":
                st.saves["sel"] += 1
                for k in st.sel:
                    st.sel[k] = set(data.get(k) or [])
                if "Bodyside Section Front RH" in st.sel["CL"]:
                    st.sel["CL"].discard("Front Pillar Outer RH")  # Merimen takes it off again (WYP5152)
                for k, more in st.thatcham.items():
                    st.sel[k] |= set(more)
                st.thatcham = {}
            elif self.path == "/save_det":
                st.saves["det"] += 1
                keep = []
                for r, x in zip(st.rows + [None] * len(data["rows"]), data["rows"]):
                    if x["new"]:
                        r = {"name": x["desc"], "full": x["desc"], "kind": "manual", "price": x["price"], "qty": "1", "cond": "",
                             "cmt": "", "group": x["g"], "cp": None}
                    if r is None:
                        continue
                    r.update(qty=x["qty"], cond=x["cond"], cmt=x["cmt"], price=x["price"] or r["price"])
                    if str(x["qty"]) not in ("0", "0.0"):
                        keep.append(r)
                    elif r["cp"]:   # a deleted catalogue row loses its tick: without this sync_rows() built it again and hid a wrong delete
                        st.sel["CP"].discard(r["cp"])
                st.rows = keep
                for (m, _), v in zip(list(st.misc.items()), data["misc"]):
                    st.misc[m] = v
            self._send("{}", "application/json")
    return H


def serve(tmp):
    """-> (server, port). A self-signed cert for www.merimen.com.my (the test Chrome ignores certificate errors)."""
    key, crt = os.path.join(tmp, "k.pem"), os.path.join(tmp, "c.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt, "-days", "1",
                    "-subj", "/CN=www.merimen.com.my"], check=True, capture_output=True)
    st = State()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(st))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(crt, key)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.state = st
    return srv, srv.server_address[1]
