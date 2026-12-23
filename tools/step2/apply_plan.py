"""apply ~/mrm-bot/s2/final_plan_<P>.json in Merimen: tick -> misc -> snapshot -> details -> manual -> estfill -> qty/cmt -> fillempty
(every step skips what is already there). APPLYALL=1 (default off): ONE script / ONE tab per case instead (applyall.mjs, two stages);
a case whose read-back is not clean falls back to the chain above. 2026-12-22: when ONLY conditions / quantities / comments did not
stick there, just those are set again (short_repair) instead of the whole chain. The photo names changed after the parts were ticked:
what only the earlier plan needed is taken off first (replan.py; the website worker only)."""
import json,subprocess,sys,os,time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'batch'))
from mrm import run as mrm_run, safe, wait_login, close_tabs_if_alone, old_select_parts_copies, OLD_COPIES_FIX
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import side_guard
import manual_prices
import hinge_cmt
import labour_table
import tick_check
import cmt_verify
import replan
B=os.environ.get("BATCH_DIR", os.path.dirname(os.path.abspath(__file__))); H=os.path.expanduser('~/mrm-bot')
ids={l.split()[0]:l.split()[1:] for l in open(B+'/ids.txt') if l.strip()}
# write every case of this batch into extmap ONCE, merged with the file (batch 7: two apply runs each wrote their own copy
# and the second one wiped the first one's cases -> estfill printed "est []" for 3 cases)
# 2026-12-02: the website worker runs several cases at once -> read-merge-write under a file lock and swap the file in whole
# (two runs never drop each other's case, estfill.mjs never reads half a file)
def _merge_ext():
    import fcntl,tempfile
    f=H+'/extmap_b4.json'
    with open(f+'.lock','a') as lk:
        fcntl.flock(lk,fcntl.LOCK_EX)
        ext=json.load(open(f)) if os.path.exists(f) else {}
        ext.update({p:{'cid':v[0],'extid':v[1]} for p,v in ids.items()})
        fd,tmp=tempfile.mkstemp(dir=H,prefix='.extmap.')
        try:
            with os.fdopen(fd,'w') as o: json.dump(ext,o)
            os.chmod(tmp,0o644); os.replace(tmp,f)
        except BaseException:
            try: os.remove(tmp)
            except OSError: pass
            raise
_merge_ext()
import re
# The worker's second run of these names (PASS_UNSURE=1, mac_run): a press Merimen did not confirm the first time either. It is said and passed
# (owner 2026-12-06: "try for 1 time only, if can't then just pass"): the case goes on with what the pages show. Never passed: a page that is not
# there, or a Save after which no part is ticked. Nothing of the plan would be in Merimen then, and the worker puts the job back (review 2026-12-23).
# "kept none of the new ticks": parts were ticked before this run (changed photo names, a person), and the new ones did not stay: a lost Save or
# parts Merimen never keeps look the same. Put back once, then passed: they become manual rows
UNSURE=re.compile(r'STOP: (?:Apply & Submit|Next did not reach|applyall Select Parts not confirmed|Select Parts kept none)')
PASSED=set()
def passing(): return os.environ.get('PASS_UNSURE')=='1'
def nostop(p,line):
    """review rounds 4-17: a Select Parts save not confirmed. True: the plate gets nothing more (no estimate steps, no finish.py). False: passed
    (above). The worker shows its own sentence; on the owner's own runs the fix is printed with it."""
    if passing() and UNSURE.match(line):
        PASSED.add(p); print(f'NOTE {p} Select Parts was not confirmed twice, the worker went on: check the parts and labour before submitting ({line[6:]})'[:390],flush=True); return False
    print(p,line,flush=True); NO_NEXT.add(p)
    if os.environ.get('MRM_WORKER')!='1':
        print(f"  {p} -> fix: run apply_plan.py again for {p} (nothing after Select Parts was written, finish.py was skipped); if it stops "
              f"again, tick Select Parts and press Save, each Apply & Submit and Next by hand, then fill the estimate by hand (playbook 07, 08), then run finish.py for {p}",flush=True)
    return True
def run(*a,log=None,env=None):
    o=safe(*a,env=env)   # waits for the user's relogin and retries if Merimen logged out
    if log: open(log,'w').write(o)
    return o
def pair_rule(p,P):
    """user 2026-11-04: Headlamp Panel <side> and Fender Inner <side> go together — either one picked -> pick the other, same side.
    Fender Inner in the catalogue = Fender Front Inner / Fender Front Inner Upper / Fender Front Inner Reinforcement (first that exists)."""
    cf=f'{H}/s2/cat_{p}.json'
    try: mk=json.load(open(B+'/meta.json')).get(p,'')
    except Exception: mk=''
    if not os.path.exists(cf) or not mk.upper().startswith('PERODUA'): return   # Fender Inner is a Perodua part (other makes: Front Panel Assembly)
    names=side_guard.part_names(json.load(open(cf))); cat={}; got={side_guard.base_name(n) for v,n in names.items() if v in P['CP']}
    for v,n in sorted(names.items(),key=lambda x: '[' in x[1]): cat.setdefault(side_guard.base_name(n),v)   # of several variants the one without a [bracket], else the first
    for sd in ('LH','RH'):
        hp=[f'Headlamp Panel {sd}',f'Front Panel Radiator Support {sd}'];   # CEW7805/JSF901: Headlamp Panel photo = Front Panel Radiator Support
        fi=[f'Fender Front Inner {sd}',f'Fender Front Inner Upper {sd}',f'Fender Front Inner Reinforcement {sd}']
        if any(x in got for x in hp+fi):
            for grp in (hp,fi):
                if not any(x in got for x in grp):
                    x=next((x for x in grp if x in cat),None)
                    if x: P['CP'].append(cat[x]); got.add(x); print(p,'pair rule: added',x)
def _rows(c,e):
    """rows.mjs, parsed (its output is not always plain JSON: finish.py rows()). None = not read after 3 tries, [] = read: the estimate shows no row."""
    R=side_guard.read_rows(lambda: run('rows.mjs',c,e,'session_base.txt'))
    if R is None: print('rows.mjs gave no rows for',c,flush=True)
    return R
def _manual_names(R): return {manual_prices.norm(x[4] or x[0]).lower() for x in R or [] if len(x)>5 and x[5]=='manual'}
NO_NEXT=set()   # plates whose Next ("Save & Edit Estimates") did not go through: finish.py must not write on them either
NO_ROWS={}   # plate -> why its estimate cannot be called done: no row on it at the end of this run, or nobody could read them (review 2026-12-23)
LOOKED=set()   # plates whose manual rows were priced against the page in this run: another price there now is no person's (finish.py, manual_prices.settle)
def _selcheck(c,e,p):
    """selcheck.mjs: what is ticked now + planned items on the page that are not ticked (read-only). None when unreadable."""
    for _ in range(2):
        o=run('selcheck.mjs',c,e,'session_base.txt',f'{H}/s2/apply_{p}.json')
        for l in reversed(o.splitlines()):
            if l.startswith('{'):
                try: return json.loads(l)
                except ValueError: break
        __import__('time').sleep(2)
    return None
def off_of(P):
    """tickall.mjs' T.OFF: what only the earlier photo names needed (replan.py), when there is something."""
    return {'OFF':P['_off']} if any((P.get('_off') or {}).values()) else {}
def _tickall(p,c,e,T,name):
    """One tickall.mjs run on a retry / untick file: its STOP line, or a STOP when it printed no "at" line (Save not confirmed)."""
    json.dump(T,open(f'{H}/s2/{name}_{p}.json','w'))
    o=run('tickall.mjs',c,e,'session_base.txt',f'{H}/s2/{name}_{p}.json',log=f'{H}/s2/{name}_{p}.log')
    ts=[l.strip() for l in o.splitlines() if l.strip().startswith('STOP')]
    if not ts and not any(l.startswith('at ') for l in o.splitlines()): ts=['STOP: tickall.mjs gave no result (Save not confirmed)']
    return o,(ts[0] if ts else None)
def untick_on(env=None):
    """UNTICK_THATCHAM (default on, owner 2026-12-06 "all automated"): untick Thatcham's N labour for a door / windscreen no photo
    asks for. Playbook 07 says an untick on dsp_selection may not stick (Apply & Submit adds it back): the gate run decides; off =
    no untick Save at all, the labour stays and the `STILL TICKED (untick off)` note tells the person (review rounds 12, 14)."""
    return (env if env is not None else os.environ).get('UNTICK_THATCHAM','1').strip().lower() not in ('0','off','no')
def auto_manual(p,P,C,cp,gone):
    """Owner 2026-12-06 ("all automated"): the planned parts (CP) not kept on / not on Select Parts become manual estimate rows
    (tick_check.manual_rows), added to P['manual'] before the details page. Both paths call it (tick_readback, applyall between its
    stages); P['_auto'] keeps the rows of an earlier call (applyall's sel stage before the old chain's fallback), so automan_<P>.json,
    which mac_run's landing check reads, always lists every auto row of this run. A part with no catalogue name is printed, never
    dropped silently. MANUAL_PRICES off (rollback only): an auto row has no price from anywhere -> a PRICE CHECK line per row."""
    auto=P.setdefault('_auto',{'items':[],'manual':[],'gone':[]})
    cp=[i for i in cp if i not in auto['items']]   # review round 23: a part that is an auto row already is no second row / note
    copies,dups=[],[]
    rows,skipped=tick_check.manual_rows(cp,C or {},P,copies,dups)
    P.setdefault('manual',[]).extend(rows)
    # 'items' = the parts that ARE manual rows now (a new row, or already a manual row of the plan); a skipped part (no name) is not
    # one, so a re-apply ticks it again (prev_auto) and it is reported again (review round 11)
    auto['items']+=[i for i in cp if i not in auto['items'] and i not in skipped and i not in copies and i not in dups]; auto['manual']+=rows; auto['gone']+=[g for g in gone if g not in auto['gone']]
    if skipped: print(p,'AUTO MANUAL ROW NOT ADDED (no name in the catalogue file, left out):',json.dumps(skipped),flush=True)
    # review round 12 (playbook 07 "Same catalogue item needed twice"): the plan's manual copy is on the estimate, the catalogue row
    # is not: one of the two planned rows is missing -> a note, never silent
    if copies: print(p,'AUTO MANUAL ROW NOT ADDED (the plan already has a manual copy row of this name; the catalogue row did not stay ticked, so only one of the two rows is on the estimate):',json.dumps(copies),'->',json.dumps(tick_check.names(copies,C)),flush=True)
    # review rounds 22-23: two parts of one name are never one silent row: the second is a note (the person adds or checks it)
    if dups: print(p,'AUTO MANUAL ROW NOT ADDED (same name as another auto row of this case; the row is on the estimate once, check the qty / add the second part):',json.dumps(dups),'->',json.dumps(tick_check.names(dups,C)),flush=True)
    made=[i for i in cp if i not in skipped and i not in copies and i not in dups]   # review round 24: only the parts that became rows
    if rows: print(p,'AUTO MANUAL ROWS (not kept on / not on Select Parts):',json.dumps(made),'->',json.dumps([m[1] for m in rows]),flush=True)
    if rows and not manual_prices.on():
        for r in rows: print(f"PRICE CHECK {p} {r[1]}: no price from the plan (MANUAL_PRICES is off): type its price before submitting",flush=True)
    if rows and P.get('_priced'): P['_priced']=False   # rows made after applyall's det stage failed: the old chain prices again
    # review round 10: also with only gone CPs (no row: already a manual row of the plan, or no name), so mac_run's landing check
    # takes them out of the box count; 'plan' ties the file to this plan for a re-apply (one(): prev_auto)
    if auto['manual'] or auto['gone']: json.dump({**{k:auto[k] for k in ('items','manual','gone')},'plan':P.get('_hash',''),'file':P.get('_file','')},open(f'{H}/s2/automan_{p}.json','w'))
    else:
        try: os.remove(f'{H}/s2/automan_{p}.json')
        except OSError: pass
def prev_auto(p,P):
    """Review round 10: a re-apply of the SAME plan (Try again put back by itself, or a fallback) must not tick again a part an
    earlier run already turned into a manual row: Merimen may keep the tick this time and the part is then billed twice (catalogue
    row + manual row). The earlier automan_<P>.json of this plan (same 'plan' hash) -> those parts come out of the ticks, their
    manual rows stay in the plan (addparts skips rows already on the estimate), and P['_auto'] carries them on."""
    try: am=json.load(open(f'{H}/s2/automan_{p}.json'))
    except (OSError,ValueError): return
    if not P.get('_hash') or am.get('plan')!=P['_hash']: return
    items={i[3:] for i in am.get('items') or [] if str(i).startswith('CP ')}
    if not items: return
    P['CP']=[v for v in P.get('CP') or [] if v not in items]
    have={str(m[1]).lower() for m in P.get('manual') or [] if len(m)>1}
    P.setdefault('manual',[]).extend([m for m in am.get('manual') or [] if len(m)>1 and str(m[1]).lower() not in have])
    P['_auto']={'items':list(am.get('items') or []),'manual':list(am.get('manual') or []),'gone':list(am.get('gone') or [])}
    # review round 16: a note like auto_manual's line (`AUTO MANUAL ROWS (`), so the re-run's ready event still lists them
    print(p,'AUTO MANUAL ROWS (of the earlier run, kept, not ticked again):',json.dumps(sorted(items)),'->',json.dumps([m[1] for m in am.get('manual') or [] if len(m)>1]),flush=True)
def tick_readback(p,c,e,o,P=None,C=None):
    """After tickall (2026-12-06 Mac live test): read Select Parts back, tick once more what did not stick, read again.
    Owner 2026-12-06 ("all automated", no hand step in Merimen): a part that still does not stick, or is not on Select Parts,
    becomes a manual estimate row (auto_manual, added to P['manual'] before addparts; a misc is a printed line); the N labour Thatcham ticked for a
    door / windscreen no photo asks for is unticked (one more Save), and with it what only the earlier photo names needed and is still
    ticked. Labour Merimen takes off = a note. A Save that did not land
    (nothing of any kind ticked, or not one of the new ticks), or a page that cannot be read (after the tick or the untick Save) = a STOP (nostop;
    the worker puts the job back). False = stop."""
    P=P if P is not None else {}
    bare=(C or {}).get('cat')==[]   # a model without a catalogue: its page has no part box, only labour and misc, and it is loaded (selcat2.mjs)
    boxes=lambda s: bare or s.get('n')!=0
    b4=replan.before(o); st=_selcheck(c,e,p); twice=False
    def now():   # what is ticked now, for replan.py
        s=(st or {}).get('sel') or {}
        return {'CP':(st or {}).get('cp',P.get('CP')) or [],'N':s.get('CL') or [],'R':s.get('CLR') or [],'CM':s.get('CM') or []}
    def kept_none():
        """Review 2026-12-23: with ticks from before this run on the page, a lost Save never shows as "nothing is ticked". Then not one of the boxes this
        run had to change (two or more: one alone may be one Merimen never keeps) shows its new state. -> the plan's new boxes, else []"""
        new=[f'{k} {x}' for k in replan.KINDS for x in P.get(k) or [] if x not in (b4.get(k) or []) and f'{k} {x}' not in (st.get('gone') or [])]
        n,out=now(),replan.common(P.get('_off'),b4)
        took=[m for m in new if m not in (st.get('miss') or [])]+[x for k in replan.KINDS for x in out[k] if x not in n[k]]
        return new if new and any(b4.values()) and not took and len(new)+sum(map(len,out.values()))>1 else []
    # review round 16: the lost-Save rule on the FIRST read-back, before any re-tick: a re-tick that lands would hide a lost Save
    # (labour never saved, reported as "Merimen took it off"), and it is one more Save after one that did not land (PR 251)
    s1=(st or {}).get('sel') or {}
    if st is not None and s1.get('btns') and boxes(st) and not any(s1.get(k) for k in ('CP','CL','CLR','CM')):
        try: tk0=[int(x) for x in re.search(r"ticked (\d+)\|(\d+)\|(\d+)\|(\d+)",o).groups()]
        except AttributeError: tk0=[]
        if any(tk0):
            nostop(p,"STOP: Select Parts Save did not keep the ticks (nothing ticked after Save, before any re-tick)"); return False
    # only a part or misc box is ticked again: labour Merimen took off comes off again (tick_check), and a second tickall on an
    # N/R label could swap which column stays ticked; every extra Save is one more Thatcham round
    # review round 17: only on a loaded Select Parts (buttons and part boxes); else the STOP below, with no extra Save
    none=kept_none() if st and s1.get('btns') and boxes(st) else []
    if st and s1.get('btns') and boxes(st) and (none or any(m.startswith(('CP ','CM ')) for m in st.get('miss') or [])):
        print(p,'not ticked after save 1:',json.dumps(st['miss']),flush=True)
        # the retry file holds only the missing parts / misc: labour is never clicked a second time (N/R column swap). After a lost Save the whole
        # plan goes again: none of its labour is there, so no box can swap its column, and the new labour was never saved (review 2026-12-23)
        mv=lambda k:[m[len(k)+1:] for m in st['miss'] if m.startswith(k+' ')]
        T={k: P.get(k) or [] for k in replan.KINDS} if none else {'CP':mv('CP'),'N':[],'R':[],'CM':mv('CM')}
        # 'OFF' again: a Save that lost the new ticks may have lost the unticks too (what Thatcham needs it adds again)
        o2,ts=_tickall(p,c,e,{**T,**off_of(P)},'apply2'); twice=True
        if ts and nostop(p,ts): return False
        o=o2   # the lost-Save check below counts the boxes of the last tickall
        st=_selcheck(c,e,p)
    sel=(st or {}).get('sel') or {}
    if st is None or not sel.get('btns'):   # no Next / Save on the page: Select Parts did not load (logout, slow page), round 16
        nostop(p,"STOP: selcheck.mjs gave no result or Select Parts did not load (the ticks after Save could not be read back)"); return False
    if (P.get('CP') or P.get('CM')) and not boxes(st):   # review round 15 (round 18: a misc-only plan too): buttons but no part box at all = not the case's Select Parts (as applyall)
        nostop(p,"STOP: Select Parts did not load (no part boxes on the page after Save)"); return False
    new=[m for m in kept_none() if m.startswith('CP ')] if twice else []
    # no part was ticked before and two or more are new: as the empty page above, a later slow Save would bill parts that are manual rows by then
    how='Save did not keep the ticks' if len(new)>1 and not b4.get('CP') else 'kept none of the new ticks'
    if new and nostop(p,f'STOP: Select Parts {how} ({len(new)} new part(s) not ticked after two Saves)'): return False
    lines,cp=tick_check.readback_lines(p,st)
    for l in lines: print(l,flush=True)
    # review round 11: plan boxes were on the page (tickall counted them) but none of a kind is ticked now -> that Save did not land.
    # Labour alone empty is Merimen taking it off (printed above as LABOUR NOT TICKED), not a lost Save.
    try:
        tk=[int(x) for x in re.search(r"ticked (\d+)\|(\d+)\|(\d+)\|(\d+)",o).groups()]
        lost=[k for k,n in zip(('CP','CL','CLR','CM'),tk) if n>0 and not sel.get(k)]
    except AttributeError: lost=[]
    # owner 2026-12-06 (all automated) + review round 9: the same rule as applyall's: a lost Save = nothing of any kind ticked now. Every
    # planned part off while labour / misc stayed ticked is no lost Save: those parts become manual rows below, like applyall's
    if lost and not any(sel.get(k) for k in ('CP','CL','CLR','CM')):
        nostop(p,f"STOP: Select Parts Save did not keep the ticks ({', '.join(lost)} empty after Save)"); return False
    auto_manual(p,P,C,cp,[m[3:] for m in (st.get('gone') or []) if m.startswith('CP ')])
    un=side_guard.labour_to_untick(sel.get('CL'),side_guard.names_for(B,p,H),P.get('N') or [],side_guard.cp_labels(H,p))
    if un and not untick_on():   # review round 14: switch off -> the labour stays, but the person is told (a note)
        print(p,'THATCHAM LABOUR STILL TICKED (untick off):',json.dumps(un),flush=True); un=[]
    # 2026-12-22: a tick only the earlier photo names needed that is still there after one Save goes once more, in this same Save
    stay=replan.common(P.get('_gone'),now()); keep=replan.minus(replan.minus(now(),stay),{'N':un})
    if un or (any(stay.values()) and not twice):   # owner 2026-12-06: Thatcham's N labour for a door / windscreen with no photo is unticked here, not by a person
        o3,ts=_tickall(p,c,e,{'CP':[],'N':[],'R':[],'CM':[],'UN':un,**({'OFF':stay} if any(stay.values()) else {})},'untick')
        # review round 13: a STOP of the untick run is a STOP, as on applyall's path (PR 251: no further Select Parts Save or
        # Thatcham press after a Save that was not confirmed; gonext would be both). The worker then runs it once more by itself
        if ts and nostop(p,ts): return False
        st3=_selcheck(c,e,p); sel3=((st3 or {}).get('sel') or {})
        if st3 is None or not sel3.get('btns'):   # the untick Save could not be read back: the same STOP as after the tick Save
            nostop(p,"STOP: selcheck.mjs gave no result or Select Parts did not load (the untick after Save could not be read back)"); return False
        if (P.get('CP') or P.get('CM')) and not boxes(st3):   # round 19: a misc-only plan too (as the first read-back)
            nostop(p,"STOP: Select Parts did not load (no part boxes on the page after the untick Save)"); return False
        if any(keep.values()) and not any(sel3.get(k) for k in ('CP','CL','CLR','CM')):   # review round 10: the lost-Save rule after the untick Save too
            nostop(p,"STOP: Select Parts Save did not keep the ticks (nothing ticked after the untick Save)"); return False
        # review round 15: a planned part the untick Save dropped becomes a manual row too (never a silent drop)
        cp3=[m for m in (st3.get('miss') or []) if m.startswith('CP ') and m not in cp]
        if cp3: auto_manual(p,P,C,cp3,[])
        left=[l for l in un if l in (sel3.get('CL') or [])]
        if [l for l in un if l not in left]: print(p,'THATCHAM LABOUR UNTICKED:',json.dumps([l for l in un if l not in left]),flush=True)
        if left: print(p,'THATCHAM LABOUR STILL TICKED (Merimen kept it):',json.dumps(left),flush=True)
        st,sel=st3,sel3
    open(f'{H}/state/sel_{p}_mine.json','w').write(json.dumps(sel))
    P['_now']=now()
    return True
def price_manual(p,c,e,P,C,rows=None):
    if P.get('_priced'): return   # applyall priced them before its det stage failed: the old chain keeps those prices
    P['_priced']=True
    if manual_prices.on() and not (P.get('manual') or P.get('_empty')): manual_prices.apply(P,plate=p,batch=B,case_id=c,model='',rows=[])   # an earlier plan's rows leave the price record
    if P.get('manual') and manual_prices.on():
        # plan #246 A: every manual price is set by code (playbook 08 order), never the agent's; the catalogue rows Merimen priced are
        # on the details page now (copy rows take their twin's price). A price a person should look at is said by finish.py (settle).
        try: model=json.load(open(B+'/meta.json')).get(p,'')
        except (OSError,ValueError): model=''
        pn=side_guard.names_for(B,p,H)
        known=None if pn is None else {manual_prices.base(n).lower() for n in pn}|{manual_prices.base(n).lower() for n in side_guard.part_names(C).values()}
        # rows not read = no copy-row prices: priced without them, one to check, and priced again by the next apply. The same while prices that a
        # broken run moved are not put back: they are other rows' prices
        R0=None if _moved(p,c) else _rows(c,e) if rows is None else rows
        P['_had'],P['_rows']=_manual_names(R0),R0
        manual_prices.apply(P,plate=p,batch=B,case_id=c,model=model,rows=R0 or [],photo_names=known,unread=R0 is None,replaced=P.get('_replaced') or ()); LOOKED.add(p)
    for m in P.get('manual',[]):   # user 2026-11-04: Suspension Crossmember Front / Rear ALWAYS in group 130 Undercarriage
        if re.search(r'suspension crossmember|crossmember.*suspension',m[1],re.I) and m[0]!='130': print(p,'group',m[0],'-> 130 for',m[1]); m[0]='130'
FRESH=[]   # cases applyall.mjs finished cleanly: finish.py / checkall.py reuse its read-back instead of reading Merimen again
def applyall_on(env=None):
    return (env if env is not None else os.environ).get('APPLYALL','0').strip() in ('1','on','yes')
def _applyall_run(p,c,e,stage,log):
    # mrm.run, never safe(): safe() runs a script again on a logout / "reading 'value'" marker in its output (owner runs), and a
    # second applyall would Save Select Parts and press Thatcham again (PR 251). One start, its output logged.
    o=mrm_run('applyall.mjs',c,e,'session_base.txt',f'{H}/s2/applyall_{p}.json',p,env={'STAGE':stage})
    open(log,'w').write(o)
    try: R=json.loads([l for l in o.splitlines() if l.startswith('RESULT ')][-1][7:])
    except (IndexError,ValueError): R={'ok':False,'why':['applyall printed no RESULT line']}
    keep=[l[:220] for l in o.splitlines() if re.match(r'(ticked|thatcham|not ticked|planned but|paint|added|set PDC|comment from|manual copy|manual rows not saved|repair pass|details: prices still|MANUAL COMMENT MISSING)',l) or re.search(r' done',l)]
    print(p,'applyall',stage,' | '.join(keep),flush=True)
    return R
def applyall(p,c,e,P,C):
    """2026-12-06 (Mac live test: 完成 -> estimate done in ~40 s instead of 6.5 min): the whole case in ONE tab (applyall.mjs), behind
    APPLYALL=1. With manual rows priced by code it runs in two stages (Select Parts + Next, then the details page) and prices the rows
    from the rows Next built, as the old chain does. Returns True = saved and the read-back matches the plan (plate in FRESH);
    'stop' = a Select Parts Save was not confirmed, nostop() was called and one() returns; False -> the old chain."""
    t0=time.time()
    T={'CP':P['CP'],'N':P['N'],'R':P['R'],'CM':P.get('CM',[]),'qty':P.get('qty',{}),'delete':P.get('delete',[]),
       'deleted':sorted(side_guard.done_deletes(H,p,P.get('_file'))|side_guard.kept_twins(P.get('delete') or [],side_guard.cp_labels(H,p)))}   # these names only by a row of exactly that text, never the row with a [bracket]
    cm=dict(P.get('cmt') or {})
    if hinge_cmt.rule_on(): cm={k:v for k,v in cm.items() if not hinge_cmt.HINGE.search(k)}   # door hinge comments: finish.py's code rule
    T['cmt']=cm
    # owner 2026-12-06 ("all automated"): Thatcham's N labour for a door / windscreen no photo asks for is unticked in the sel stage,
    # and a part that does not stick (or is not on Select Parts) becomes a manual row between the two stages: always two stages
    T['unNames']=side_guard.thatcham_labour(side_guard.names_for(B,p,H),P.get('N') or [],side_guard.cp_labels(H,p)) if untick_on() else []
    def write():
        T['manual']=P.get('manual',[]); T['codePrices']=manual_prices.on()
        json.dump(T,open(f'{H}/s2/applyall_{p}.json','w'))
    T['manual']=[]; json.dump(T,open(f'{H}/s2/applyall_{p}.json','w'))
    R1=_applyall_run(p,c,e,'sel',f'{H}/s2/applyall_sel_{p}.log')
    sel_lines(p,R1)
    if not untick_on():   # review round 14: switch off -> the Thatcham labour left ticked is a note, as on the old chain
        off=side_guard.labour_to_untick((R1.get('sel') or {}).get('CL'),side_guard.names_for(B,p,H),P.get('N') or [],side_guard.cp_labels(H,p))
        if off: print(p,'THATCHAM LABOUR STILL TICKED (untick off):',json.dumps(off),flush=True)
    if R1.get('stop'):   # a Select Parts Save that was not confirmed: the case stops (PR 251), no fallback Saves
        nostop(p,R1['stop']); return 'stop'
    if not R1.get('ok'):
        print(p,'applyall not clean -> the old chain:',R1.get('why'),flush=True); return False
    # never a hand fix: parts still off / not on the page are manual rows (playbook 07: a catalogue miss is a manual row, never a drop)
    cp=list(R1.get('cpStill') or [])+[m for m in R1.get('notOnPage') or [] if m.startswith('CP ') and m not in (R1.get('cpStill') or [])]
    auto_manual(p,P,C,cp,[m[3:] for m in R1.get('notOnPage') or [] if m.startswith('CP ')])
    price_manual(p,c,e,P,C); write()
    R=_applyall_run(p,c,e,'det',f'{H}/s2/applyall_det_{p}.log'); R['sel']=R1.get('sel') or {}
    side_guard.note_exact_deletes(H,p,P.get('_file'),R.get('deleted') or [])   # before finish.py or the old chain looks at the plan's deletes again
    if not R.get('ok') and short_repair(p,c,e,P,R): det_lines(p,R); return True
    if not R.get('ok') or not R.get('rows'):   # no rows to reuse = nothing finish.py / checkall.py could trust
        print(p,'applyall not clean -> the old chain:',R.get('why') or ['no rows in RESULT'],flush=True); return False
    det_lines(p,R); price_note(p,P,R['rows'])
    for n in ('mine','now'): json.dump(R.get('sel') or {},open(f'{H}/state/sel_{p}_{n}.json','w'))
    json.dump(R['rows'],open(f'{H}/state/rows_{p}_now.json','w'))
    # locked rows "(readonly)" never count as empty (applyall's ok, emptycond / fillempty on the old chain): not handed to checkall
    json.dump({'t':time.time(),'cmt':R.get('cmt') or [],'empty':[x for x in R.get('empty') or [] if not str(x).endswith('(readonly)')],'total':R.get('total'),'priceOff':R.get('priceOff')},open(f'{H}/state/fresh_{p}.json','w'))
    if _plan_manual(P).get('manual') and manual_prices.on() and R['rows']: manual_prices.missing_after_apply(_plan_manual(P),R['rows'],plate=p)
    print(p,f'applyall done in {time.time()-t0:.0f} s',flush=True)
    FRESH.append(p); return True
def _plan_manual(P):
    """Review round 24: the plan's own manual rows only, for the "not on the estimate" line: an auto row that is not there is said by
    mac_run's landing check (automan_<P>.json, "did not fully land")."""
    am=(P.get('_auto') or {}).get('manual') or []
    return {**P,'manual':[m for m in P.get('manual') or [] if m not in am]}
def det_lines(p,R):
    """Review 2026-12-22: what the details stage could not do, one line each with the plate (mac_run: a note on the ready event). Not
    printed when the old chain runs after it: its own scripts set all of it again and say what is left."""
    for k in R.get('noRow') or []: print(p,'no row for:',k,flush=True)
    if R.get('miscOff'): print(p,'MISC PRICE NOT SET:',json.dumps(R['miscOff']),flush=True)
    if R.get('naOff'): print(p,'MANUAL PRICE NOT SET:',json.dumps(R['naOff']),flush=True)   # a row with no catalogue price that a new row moved, as add_rows() says it
def price_note(p,P,rows):
    """A manual row added in this run whose price on the page is not the one the code set: a note (both ways, applyall and the old chain)."""
    off=manual_prices.not_landed(P,rows,P['_had']) if '_had' in P else []
    if off: print(p,'MANUAL PRICE NOT SET:',json.dumps(off),flush=True)
def sel_lines(p,R):
    """applyall's Select Parts read-back, printed like tick_readback: labour Merimen takes off = a note; planned labour not on the
    page = the "planned but not on the page" line; parts still off or not on the page become manual rows (applyall()), misc a line;
    the Thatcham labour untick result."""
    gl=[m for m in R.get('notOnPage') or [] if not m.startswith(('CP ','CM '))]   # parts: manual rows (applyall)
    if gl: print(p,'planned but not on the page:',json.dumps(gl),flush=True)
    cm=list(R.get('miscNotTicked') or [])+[m for m in R.get('notOnPage') or [] if m.startswith('CM ')]
    if cm: print(p,'MISC NOT TICKED (Merimen does not keep / list it, left out):',json.dumps(cm),flush=True)
    if [l for l in (R.get('untick') or []) if l not in (R.get('untickLeft') or [])]: print(p,'THATCHAM LABOUR UNTICKED:',json.dumps([l for l in R['untick'] if l not in (R.get('untickLeft') or [])]),flush=True)
    if R.get('untickLeft'): print(p,'THATCHAM LABOUR STILL TICKED (Merimen kept it):',json.dumps(R['untickLeft']),flush=True)
    if R.get('keptOther'): print(p,'kept the N/R already ticked:',json.dumps(R['keptOther']),flush=True)
    if R.get('labourNotTicked'): print(p,'LABOUR NOT TICKED (Merimen took it off, check):',json.dumps(R['labourNotTicked']),flush=True)
def set_qty(p,c,e,Q):
    o=side_guard.until(lambda: run('setqty.mjs',c,e,'session_base.txt',json.dumps(Q)),r'^set '); print('  qty',o.strip()[-120:])
    if not re.search(r'^set ',o,re.M):   # review r18: setqty did not run to its end (page not loaded, crash): no quantity was set
        for k in Q: print(p,'QTY NOT SET',k,'(setqty did not run)',flush=True)
    for k in re.findall(r'^NOT SET (.+)$',o,re.M): print(p,'QTY NOT SET',k.strip(),flush=True)   # r25: one line each, commas kept   # review r17: a plan quantity that matched no row
def copy_keys(C,manual,rows):
    """2026-11-11 TBH3142: a manual COPY row has the same display name as its catalogue row (Bumper Clips, Door Striker…); a plain name
    key gave BOTH rows the same comment -> setcmt's 'Name#n' keys. `rows()` reads the page, only when a name needs it: 'n' counts the rows
    of that name in PAGE order, and a copy in a lower group stands BEFORE its catalogue row (playbook 07; review 2026-12-22: #1 was
    always taken for the catalogue row and the two comments came out swapped). Copies stand in group order, as finish.py counts them."""
    C=dict(C); own={}
    for m in sorted((m for m in manual if len(m)>1),key=lambda m: int(m[0]) if str(m[0]).isdigit() else 0): own.setdefault(m[1],[]).append(m[4] if len(m)>4 else '')
    own={n:v for n,v in own.items() if n in C and any(x and x!=C[n] for x in v)}
    R=(rows() or []) if own else []
    for n,mine in own.items():
        plain=C.pop(n)
        kinds=[x[5] if len(x)>5 else None for x in R if re.sub(r'\s*\[.*$','',str(x[4] if len(x)>4 and x[4] else x[0])).strip()==n]
        if 'manual' not in kinds: kinds=['catalogue']+['manual']*len(mine)   # rows not read, or no kind on them: as before, the copies come last
        for i,k in enumerate(kinds,1):
            if k!='manual': C.setdefault(f'{n}#{i}',plain)
            elif mine: C.setdefault(f'{n}#{i}',mine.pop(0) or plain)   # a manual row that is not the plan's (a person added it) is left alone
    return C
def typed_stays(p,rows,want,f,was,P,seen):
    """Playbook 07: a quantity (f 'qty') or comment ('cmt') a person typed since the worker last read the rows (seen) is not written over."""
    if not (was and rows): return want
    found={}; out,typed=replan.keep_typed(rows,want,f,was,P,seen,found); replan.note_typed(P.get('_rec'),was,found)
    if typed: print(p,'kept the '+{'qty':'quantity','cmt':'comment'}[f]+' a person typed:',json.dumps(typed),flush=True)
    return out
def set_cmt(p,c,e,P,only=None,rows=None,keep=None):
    """The plan's comments; `only`: just these keys; `rows`: the page's rows when they are known already; `keep`: takes out what must not be written."""
    C={k:v for k,v in P['cmt'].items() if only is None or k in only}
    if hinge_cmt.rule_on():   # plan #246 E: door hinge comments come from code (finish.py), never from the agent
        for k in [k for k in C if hinge_cmt.HINGE.search(k)]: print(p,'hinge comment left to the code rule:',k,'=',C.pop(k))
    C=copy_keys(C,P.get('manual') or [],lambda: _rows(c,e) if rows is None else rows)
    if keep: C=keep(C)
    if not C: return
    json.dump(C,open(f'{H}/s2/cmt_{p}.json','w')); o=side_guard.until(lambda: run('setcmt.mjs',c,e,'session_base.txt',f'{H}/s2/cmt_{p}.json'),lambda o: cmt_verify.landed(C,o)); print('  cmt',[l[:200] for l in o.splitlines() if l.startswith('VERIFY ') or l=='VERIFY'][:1])
    for k in re.findall(r'^NOT SET (.+)$',o,re.M): print(p,'APPLY comment NOT SET',k,flush=True)   # a key that matched no row is never silent
    told=set(k.strip() for k in re.findall(r'^NOT SET (.+)$',o,re.M))
    if not re.search(r'^VERIFY',o,re.M):   # review r19: setcmt did not run to its end (page not loaded, crash): no comment was saved
        for k in C:
            if k not in told: print(p,'APPLY comment NOT SET',k,'(setcmt did not run)',flush=True)
    elif cmt_verify.unread(o):   # review r22: VERIFY NOTLOADED: the page was not read back, so nothing is known either way
        for k in C:
            if k not in told: print(p,'APPLY comment not checked',k,'(the page did not load after Save)',flush=True)
    else:   # review r20: a comment the page does not show after the Save did not land
        for k in cmt_verify.missing(C,o):
            if k not in told: print(p,'APPLY comment NOT SET',k,'(not on the page after Save)',flush=True)
def _moved(p,c):
    """addparts.mjs was cut off after its Save on this case (its record s2/moved_<P>.json): some price boxes still show the price of another row."""
    try: return str(json.load(open(f'{H}/s2/moved_{p}.json'))['cid'])==str(c)
    except (OSError,ValueError,KeyError,TypeError): return False
def _prices_moved(p,o):
    """What addparts.mjs says about the prices its new rows moved. One that did not go back is a note: finish.py looks only at the rows with a catalogue price."""
    for l in o.splitlines():
        if l.startswith('prices put back '): print(p,l[:300],flush=True)
        if l.startswith('PRICE NOT PUT BACK '): print(p,'MANUAL PRICE NOT SET:',l.split(' BACK ',1)[1],flush=True)
def heal(p,c,e):
    """addparts.mjs adds nothing here, it only puts back the prices of its record (review 2026-12-23: the next run took the moved prices for right)."""
    _prices_moved(p,side_guard.until(lambda: run('addparts.mjs',c,e,'session_base.txt',f'{H}/s2/man_{p}.json','heal'),r'^VERIFY'))
def add_rows(p,c,e,M):
    """addparts.mjs: the manual rows the page does not have yet. Started once more when it printed nothing (2026-11-12 batch 11: TCH1133/VGL7278 came
    back 'manual []', the tab closed by another run). It puts back the prices the new rows moved (review 2026-12-22); cut off after its Save it is
    started again only for that, never with the list: a slow Save that lands later would bring its rows twice. -> its "added" line"""
    json.dump(M,open(f'{H}/s2/man_{p}.json','w'))
    o=side_guard.until(lambda: run('addparts.mjs',c,e,'session_base.txt',f'{H}/s2/man_{p}.json','save'),r'^added \d'); _prices_moved(p,o)
    ok=[l for l in o.splitlines() if l.startswith('added ')][:1]
    if ok and not re.search(r'^VERIFY',o,re.M): heal(p,c,e)
    return ok
def fill_and_read(p,c,e,P,fill=True):
    """The last step of both ways: conditions, then the rows as the page shows them -> these rows ([] or None: no row, not read)."""
    NO_ROWS.pop(p,None)
    def fillempty():
        o=side_guard.until(lambda: run('fillempty.mjs',c,e,'session_base.txt'),r'empty left 0\b')
        if os.environ.get('MRM_WORKER')=='1': print('  fillempty',[l.strip()[:80] for l in o.splitlines() if 'empty left' in l][-1:])   # 2026-11-29 website worker: the PDC state after the last fill
    if fill: fillempty()
    R=_rows(c,e); A={**P,'manual':(P.get('_stay') or [])+(P.get('manual') or [])}   # with the earlier plan's rows that are left (take_off)
    if R is not None and manual_prices.on() and P.get('manual'):
        # owner 2026-12-06 / 12-22 (once more by itself, then a line on the case): addparts.mjs adds only the rows the page does not have.
        # Only when the page has fewer manual rows than the plan: a row Merimen stores in other words would be billed twice
        on_page=sum(1 for r in manual_prices.page_rows(R) if r['kind']=='manual')
        if on_page<len(A['manual']) and manual_prices.missing_after_apply(A,R,plate=p,out=lambda l: None):
            P['_added']=add_rows(p,c,e,replan.standing_first(R,A)) or P.get('_added'); fillempty(); R2=_rows(c,e); R=R if R2 is None else R2
        manual_prices.missing_after_apply(_plan_manual(A),R,plate=p)
    side_guard.save_rows(f'{H}/state/rows_{p}_now.json',R)   # a failed read is never written (finish / checkall read the page)
    price_note(p,P,R)
    if _moved(p,c): print(f'NOTE {p} PRICES NOT CHECKED after the manual rows were added (addparts.mjs did not finish)',flush=True)
    if not R and (P.get('CP') or P.get('manual')): NO_ROWS[p]='the rows of the estimate could not be read' if R is None else 'the estimate shows no row'
    return R
def gonext(p,c,e):
    """Next ("Save & Edit Estimates"). Review 2026-12-05: it did not happen -> nothing after it may write on the details page (False)."""
    g=run('gonext.mjs',c,e,'session_base.txt',log=f'{H}/s2/gonext_{p}.log')
    gs=[l.strip() for l in g.splitlines() if l.strip().startswith('STOP')]
    if not gs and not any(l.startswith('at ') for l in g.splitlines()): gs=['STOP: gonext.mjs gave no result (Next not confirmed)']
    return not (gs and nostop(p,gs[0]))
def take_off(p,c,e,P,was,R,lab,seen,b4):
    """2026-12-22: the photo names changed after the parts were ticked. Select Parts holds only the new plan by now (tickall.mjs OFF); here the
    estimate follows (replan.py): the quantities and comments only the earlier plan gave (or finish.py, for a row that stood for both sides),
    then its rows. Deleted once more by itself. A note
    on the case: what is still there or still ticked then, and a row of the earlier plan that a person changed (it is left alone).
    -> (the earlier plan's manual rows that are left, [] = nothing is; None = the record must keep all of the earlier plan, the rows as they are now,
    the manual rows that are left as the page shows them: addparts.mjs knows a row by its name only and took such a one for a row of the new plan)"""
    U=replan.undo(R,was,P)
    if U['qty']: set_qty(p,c,e,U['qty'])
    if U['cmt']: set_cmt(p,c,e,{'cmt':U['cmt']})
    if U['qty'] or U['cmt']: R=_rows(c,e)
    now,name=P['_now'],lambda k: k[1:].rpartition('#')[0]; parts=replan.parts_off(was,P); mans=replan.rows_gone(was,P); found={}
    first,of,typed=replan.leftover(R,was,P,now,lab,seen,found); keys=first; replan.note_typed(P.get('_rec'),was,found)
    for _ in range(2):
        if not keys: break
        o=run('delrow.mjs',c,e,'session_base.txt','|'.join(keys)); print('  delrow',[l[:300] for l in o.splitlines() if l.startswith('deleted rows')][-1:])
        R=_rows(c,e); keys=replan.surplus(R,of)
    left=[name(k) for k in keys]
    if R is None:   # nothing is known to be gone: every row the earlier plan had
        left=[lab.get(v,v) for v in parts if v not in now['CP']]+[m[1] for m in mans]
        if left: left.append('(rows unreadable after the delete)')
    came=[v for v in parts if v in (b4.get('CP') or []) and v not in now['CP']]   # the ticks that were there and are off now; a row Merimen took away with them needs no delete
    off=[n for n in dict.fromkeys([lab.get(v,v) for v in came]+[name(k) for k in first]) if n not in left]
    if off: print(p,'TAKEN OFF (only the earlier photo names needed it):',', '.join(off),flush=True)
    still=replan.common(P['_gone'],now)
    left+=typed+[lab.get(v,v) for v in still['CP']]+['N '+l for l in still['N']]+['R '+l for l in still['R']]+still['CM']
    if left: print(p,'NOT TAKEN OFF (only the earlier photo names needed it; left on the estimate, check before submitting):',json.dumps(left),flush=True)
    if '_had' in P: P['_had']=_manual_names(R)
    # review 2026-12-23: only manual rows are left (Merimen kept them, or a person changed them): the record keeps just those. With both plans in
    # it the same plan once more took off what Thatcham had added for it and a part a person had ticked again
    kind={r.key:r.kind for r in replan.page(R)}; same=lambda n: ' '.join(str(n).split()).lower(); rest=[m for m in mans if same(m[1]) in {same(n) for n in left}]
    only=R is not None and not any(still.values()) and all(kind.get(k)!='catalogue' for k in keys) and {same(n) for n in left}<={same(m[1]) for m in rest}
    stay=[] if R is None else (found.get('rows') or [])+[[name(r.key),r.qty,r.cmt] for r in replan.page(R) if r.key in keys and r.kind!='catalogue']
    return (rest if only else None),R,[['',n,'',q,m] for n,q,m in stay]
SMALL=('empty conditions: ','qty not saved: ','comment not saved: ')   # each is put right by one script on the details page
def short_repair(p,c,e,P,R):
    """2026-12-22: parts, labour, manual rows and paint are saved and read back; only conditions / quantities / comments did not stick ->
    set just those, then read the rows. True = done. The case is NOT put in FRESH: finish.py reads Merimen again.
    A name the plan's qty / cmt do not hold (a manual row's own quantity or comment) is not one setqty / setcmt can set -> False, the old chain."""
    why=[str(w) for w in R.get('why') or []]
    if not why or not all(w.startswith(SMALL) for w in why) or not (R.get('sel') or {}).get('CP'): return False
    q=[w[len(SMALL[1]):] for w in why if w.startswith(SMALL[1])]; t=[w[len(SMALL[2]):] for w in why if w.startswith(SMALL[2])]
    if any(k not in (P.get('qty') or {}) for k in q) or any(k not in (P.get('cmt') or {}) for k in t): return False
    print(p,'applyall: only this did not stick, set again:',json.dumps(why),flush=True)
    for n in ('mine','now'): json.dump(R['sel'],open(f'{H}/state/sel_{p}_{n}.json','w'))
    # review 2026-12-22: only the keys that did not stick, and the rows as applyall read them: the rest is on the page already
    if q: set_qty(p,c,e,{k:P['qty'][k] for k in q})
    if t: set_cmt(p,c,e,P,t,R.get('rows'))
    if not fill_and_read(p,c,e,P,any(w.startswith(SMALL[0]) for w in why)): return False   # the rows could not be read back: nothing proves the case, the old chain
    # the worker's landing check (mac_run _apply_clean) looks for this line, and checks the manual rows against the rows read just now
    print(p,'applyall done after a short repair',flush=True); return True
def one(p):
    c,e=ids[p]
    raw=open(f'{H}/s2/final_plan_{p}.json','rb').read(); P=json.loads(raw)
    # the plan's bytes AND the photo names (review round 12: a revise for changed names can write the same plan bytes, and the
    # earlier auto rows must not come back past the new names' guard); '_file' = the bytes only, for side_guard.cp_labels
    import hashlib; P['_file']=hashlib.sha1(raw).hexdigest()[:16]
    P['_hash']=hashlib.sha1(raw+json.dumps(sorted(side_guard.names_for(B,p,H) or [])).encode()).hexdigest()[:16]
    for k in ('CP','N','R','CM','manual','delete'): P[k]=P.get(k) or []   # a plan file without one of them (or with null): empty, never a crash below
    for k in ('qty','cmt'): P[k]=P.get(k) or {}
    pair_rule(p,P)
    # 2026-11-29 (b13 PPT5678/TDA3796): a planning agent wrote 52155BZ270 for catalogue 52155BZ250 -> tickall skipped it silently.
    # Every CP value must exist in the catalogue; a wrong suffix with ONE catalogue value of the same group + 5-char part root is
    # corrected (printed). Any other unknown code: nothing is applied and the worker has the plan made again, once (mac_run). A plan made
    # again (CP_LEAVE_OUT=1) is applied without that part, which is said on the case (owner 2026-12-22: "never stop and ask user")
    lost=[]
    try:
        CV=[v for v,l,_ in json.load(open(f'{H}/s2/cat_{p}.json'))['cat']]
        for i,v in enumerate(list(P['CP'])):
            if v in CV: continue
            g,_,pn=str(v).partition('@'); m=[x for x in CV if pn and x.split('@')[0]==g and x.split('@',1)[1][:5]==pn[:5] and x not in P['CP']]
            if len(m)==1: print(p,'CP fixed',v,'->',m[0],flush=True); P['CP'][i]=m[0]
            elif os.environ.get('CP_LEAVE_OUT')=='1': lost.append(v)
            # NO_NEXT: finish.py must not write on an estimate this plan was never applied to
            else: print(p,'STOP: CP not in catalogue',v,'candidates',m,flush=True); NO_NEXT.add(p); return
    except (OSError, ValueError, KeyError): pass   # no / unreadable catalogue file: the check is skipped, never a crash of the whole run
    P['CP']=[v for v in P['CP'] if v not in lost]
    # owner 2026-11-30 (NCH5773, playbook 07 "Same side as the photo"): every line needs a photo on the SAME side / end of the car;
    # the rest is taken out here, before anything is ticked, and printed. Then one side-less bumper sensor row = qty 2 + comment.
    try: C=json.load(open(f'{H}/s2/cat_{p}.json'))
    except (OSError,ValueError): C={}
    if labour_table.on():   # plan #246 B: labour N/R from the rules table (playbook 07) + the agent's photo-backed extras / drops
        for n in labour_table.plan_labour(P,C,plate=p,out=lambda l: print(l,flush=True)): print(f"NOTE {p} {n}",flush=True)
    for k,l,why in side_guard.guard(P,C,side_guard.names_for(B,p,H)): print(p,'SIDE GUARD removed',k,l,'-',why,flush=True)
    for l in side_guard.sensor_pairs(P,C): print(p,'sensor',l,'qty 2 +',P['cmt'][l],flush=True)
    for m in P.get('manual') or []:   # 2026-12-22: Merimen shows one space: another spelling looked like a missing row and was added again
        if len(m)<2: continue
        old,m[1]=str(m[1]),' '.join(str(m[1]).split())
        for D in (P.get('cmt') or {},P.get('qty') or {}):   # its comment / qty key ('Name' or 'Name#n') follows the name
            for k in [k for k in D if old!=m[1] and re.fullmatch(re.escape(old)+r'(#\d+)?',k)]: D.setdefault(m[1]+k[len(old):],D.pop(k))
    prev_auto(p,P)
    if lost: auto_manual(p,P,C,['CP '+v for v in lost],[])   # no name in the catalogue: a printed note, the photo stays an ADD? line of the final checks
    # the photo names changed after the parts were ticked (replan.py): what only the earlier plan needed is taken off. The worker only: the
    # owner's own runs keep no record, so nothing is taken off there
    rec=P['_rec']=f'{B}/ticked_{p}.json' if os.environ.get('MRM_WORKER')=='1' else None; was=replan.load(rec); more=replan.changed(was,P) or replan.pairs_old(was,P)
    seen=replan.last_read(f'{H}/state/rows_{p}_now.json',was)   # before this run writes the file
    P['_gone'],P['_off']=replan.gone(was,P),replan.off(was,P); P['_replaced']=[m[1] for m in replan.rows_gone(was,P)]   # manual rows this run takes off
    if more and not (P['CP'] or P.get('manual')):   # the record keeps both plans, so a later plan with parts takes this one's leftovers off
        print(p,'EMPTY PLAN: the new plan has no part, what the earlier photo names put on the estimate is left there',flush=True); more=False; P['_empty']=True; P['_gone']=P['_off']={}
    replan.save(rec,replan.both(was,P))
    def ticks(): json.dump({'CP':P['CP'],'N':P['N'],'R':P['R'],'CM':P.get('CM',[]),**off_of(P)},open(f'{H}/s2/apply_{p}.json','w'))   # parts + labour + misc in ONE save
    ticks(); one_tab=applyall_on() and not more and not passing() and not _moved(p,c)   # applyall.mjs takes nothing off, passes nothing and puts no price back
    if one_tab and applyall(p,c,e,P,C):
        if (r:=replan.load(rec)): replan.save(rec,{**r,'pairs_for':replan._parts(P)})   # what finish.py sets for both sides on one row belongs to these parts
        return
    if (P.get('_auto') or {}).get('items'):
        # review round 11: applyall's sel stage made manual rows of some parts and its det stage failed: the old chain must not tick
        # those parts again (Merimen may keep the tick this time: catalogue row + manual row = billed twice)
        ai={i[3:] for i in P['_auto']['items'] if i.startswith('CP ')}
        P['CP']=[v for v in P['CP'] if v not in ai]; ticks()
    o=run('tickall.mjs',c,e,'session_base.txt',f'{H}/s2/apply_{p}.json',log=f'{H}/s2/apply_{p}.log'); print(p,'tick',[l for l in o.splitlines() if 'ticked' in l][:1])
    # review rounds 9-10: tickall's Save / Thatcham Apply & Submit not confirmed (its STOP line, or no "at" line: node crashed) is a
    # STOP like gonext's: gonext (another save) does not run and nothing more is written; selstate reads the ticks back below
    ts=[l.strip() for l in o.splitlines() if l.strip().startswith('STOP')]
    if not ts and not any(l.startswith('at ') for l in o.splitlines()): ts=['STOP: tickall.mjs gave no result (Save not confirmed)']
    b4=replan.before(o)   # what was ticked before this run goes into the record also when it stops here
    if one_tab: b4=replan.minus(b4,P)   # applyall.mjs' first stage ticked them in this same run
    replan.save(rec,replan.both(was,P,b4))
    if ts and nostop(p,ts[0]): return
    if not tick_readback(p,c,e,o,P,C): return
    replan.save(rec,replan.both(was,P,b4,P['_now']))   # with what Thatcham added; before Next, which can stop too
    if not gonext(p,c,e): return
    if _moved(p,c): heal(p,c,e)   # before anything reads the rows
    # gonext.mjs knows only that the next page came. The estimate itself must show the ticked parts (review 2026-12-23)
    lab=side_guard.part_names(C); R=_rows(c,e); away=lambda: [] if R is None else replan.missing(R,was,P,P['_now'],lab)
    if away():   # a second save of Select Parts can lose a row (playbook 08): Next once more
        if not gonext(p,c,e): return
        R=_rows(c,e)
    on,off={lab[v] for v in P['CP'] if v in lab and v in P['_now']['CP']},set(away())
    # not one of them, and no other catalogue row either (one there = the page may write the names another way: said below); after a passed press
    # also when the rows cannot be read: nothing shows then that it went through
    if on and (p in PASSED if R is None else on==off and (p in PASSED or all(r.kind=='manual' for r in replan.page(R)))):
        nostop(p,'STOP: none of the ticked parts is on the estimate (Next did not go through)'); return
    if off: print(f'NOTE {p} ticked on Select Parts, but not on the estimate after Next was pressed once more: {json.dumps(sorted(off))}'[:390],flush=True)
    if was and R: replan.note_typed(rec,was,replan.typed_since(R,was,P,seen))
    price_manual(p,c,e,P,C,R)
    rest,R,P['_stay']=take_off(p,c,e,P,was,R,lab,seen,b4) if more else (None if P.get('_empty') else [],R,[])
    new=replan.both(was,P,b4,P['_now']) if rest is None else replan.after(was,P,b4,P['_now'])   # not all of it is off: the record keeps both plans, so a later run (other names, or put back) tries again
    if rest: new['manual']=rest+new['manual']
    replan.save(rec,new)
    if R is None: R=P.get('_rows')   # not read above: the rows price_manual() read just now
    if R: P['manual']=replan.standing_first(R,P)
    A=P['_stay']+(P.get('manual') or [])
    if P.get('manual'): P['_added']=add_rows(p,c,e,replan.standing_first(R,{**P,'manual':A}) if R else A)
    for _try in range(2):   # 2026-11-12: 'est []' = estfill died (page closed) -> PDC/misc/paint not set and the total is too low; retry once
        o=run('estfill.mjs',p,'session_base.txt','extmap_b4.json','v'); est=[l[:120] for l in o.splitlines() if 'set PDC' in l or 'PDC filled' in l][:2]
        if any('PDC filled' in l for l in est) and not (_try==0 and ('MISC PRICE NOT SET' in o or 'PAINT NOT SET' in o)): break   # review 2026-12-22, 12-23: a misc price or paint box that did not stick is set once more
    print('  est',est)
    for l in o.splitlines():
        if 'PAINT NOT SET' in l or 'MISC PRICE NOT SET' in l: print(l.strip()[:300],flush=True)   # review r14: a note on the ready event (mac_run)
    if not any('PDC filled' in l for l in est):   # review r17: the details page never loaded twice: conditions, misc and paint were not written
        bad=next((l.strip() for l in o.splitlines() if 'estimate details page did not load' in l),None)   # r18: not the after-Save check
        if not bad and not est: bad='estfill.mjs gave no result ('+next((l.strip() for l in o.splitlines() if l.strip()),'printed nothing')+')'   # review 2026-12-22: a page without an answer (goto over 30 s) printed only its error
        if bad: print(p,'ESTIMATE DETAILS NOT SET:',bad[:160],flush=True)
    T=_rows(c,e) if was and (P.get('qty') or P.get('cmt')) else None
    Q=typed_stays(p,T,P.get('qty') or {},'qty',was,P,seen)
    if Q: set_qty(p,c,e,Q)
    if P.get('cmt'): set_cmt(p,c,e,P,rows=T,keep=lambda K: typed_stays(p,T,K,'cmt',was,P,seen))
    R=fill_and_read(p,c,e,P)
    if P.get('manual'):   # after fill_and_read(), which adds once more what is not there (review 2026-12-23: 'manual []' said "printed nothing" of rows that stood there)
        there={r.name for r in replan.page(R)}; print('  manual',P.get('_added') or (['on the page'] if all(replan._row(m)[0] in there for m in P['manual'] if len(m)>1) else []))

# several cases at once (one tab each). PAR=5 by default; lower it if Merimen gets unstable.
from concurrent.futures import ThreadPoolExecutor
# review round 22: the node scripts run from ~/mrm-bot, this file from the repo. An old copy there has no STOP / "at" contract
# (every save would read as not confirmed, or an old double press pass unchecked): stop before anything is ticked
# (on the worker mac_run checks this first and shows its own check stop; this line serves the owner's own runs)
_old=old_select_parts_copies()
if _old:
    print(f"OLD COPIES: ~/mrm-bot has old copies of {', '.join(_old)}: {OLD_COPIES_FIX}, then run apply_plan.py again",flush=True)
    sys.exit(3)
wait_login(True)
CRASHED=[]
def alone(p):
    """one(); a case that breaks does not keep the other cases of the batch from finish.py (review 2026-12-22). Its traceback is printed as
    Python prints it (mac_run makes it a stop of that case), finish.py leaves it out and this run ends with exit 1. A logout (SystemExit)
    still ends the whole run."""
    import traceback
    try: one(p)
    except Exception: NO_NEXT.add(p); CRASHED.append(p); print(f'{traceback.format_exc()}{p} broke in apply_plan.py: finish.py leaves it out',file=sys.stderr,flush=True)
with ThreadPoolExecutor(int(os.environ.get('PAR', '5'))) as ex:
    list(ex.map(alone, sys.argv[1:]))
close_tabs_if_alone()
# auto-fix + checks + sheet rows (tools/step2/finish.py); FINISH=0 to skip
fin=[p for p in sys.argv[1:] if p not in NO_NEXT]
if os.environ.get('FINISH','1')=='1' and fin:
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),'finish.py')]+fin,env={**os.environ,'FINISH_FROM_APPLY':','.join(x for x in fin if x in LOOKED),'FRESH':','.join(x for x in FRESH if x in fin)})
# review 2026-12-23: an estimate without a row was finished as done. checkall.py writes the rows file when it could read them: then it is no longer true
for p in fin:
    if p in NO_ROWS and side_guard.load_rows(f'{H}/state/rows_{p}_now.json') is None: print(p,'ESTIMATE DETAILS NOT SET:',NO_ROWS[p],flush=True)
if CRASHED: sys.exit(1)
