"""apply ~/mrm-bot/s2/final_plan_<P>.json in Merimen: tick -> misc -> snapshot -> details -> manual -> estfill -> qty/cmt -> fillempty"""
import json,subprocess,sys,os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'batch'))
from mrm import safe, wait_login, close_tabs_if_alone, old_select_parts_copies, OLD_COPIES_FIX
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import side_guard
import manual_prices
import hinge_cmt
import labour_table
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
def nostop(p,line):
    """review rounds 4-17: a Select Parts save not confirmed. The plate gets nothing more (no estimate steps, no finish.py). The worker
    shows its own sentence; on the owner's own runs the fix is printed with it."""
    print(p,line,flush=True); NO_NEXT.add(p)
    if os.environ.get('MRM_WORKER')!='1':
        print(f"  {p} -> fix: run apply_plan.py again for {p} (nothing after Select Parts was written, finish.py was skipped); if it stops "
              f"again, tick Select Parts and press Save, each Apply & Submit and Next by hand, then fill the estimate by hand (playbook 07, 08), then run finish.py for {p}",flush=True)
def run(*a,log=None):
    o=safe(*a)   # waits for the user's relogin and retries if Merimen logged out
    if log: open(log,'w').write(o)
    return o
import re
def pair_rule(p,P):
    """user 2026-11-04: Headlamp Panel <side> and Fender Inner <side> go together — either one picked -> pick the other, same side.
    Fender Inner in the catalogue = Fender Front Inner / Fender Front Inner Upper / Fender Front Inner Reinforcement (first that exists)."""
    cf=f'{H}/s2/cat_{p}.json'
    try: mk=json.load(open(B+'/meta.json')).get(p,'')
    except Exception: mk=''
    if not os.path.exists(cf) or not mk.upper().startswith('PERODUA'): return   # Fender Inner is a Perodua part (other makes: Front Panel Assembly)
    nm=lambda l: re.sub(r"\s*\([^)]*\)\s*$","",re.sub(r"^\S+ \[[^\]]*\] ","",l)).strip()
    cat={nm(l):v for v,l,_ in json.load(open(cf))['cat']}; got={nm(l) for v,l,_ in json.load(open(cf))['cat'] if v in P['CP']}
    for sd in ('LH','RH'):
        hp=[f'Headlamp Panel {sd}',f'Front Panel Radiator Support {sd}'];   # CEW7805/JSF901: Headlamp Panel photo = Front Panel Radiator Support
        fi=[f'Fender Front Inner {sd}',f'Fender Front Inner Upper {sd}',f'Fender Front Inner Reinforcement {sd}']
        if any(x in got for x in hp+fi):
            for grp in (hp,fi):
                if not any(x in got for x in grp):
                    x=next((x for x in grp if x in cat),None)
                    if x: P['CP'].append(cat[x]); got.add(x); print(p,'pair rule: added',x)
def _rows(c,e):
    """rows.mjs, parsed (its output is not always plain JSON: finish.py rows()); [] when it gives nothing after 3 tries."""
    for _ in range(3):
        o=(run('rows.mjs',c,e,'session_base.txt') or '').strip()
        try: return json.loads(o[o.index('['):])
        except ValueError: __import__('time').sleep(3)
    print('rows.mjs gave no rows for',c,flush=True); return []
NO_NEXT=set()   # plates whose Next ("Save & Edit Estimates") did not go through: finish.py must not write on them either
def one(p):
    c,e=ids[p]
    P=json.load(open(f'{H}/s2/final_plan_{p}.json'))
    pair_rule(p,P)
    # 2026-11-29 (b13 PPT5678/TDA3796): a planning agent wrote 52155BZ270 for catalogue 52155BZ250 -> tickall skipped it silently.
    # Every CP value must exist in the catalogue; a wrong suffix with ONE catalogue value of the same group + 5-char part root is
    # corrected (printed), anything else stops this case before ticking.
    try:
        CV=[v for v,l,_ in json.load(open(f'{H}/s2/cat_{p}.json'))['cat']]
        for i,v in enumerate(list(P['CP'])):
            if v in CV: continue
            g,pn=v.split('@',1); m=[x for x in CV if x.split('@')[0]==g and x.split('@',1)[1][:5]==pn[:5] and x not in P['CP']]
            if len(m)==1: print(p,'CP fixed',v,'->',m[0],flush=True); P['CP'][i]=m[0]
            else: print(p,'STOP: CP not in catalogue',v,'candidates',m,flush=True); return
    except OSError: pass
    # owner 2026-11-30 (NCH5773, playbook 07 "Same side as the photo"): every line needs a photo on the SAME side / end of the car;
    # the rest is taken out here, before anything is ticked, and printed. Then one side-less bumper sensor row = qty 2 + comment.
    try: C=json.load(open(f'{H}/s2/cat_{p}.json'))
    except (OSError,ValueError): C={}
    if labour_table.on():   # plan #246 B: labour N/R from the rules table (playbook 07) + the agent's photo-backed extras / drops
        for n in labour_table.plan_labour(P,C,plate=p,out=lambda l: print(l,flush=True)): print(f"NOTE {p} {n}",flush=True)
    for k,l,why in side_guard.guard(P,C,side_guard.names_for(B,p,H)): print(p,'SIDE GUARD removed',k,l,'-',why,flush=True)
    for l in side_guard.sensor_pairs(P,C): print(p,'sensor',l,'qty 2 +',P['cmt'][l],flush=True)
    json.dump({'CP':P['CP'],'N':P['N'],'R':P['R'],'CM':P.get('CM',[])},open(f'{H}/s2/apply_{p}.json','w'))   # parts + labour + misc in ONE save
    o=run('tickall.mjs',c,e,'session_base.txt',f'{H}/s2/apply_{p}.json',log=f'{H}/s2/apply_{p}.log'); print(p,'tick',[l for l in o.splitlines() if 'ticked' in l][:1])
    # review rounds 9-10: tickall's Save / Thatcham Apply & Submit not confirmed (its STOP line, or no "at" line: node crashed) is a
    # STOP like gonext's: gonext (another save) does not run and nothing more is written; selstate reads the ticks back below
    ts=[l.strip() for l in o.splitlines() if l.strip().startswith('STOP')]
    if not ts and not any(l.startswith('at ') for l in o.splitlines()): ts=['STOP: tickall.mjs gave no result (Save not confirmed)']
    if ts: nostop(p,ts[0]); return
    so=run('selstate.mjs',c,e,'session_base.txt'); open(f'{H}/state/sel_{p}_mine.json','w').write(so)
    # review round 11: read-back of tickall's Save on a fresh page. Plan boxes were on the page (tickall counted them) but none is
    # ticked now -> that Save did not land (a late or missed Thatcham dialog): STOP before gonext saves an unticked page
    try:
        tk=[int(x) for x in re.search(r"ticked (\d+)\|(\d+)\|(\d+)\|(\d+)",o).groups()]
        sel=json.loads([l for l in so.splitlines() if l.startswith('{')][-1])
        lost=[k for k,n in zip(('CP','CL','CLR','CM'),tk) if n>0 and not sel.get(k)]
        if not sel.get('btns'): lost=None   # no Next / Save on the page: Select Parts did not load (logout, slow page), round 16
    except Exception: lost=None   # selstate gave nothing readable: not confirmed
    if lost is None: nostop(p,"STOP: selstate.mjs gave no result or Select Parts did not load (the ticks after Save could not be read back)"); return
    if lost: nostop(p,f"STOP: Select Parts Save did not keep the ticks ({', '.join(lost)} empty after Save)"); return
    g=run('gonext.mjs',c,e,'session_base.txt',log=f'{H}/s2/gonext_{p}.log')
    # review 2026-12-05: Next ("Save & Edit Estimates") did not happen -> nothing after it may write on the details page
    gs=[l.strip() for l in g.splitlines() if l.strip().startswith('STOP')]
    if not gs and not any(l.startswith('at ') for l in g.splitlines()): gs=['STOP: gonext.mjs gave no result (Next not confirmed)']
    if gs: nostop(p,gs[0]); return
    if P.get('manual') and manual_prices.on():
        # plan #246 A: every manual price is set by code (playbook 08 order), never the agent's; the catalogue rows Merimen priced are
        # on the details page now (copy rows take their twin's price). Stops are printed as "PRICE STOP <plate> ..." and the case goes on.
        try: model=json.load(open(B+'/meta.json')).get(p,'')
        except (OSError,ValueError): model=''
        pn=side_guard.names_for(B,p,H)
        known=None if pn is None else {manual_prices.base(n).lower() for n in pn}|{manual_prices.base(side_guard.label(l)).lower() for _,l,_ in (C.get('cat') or [])}
        R0=_rows(c,e)   # no page rows = no copy-row prices: a reference price would differ from a run that read them -> recorded stop
        manual_prices.apply(P,plate=p,batch=B,case_id=c,model=model,rows=R0,photo_names=known,
                            stop_all=None if R0 else "the estimate rows could not be read, so no price was set")
    for m in P.get('manual',[]):   # user 2026-11-04: Suspension Crossmember Front / Rear ALWAYS in group 130 Undercarriage
        if re.search(r'suspension crossmember|crossmember.*suspension',m[1],re.I) and m[0]!='130': print(p,'group',m[0],'-> 130 for',m[1]); m[0]='130'
    if P.get('manual'):
        json.dump(P['manual'],open(f'{H}/s2/man_{p}.json','w'))
        for _try in range(2):   # 2026-11-12 batch 11: TCH1133/VGL7278 came back 'manual []' (tab closed by another run) -> retry once
            o=run('addparts.mjs',c,e,'session_base.txt',f'{H}/s2/man_{p}.json','save'); ok=[l for l in o.splitlines() if 'added' in l][:1]
            if ok: break
        print('  manual',ok)
    for _try in range(2):   # 2026-11-12: 'est []' = estfill died (page closed) -> PDC/misc/paint not set and the total is too low; retry once
        o=run('estfill.mjs',p,'session_base.txt','extmap_b4.json','v'); est=[l[:120] for l in o.splitlines() if 'set PDC' in l or 'PDC filled' in l][:2]
        if any('PDC filled' in l for l in est): break
    print('  est',est)
    if P.get('qty'): o=run('setqty.mjs',c,e,'session_base.txt',json.dumps(P['qty'])); print('  qty',o.strip()[-120:])
    if P.get('cmt'):
        # 2026-11-11 TBH3142: a manual COPY row has the same display name as its catalogue row (Bumper Clips, Door Striker…);
        # a plain name key gave BOTH rows the same comment -> use setcmt's 'Name#n' keys (#1 = catalogue row, #2 = the later manual copy).
        C=dict(P['cmt'])
        if hinge_cmt.rule_on():   # plan #246 E: door hinge comments come from code (finish.py), never from the agent
            for k in [k for k in C if hinge_cmt.HINGE.search(k)]: print(p,'hinge comment left to the code rule:',k,'=',C.pop(k))
        for m in P.get('manual',[]):
            if len(m)>4 and m[4] and m[1] in C and C[m[1]]!=m[4]: C[m[1]+'#1']=C.pop(m[1]); C[m[1]+'#2']=m[4]
        json.dump(C,open(f'{H}/s2/cmt_{p}.json','w')); o=run('setcmt.mjs',c,e,'session_base.txt',f'{H}/s2/cmt_{p}.json'); print('  cmt',[l[:200] for l in o.splitlines() if 'VERIFY' in l][:1])
        for k in re.findall(r'^NOT SET (.+)$',o,re.M): print(p,'comment NOT SET',k,flush=True)   # a key that matched no row is never silent
    o=run('fillempty.mjs',c,e,'session_base.txt')
    if os.environ.get('MRM_WORKER')=='1': print('  fillempty',[l.strip()[:80] for l in o.splitlines() if 'empty left' in l][-1:])   # 2026-11-29 website worker: the PDC state after the last fill
    R=_rows(c,e)
    open(f'{H}/state/rows_{p}_now.json','w').write(json.dumps(R))
    if P.get('manual') and manual_prices.on() and R: manual_prices.missing_after_apply(P,R,plate=p)

# several cases at once (one tab each). PAR=5 by default; lower it if Merimen gets unstable.
from concurrent.futures import ThreadPoolExecutor
# review round 22: the node scripts run from ~/mrm-bot, this file from the repo. An old copy there has no STOP / "at" contract
# (every save would read as not confirmed, or an old double press pass unchecked): stop before anything is ticked
# (on the worker mac_run checks this first and shows its own check stop; this line serves the owner's own runs)
_old=old_select_parts_copies()
if _old:
    print(f"OLD COPIES: ~/mrm-bot has old copies of {', '.join(_old)}: {OLD_COPIES_FIX}, then run apply_plan.py again",flush=True)
    sys.exit(3)
wait_login()
with ThreadPoolExecutor(int(os.environ.get('PAR', '5'))) as ex:
    list(ex.map(one, sys.argv[1:]))
close_tabs_if_alone()
# auto-fix + checks + sheet rows (tools/step2/finish.py); FINISH=0 to skip
fin=[p for p in sys.argv[1:] if p not in NO_NEXT]
if os.environ.get('FINISH','1')=='1' and fin:
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),'finish.py')]+fin,env={**os.environ,'FINISH_FROM_APPLY':'1'})
