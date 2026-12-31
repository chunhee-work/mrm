#!/usr/bin/env python3
"""New WhatsApp batch -> batch folder ready for step 1, in one go (user 2026-11-04: faster workflow).

  python3 intake.py <batch_dir> <zip | WhatsApp msg id from wa_watch.sh>

1 msg id -> tools/whatsapp/wa_fetch.sh copies the file to ~/Downloads (prints NEEDS_CLICK if WhatsApp has not downloaded it)
2 unzip into <batch_dir>/src, list every name in full (unzip -Z1)
3 one folder per case: <batch_dir>/<PLATE>/ (photos + its PDFs; a PDF at the zip root whose name starts with the plate goes in)
4 RC pages for the quick make/model read: <batch_dir>/rc/<PLATE>_<page>.png (first 3 pages of each PDF, 110 dpi)
5 starts page_index.py in the background (Jev page triage -> <batch_dir>/page_index.json, ~20 s; playbook 01)
6 (2026-12-06) reads the RC make/model by itself: rc_api.py (its own process; it takes its key from the Keychain) on the rc/ pages
  -> <batch_dir>/meta_rc.json {PLATE: "MAKE MODEL VARIANT"}; a plate it cannot read for sure prints `RC BY HAND: <PLATE>` and is
  left out. Every plate read -> `photos.py model` starts in the background (log photo_model.log) and `PHOTO MODEL started` is
  printed; else the command to run once meta_rc.json is complete is printed. DUPLICATE? plates are never sent to the model.
  RC_AUTO=0 = off (read the RC pages by hand, as before). Whatever goes wrong in 6, intake still ends well and says what to do.
7 (2026-12-09 user "do all 1-5") starts step1_auto.py in the background: one headless reader per case, all at once, as soon as
  page_index.json AND `rc_done` (written when step 6 ends, 2026-12-22: the readers get the RC values) are there -> <batch_dir>/data/<PLATE>.json (log step1.log, `STEP1 ALL DONE`). DUPLICATE? plates are read too (2026-12-16: dup_check.py compares their JPJ SEARCH).
  STEP1_AUTO=0 = off (Claude launches the reading agents by hand, as before).
Prints one line per case: plate · photos · PDFs · pages. Next (only for what 6 left): read the RC pages -> meta_rc.json ->
photos.py model (playbook 00).
"""
import json, os, re, shutil, subprocess, sys, tempfile, time, zipfile
PLATE = re.compile(r"^[A-Z]{1,3}\d{1,4}[A-Z]?$")
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKSHOPS = {"HL2U"}   # workshop names that look like a plate ("hl2u.zip" is a batch, not a case)


def looks_like_case(n):
    return bool(PLATE.match(re.sub(r"\s+", "", re.split(r"[\s(]", n.strip())[0]).upper()))


def case_folders(root, top):
    """[(folder name, its path, the workshop folder it sits in or "")]. 2026-12-31 b23: ONE zip held two workshops ("extreme/<PLATE>/",
    "sinar/<PLATE>/"): a folder that is no plate, holds plate folders and has no photo or PDF of its own = a workshop folder, its folders are the cases."""
    out = []
    for t in top:
        p = os.path.join(root, t)
        if not os.path.isdir(p):
            continue
        sub = sorted(x for x in os.listdir(p) if not x.startswith("."))
        own = any(x.lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".pdf")) for x in sub if os.path.isfile(os.path.join(p, x)))
        inner = [x for x in sub if os.path.isdir(os.path.join(p, x))]
        named = looks_like_case(t) and re.split(r"[\s(]", t.strip())[0].upper() not in WORKSHOPS
        if not named and not own and any(looks_like_case(x) for x in inner):
            out += [(x, os.path.join(p, x), t) for x in inner]
        else:
            out.append((t, p, ""))
    return out


def other_car(a, b):
    """two plates that differ in 3 or more places are two cars, not a typing mistake (CDM9704/CDW9704 = 1). 2026-12-31 b23: folder TBE5952 (Viva
    photos) held the whole PDF of TBE8338 (a Camry): the photos would have gone into the other car's case."""
    if len(a) != len(b): return abs(len(a) - len(b)) + sum(x != y for x, y in zip(a, b)) >= 3
    return sum(x != y for x, y in zip(a, b)) >= 3


def names_plate(f, plate):
    """a loose PDF belongs to the case whose plate its name holds, anywhere ("JPJ SEARCH JNU3912.pdf"; 2026-12-31 b23)"""
    return bool(re.search(r"(?<![A-Z])" + plate + r"(?![0-9])", f.upper()) or
                re.search(plate + r"(?![0-9])", re.sub(r"\s+", "", f).upper()))


def page_png(page, out):
    """110 dpi, but never above 2000 px high or wide: a scan with a huge page size gave a 12 MB picture and rc_api.py was refused (b23 TBE8338)"""
    page.get_pixmap(dpi=min(110, int(72 * 2000 / max(page.rect.width, page.rect.height)))).save(out)


def card_plate(folder, plate):
    """the plate on the RC card in this folder's PDF ("" when it can't be read): decides when the folder and the PDF's name differ"""
    try:
        import fitz
        with tempfile.TemporaryDirectory() as t:
            k = 0
            for f in sorted(os.listdir(folder)):
                if f.lower().endswith(".pdf"):
                    d = fitz.open(os.path.join(folder, f))
                    for i in range(min(3, len(d))):
                        k += 1; page_png(d[i], os.path.join(t, f"{plate}_{k}.png"))
            cf, of = os.path.join(t, "cases.json"), os.path.join(t, "out.json")
            with open(cf, "w") as h:
                json.dump([{"plate": plate, "chosen": ""}], h)
            subprocess.run([sys.executable, os.path.join(REPO, "tools", "batch", "rc_api.py"), t, cf, of],
                           capture_output=True, stdin=subprocess.DEVNULL, timeout=90)
            with open(of) as h:
                return re.sub(r"[^A-Z0-9]", "", str((json.load(h).get(plate) or {}).get("plate") or "").upper())
    except Exception:
        return ""


def case_root(root, top):
    """(folder, its entries) that hold the case folders: a zip with one wrapper folder (e.g. "sinar/<PLATE>/...") -> go one level down.
    2026-12-22: a workshop whose name looks like a plate ("hl2u/<PLATE>/...", WORKSHOPS) is a wrapper too, not a case HL2U."""
    def wrapper(n): return not re.match(r"^[A-Z]{1,3}\s?\d", n, re.I) or re.split(r"[\s(]", n.strip())[0].upper() in WORKSHOPS
    while len(top) == 1 and os.path.isdir(os.path.join(root, top[0])) and wrapper(top[0]):
        root = os.path.join(root, top[0]); top = sorted(x for x in os.listdir(root) if not x.startswith("."))
    return root, top


def main():
    b, src = sys.argv[1], sys.argv[2]
    # 2026-12-17: /private/tmp is cleared by a reboot (b19 was lost); batch folders belong in ~/mrm-bot/batches/b<N> (warning only)
    if not os.path.realpath(b).startswith(os.path.realpath(os.path.expanduser("~/mrm-bot/batches")) + os.sep):
        print(f"WARNING: batch folder {b} is not under ~/mrm-bot/batches/ - a reboot or disk clean-up can delete it. Use ~/mrm-bot/batches/b<N>.", flush=True)
    os.makedirs(b, exist_ok=True)
    if re.fullmatch(r"\d+", src):
        o = subprocess.run([os.path.join(REPO, "tools", "whatsapp", "wa_fetch.sh"), src], capture_output=True, text=True).stdout
        print(o.strip()); m = re.search(r"SAVED (.+) \d+$", o.strip())
        if not m:
            sys.exit(1)
        src = m.group(1)
    z = zipfile.ZipFile(src); names = z.namelist(); print(f"zip {os.path.basename(src)}: {len(names)} entries")
    z.extractall(os.path.join(b, "src"))
    root = os.path.join(b, "src"); top = sorted(set(n.split("/")[0] for n in names if not n.startswith("__MACOSX")))
    root, top = case_root(root, top)
    plates, shops = {}, {}
    for t, p, shop in case_folders(root, top):
        if True:
            plate = re.sub(r"\s+", "", re.split(r"[\s(]", t.strip())[0]).upper()
            if not PLATE.match(plate):   # VP AIRBRESH zips name folders by date -> take the plate from the PDF inside
                for f in sorted(os.listdir(p)):
                    m = re.match(r"\s*([A-Za-z]{1,3}\s?\d{1,4}[A-Za-z]?)\b", f) if f.lower().endswith(".pdf") else None
                    if m:
                        print(f"folder {t} -> {m.group(1)} (from {f})"); plate = re.sub(r"\s+", "", m.group(1)).upper(); break
            else:   # 2026-12-02 b14: folder "CDM9704" held "CDW9704 sinar.pdf" (RC = CDW9704) -> the PDF's plate wins when it differs
                pdfp = [re.sub(r"\s+", "", m.group(1)).upper() for f in sorted(os.listdir(p)) if f.lower().endswith(".pdf")
                        for m in [re.match(r"\s*([A-Za-z]{1,3}\s?\d{1,4}[A-Za-z]?)\b", f)] if m]
                pdfp = [x for x in pdfp if PLATE.match(x)]
                if pdfp and plate not in pdfp and len(set(pdfp)) == 1:
                    card = card_plate(p, plate)
                    if card != plate and other_car(plate, pdfp[0]):
                        os.makedirs(os.path.join(b, "other_docs"), exist_ok=True)
                        for f in os.listdir(p):
                            if f.lower().endswith(".pdf"): shutil.move(os.path.join(p, f), os.path.join(b, "other_docs", f))
                        print(f"OTHER CAR'S PDF: folder {t} holds the PDF of {pdfp[0]} (moved to other_docs/) -> look at the plate in photos 1-4: "
                              f"photos of {plate} = {plate} pending documents and {pdfp[0]} pending photo")
                    elif card == plate:   # 2026-12-26 b21: folder and RC BPL9459, only the PDF's name was typed BPL9495
                        print(f"PLATE KEPT: folder {t} (the RC says {plate}; only the PDF is named {pdfp[0]})")
                    else:
                        print(f"PLATE FIX: folder {t} -> {pdfp[0]} (the PDF says {pdfp[0]}; check the RC)"); plate = pdfp[0]
            if plate in plates:
                print(f"TWO FOLDERS for {plate}: {plates[plate]} and {p} -> only the last one is used, check by hand")
            plates[plate] = p
            if shop: shops[plate] = shop
    if shops:   # step1_auto.batch_workshop(plate) reads it: each case has its own workshop
        json.dump(shops, open(os.path.join(b, "workshops.json"), "w"), indent=1)
        print("WORKSHOPS in one zip: " + " · ".join(f"{s}: {', '.join(p for p in shops if shops[p] == s)}" for s in sorted(set(shops.values()))))
    # 2026-12-05 b15: 4 of 5 LKH cases were a resend of b7 (already created in Merimen) -> flag before anything is created
    import glob
    dup = set()   # 2026-12-06: the flagged plates, kept so that step 6 never sends them to the photo model
    # 2026-12-16 (user): the same claimant car can be hit again by a DIFFERENT car. The plate alone is not a repeat: after the
    # readers, tools/batch/dup_check.py compares this case's at-fault plate (JPJ SEARCH) with the earlier cases' -> same = repeat
    # (never create), different = a new accident (create with NEW_ACCIDENT=<P>). The earlier at-fault plates go to duplicates.json.
    import dup_check   # the same lookup phase_a uses: only earlier cases with a real case id, never this batch's own files
    earlier = {p: r for p in plates for r in [dup_check.earlier_cases(p, os.path.basename(os.path.normpath(b)))] if r}
    for plate, rows in earlier.items():
        dup.add(plate)
        print(f"DUPLICATE? {plate} has an earlier case ({', '.join(r['tag'] + ' cid ' + r['cid'] + ' at-fault ' + (r['afplate'] or '?') for r in rows)}) "
              f"-> not created until its reader is done; python3 tools/batch/dup_check.py {b} (playbook 02 \"Same car already in Merimen\")")
    if earlier:
        json.dump(earlier, open(os.path.join(b, "duplicates.json"), "w"), indent=1)
    import fitz
    for plate, p in plates.items():
        dst = os.path.join(b, plate)
        if not os.path.exists(dst):
            shutil.copytree(p, dst)
        elif not os.path.samefile(p, dst):   # 2026-12-31 b23 TBE8338: only its PDF was there, the photos came later -> add what is missing, never overwrite
            new = [f for f in os.listdir(p) if not os.path.exists(os.path.join(dst, f))]
            for f in new: (shutil.copytree if os.path.isdir(os.path.join(p, f)) else shutil.copy2)(os.path.join(p, f), os.path.join(dst, f))
            if new: print(f"{plate}: {len(new)} new files added to the case folder")
        for f in os.listdir(root):   # root-level PDFs that belong to this plate
            if f.lower().endswith(".pdf") and names_plate(f, plate):
                shutil.copy(os.path.join(root, f), dst)
        # 2026-12-05 b15 LKH: photos sat in a sub-folder ("PJX3058 H. CITY/") or an inner zip ("VAW8266 T. VIOS-…zip") -> unpack + flatten
        import zipfile as _zf
        for dp, dn, fn in list(os.walk(dst)):
            for f in fn:
                if f.lower().endswith(".zip"):
                    zp = os.path.join(dp, f)
                    with _zf.ZipFile(zp) as z:
                        z.extractall(os.path.join(dst, "_inner"))
                    os.remove(zp); print(f"{plate}: unpacked inner zip {f}")
        for dp, dn, fn in list(os.walk(dst)):
            if dp == dst or "__MACOSX" in dp:
                continue
            for f in fn:
                if f.lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".pdf")) and not f.startswith("."):
                    t = os.path.join(dst, f)
                    if os.path.exists(t) and os.path.basename(dp).lower() == "[originals]":   # Picasa keeps the unedited copy there: the same photo twice (2026-12-31 WVS6275)
                        print(f"{plate}: {f} in [Originals] left out (the edited one is used)"); continue
                    if os.path.exists(t):
                        t = os.path.join(dst, os.path.basename(dp).replace(" ", "_") + "_" + f)
                    shutil.move(os.path.join(dp, f), t)
        for x in sorted(os.listdir(dst)):
            if os.path.isdir(os.path.join(dst, x)):
                shutil.rmtree(os.path.join(dst, x))
        files = os.listdir(dst); pdfs = [f for f in files if f.lower().endswith(".pdf")]
        photos = [f for f in files if f.lower().endswith((".jpg", ".jpeg", ".png", ".heic"))]
        os.makedirs(os.path.join(b, "rc"), exist_ok=True); pages = 0; k = 0
        for f in pdfs:
            d = fitz.open(os.path.join(dst, f)); pages += len(d)
            for i in range(min(3, len(d))):
                k += 1; page_png(d[i], os.path.join(b, "rc", f"{plate}_{k}.png"))
        print(f"{plate}: {len(photos)} photos · PDFs {pdfs or 'NONE -> pending'} · {pages} pages")
    loose = [f for f in os.listdir(root) if os.path.isfile(os.path.join(root, f)) and not any(names_plate(f, p) for p in plates)]
    if loose:
        print("NOT MATCHED to a case (check by hand):", loose)
    try: os.remove(os.path.join(b, "rc_done"))   # a marker of an earlier run must not let the readers start early
    except OSError: pass
    start_page_index(b)
    start_step1(b, list(plates))   # 2026-12-16: DUPLICATE? plates too: dup_check.py needs their JPJ SEARCH at-fault plate
    run_rc(b, list(plates), dup)
    tl(b, "intake_end")


def run_rc(b, plates, dup):
    """step 6 never breaks intake, and `rc_done` is written however it ends (finished, failed, or off): the step-1 readers wait for it
    (step1_auto.wait_inputs) so their context holds meta_rc.json / rc_api.json. Before 2026-12-22 they started 3-5 s earlier and got {}."""
    try:
        rc_auto(b, plates, dup)
    except Exception as e:   # step 6 must never break intake
        print(f"RC AUTO failed ({type(e).__name__}: {hide(e)}) -> read the RC pages by hand -> meta_rc.json -> {model_cmd(b)}")
    finally:
        try: open(os.path.join(b, "rc_done"), "w").write(time.strftime("%H:%M:%S"))
        except OSError: pass


def tl(b, name):
    """2026-12-06: intake's marks in <batch_dir>/timeline.tsv, in the one format that file has (autorun.py tl(): name<TAB>HH:MM:SS,
    appended). Intake did not write this file before; a mark that cannot be written is left out, never an error."""
    try:
        with open(os.path.join(b, "timeline.tsv"), "a") as f:
            f.write(f"{name}\t{time.strftime('%H:%M:%S')}\n")
    except OSError:
        pass


def hide(x):
    """text of another process or an error, cut short, with anything that looks like an API key taken out (never print a key)"""
    return re.sub(r"sk-[A-Za-z0-9_\-]{6,}", "sk-***", str(x)).strip()[:200]


def model_cmd(b):
    return f'META="{os.path.join(b, "meta_rc.json")}" python3 "{os.path.join(REPO, "tools", "batch", "photos.py")}" model "{b}"'


def rc_text(plate, r):
    """one rc_api.py answer -> (model text, None) or (None, why it is read by hand). By hand whenever the read is not sure:
    no card found / an error, the model field marked unsure, the card's plate is another plate, or Jev says the card does not
    show this model. The text is the card's "Buatan/Nama Model" as printed ("/" -> space); the card has no transmission, so
    there is no "(TRANS)": step 1 (meta.json) still decides the Merimen model."""
    m = re.sub(r"\s+", " ", str((r or {}).get("rcModel") or "").replace("/", " ")).strip()
    if not r:
        return None, "no answer"
    if not m or m.upper() == "ERROR" or m.upper().startswith("NOT FOUND"):
        return None, hide(r.get("note") or m or "no model")[:90]
    u = r.get("unsure"); u = u if isinstance(u, (list, tuple)) else [u] if u else []
    if any("model" in str(x).lower() for x in u):
        return None, f"model not read clearly ({m})"
    cp = re.sub(r"[^A-Z0-9]", "", str(r.get("plate") or "").upper())
    if cp and cp != plate:
        return None, f"the card read is plate {cp} ({m})"
    j = r.get("jev") if isinstance(r.get("jev"), dict) else {}
    if j.get("rcModel") is False or str(j.get("rcModel")).strip().lower() in ("no", "false", "n"):
        return None, f"Jev: the card does not show this model ({m})"
    return m, None


def rc_auto(b, plates, dup):
    """6 (2026-12-06, the RC read by hand was ~1 min of every batch before the 照片命名台 could go out): rc_api.py reads the RC
    pages intake just wrote -> meta_rc.json -> the photo model starts by itself. rc_api.py is a script (it runs on import and
    gets its own key from the Keychain), so it is started as its own process and only its result file is read."""
    if os.environ.get("RC_AUTO", "1") == "0":
        return
    todo = [p for p in plates if p not in dup]
    if not todo:
        return
    mf = os.path.join(b, "meta_rc.json")
    try: meta = {p: v for p, v in json.load(open(mf)).items() if isinstance(v, str) and v.strip()}   # entries written by hand stay
    except Exception: meta = {}
    hand = {}
    need = [p for p in todo if p not in meta]
    for p in list(need):
        if not os.path.exists(os.path.join(b, "rc", f"{p}_1.png")):
            hand[p] = "no PDF page"; need.remove(p)
    if need:
        cf, of = os.path.join(b, "rc_cases.json"), os.path.join(b, "rc_api.json")
        json.dump([{"plate": p, "chosen": ""} for p in need], open(cf, "w"))
        t0 = time.time(); why = ""
        try:
            r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "batch", "rc_api.py"), os.path.join(b, "rc"), cf, of],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=float(os.environ.get("RC_TIMEOUT", "240")))
            if r.returncode != 0:
                why = hide(((r.stderr or r.stdout or "").strip().splitlines() or ["exit %d" % r.returncode])[-1])
        except subprocess.TimeoutExpired:
            why = "no answer in time"
        except Exception as e:
            why = hide(e)
        try: res = json.load(open(of))
        except Exception: res = {}
        if why:
            print(f"RC AUTO: rc_api.py did not finish ({why})")
        for p in need:
            txt, no = rc_text(p, res.get(p) if isinstance(res, dict) else None)
            if txt:
                meta[p] = txt
                j = res[p].get("jev") if isinstance(res[p].get("jev"), dict) else {}
                print(f"RC {p}: {txt}" + ("" if j and not j.get("err") else "   (Jev did not check it)"))
            else:
                hand[p] = no
        print(f"RC AUTO: {len(need) - sum(1 for p in need if p in hand)}/{len(need)} read in {time.time() - t0:.0f} s")
    if meta:
        json.dump(meta, open(mf, "w"), indent=1, ensure_ascii=False)
    for p in todo:
        if p in hand:
            print(f"RC BY HAND: {p}   ({hand[p]})")
    if hand:
        print(f"-> read these RC pages ({os.path.join(b, 'rc')}), add them to {mf}, then run:  {model_cmd(b)}")
        return
    # 2026-11-04 (phase_a step 2): the photo model is never run again over rows that are there, the user may be naming on the page
    if any(os.path.exists(os.path.join(b, "report", f"rows_{p}.json")) for p in meta):
        print(f"PHOTO MODEL not started: rows are already there in {os.path.join(b, 'report')} (never run again over the user's names)")
        return
    extra = [p for p in meta if p not in todo]   # photos.py model runs every plate in the file
    if extra:
        print(f"PHOTO MODEL not started: {mf} holds other plates ({', '.join(extra)}) -> check it, then run:  {model_cmd(b)}")
        return
    try:
        lf = os.path.join(b, "photo_model.log"); log = open(lf, "w")
        pr = subprocess.Popen([sys.executable, os.path.join(REPO, "tools", "batch", "photos.py"), "model", b], env={**os.environ, "META": mf},
                              stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        try: open(os.path.join(b, "photo_model.pid"), "w").write(str(pr.pid))   # phase_a step 2 waits for THIS model, never starts a second one over it
        except (OSError, AttributeError): pass
        tl(b, "photo_model_start")
        print(f"PHOTO MODEL started (log {lf}) -> when it says NAMING PAGE BUILT: publish report/naming.html")
    except Exception as e:
        print(f"PHOTO MODEL not started ({hide(e)}) -> run:  {model_cmd(b)}")


def start_page_index(b):
    """5 Jev page triage (v2) in the background -> <batch_dir>/page_index.json (playbook 01). Never blocks or breaks intake."""
    try:
        log = open(os.path.join(b, "page_index.log"), "w")
        subprocess.Popen([sys.executable, os.path.join(REPO, "tools", "batch", "page_index.py"), b],
                         stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        print(f"page_index.py started in background -> {os.path.join(b, 'page_index.json')} (log page_index.log)")
    except Exception as e:
        print("page_index.py not started (read pages by hand):", e)


def start_step1(b, plates):
    """7 step-1 readers in the background (step1_auto.py waits for page_index.json itself). Never blocks or breaks intake."""
    if os.environ.get("STEP1_AUTO", "1") == "0" or not plates:
        return
    try:
        log = open(os.path.join(b, "step1.log"), "w")
        subprocess.Popen([sys.executable, os.path.join(REPO, "tools", "batch", "step1_auto.py"), b] + plates, env={**os.environ, "STEP1_WAIT": "1"},
                         stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        print(f"STEP1 readers started in background for {' '.join(plates)} -> data/<PLATE>.json (log step1.log)")
    except Exception as e:
        print("step1_auto.py not started (launch the reading agents by hand):", e)


if __name__ == "__main__":
    main()
