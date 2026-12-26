# usage: python3 build_report.py <cases.json> <extract.json> <extmap.json> <out_report.json>
import json,re,sys,os,importlib.util
import ipd_code   # 2026-12-26: the IPD code of the station, never the first of the list
# the postcode table (a police-report postcode names its town): website repo = worker/autopilot_worker/my_postcode.py,
# rules repo = tools/batch/my_postcode.py, live ~/mrm-bot = my_postcode.py next to this file (merged 2026-11-30). Missing -> skipped.
_here=os.path.dirname(os.path.abspath(__file__)); MP=None
for _c in (os.path.join(_here,"..","..","worker","autopilot_worker","my_postcode.py"),os.path.join(_here,"..","batch","my_postcode.py"),os.path.join(_here,"my_postcode.py")):
    if os.path.exists(_c):
        _sp=importlib.util.spec_from_file_location("my_postcode",_c);MP=importlib.util.module_from_spec(_sp);_sp.loader.exec_module(MP);break
import datetime;_YEAR=datetime.date.today().year
C=json.load(open(sys.argv[1]));X=json.load(open(sys.argv[2]));E=json.load(open(sys.argv[3]))
def dg(n):
    n=''.join(c for c in str(n) if c.isdigit())
    if len(n)!=12: return "",""
    yy=int(n[:2]);y=2000+yy if 2000+yy<=_YEAR-16 else 1900+yy   # a driver is at least 16 (worker report_spec.nric_dob_gender)
    return f"{n[4:6]}/{n[2:4]}/{y}",("Male" if int(n[-1])%2 else "Female")
def ex(d,on=None):
    # playbook 04: full years of age ON THE ACCIDENT DATE - 18 (worker report_spec.driving_exp); no accident date -> today
    m=re.match(r"(\d{2})/(\d{2})/(\d{4})$",d or "")
    if not m: return "10"
    a=re.match(r"(\d{2})/(\d{2})/(\d{4})$",str(on or ""));t=datetime.date.today()
    ty,tm,td=(int(a.group(3)),int(a.group(2)),int(a.group(1))) if a else (t.year,t.month,t.day)
    age=ty-int(m.group(3))-((tm,td)<(int(m.group(2)),int(m.group(1))))
    return str(max(1,min(age-18,60)))
R={}
for p,c in C.items():
    if p not in E: continue
    af=c["atfault"];cl=c["client"];ac=c["acc"];ve=c["veh"];xv=X[p]["veh"]
    idob,ig=dg(af["driverNric"]);cdob,cg=dg(cl["nric"])
    dn=cl.get("driverName") or cl["name"];dnr=cl.get("driverNric") or cl["nric"];mdob,mg=dg(dnr)
    # playbook 04 (owner 2026-11-29, DCD4004): Insured + Insured Driver take the at-fault DRIVER's police-report address; the policy only fills
    # what it lacks, street and town chosen apart (the report's town first, never a town from another state), each fill said in the output
    if not af.get("driverCity") and af.get("driverPostcode") and MP and (hit:=MP.lookup(af["driverPostcode"])) and (not af.get("driverState") or re.sub(r"\s+darul.*$","",hit[1].strip().lower())==re.sub(r"\s+darul.*$","",af["driverState"].strip().lower())):
        af["driverCity"],af["driverState"]=hit[0],af.get("driverState") or hit[1]; print(p,"| check by hand: insured town from the police report's postcode")
    k="driver" if af.get("driverAddr") else "owner"
    # street and town chosen apart: the police report's town first (even with no street), the policy's only when the report has none, same state
    stn=lambda x:re.sub(r"\s+darul.*$","",(x or "").strip().lower())  # "TERENGGANU" = "Terengganu Darul Iman"
    ds,os_=stn(af.get("driverState")),stn(af.get("ownerState"))
    t="driver" if af.get("driverCity") or not (os_ and af.get("ownerCity")) or (ds and os_ and ds!=os_) else "owner"  # a report city is its town
    if t=="driver" and af.get("driverCity") and not ds and stn(af.get("ownerCity"))==stn(af.get("driverCity")):
        af["driverState"]=af.get("ownerState"); print(p,"| check by hand: insured state from the policy (same town, no state in the police report)")
    o="owner" if t=="driver" else "driver"
    pc=af.get(t+"Postcode") or (af.get(o+"Postcode") if (af.get(t+"City") or "") and (af.get(o+"City") or "").lower()==(af.get(t+"City") or "").lower() else "") or ""  # same town only
    addr=(af.get(k+"Addr") or "-",af.get(t+"State") or "",af.get(t+"City") or "",pc)
    if not pc: print(p,"| check by hand: insured postcode missing")
    if not (addr[1] and addr[2]): print(p,"| STOP: insured state or city missing (police report:",bool(af.get("driverState")),bool(af.get("driverCity")),"policy:",bool(af.get("ownerState")),bool(af.get("ownerCity")),"): fill the state in cases.json, report NOT built"); continue
    if k=="owner" and af.get("ownerAddr"): print(p,"| check by hand: insured address from the policy (no street in the at-fault police report)")
    if not af.get(k+"Addr"): print(p,"| check by hand: insured street missing in both the police report and the policy")
    if t=="owner": print(p,"| check by hand: insured town from the policy")
    drv={"name":af["driverName"],"nric":af["driverNric"],"idType":"NRIC","dob":idob,"gender":ig,"addr":addr[0],"state":addr[1],"city":addr[2],"postcode":addr[3],"phone":""}
    ins=dict(drv)
    if af.get("ownerNric"):
        od,og=dg(af["ownerNric"]);ins.update(name=af["ownerName"],nric=af["ownerNric"],dob=od,gender=og)
    # playbook 04: the odometer is READ from the dashboard photo (ve/xv "odo"), never made up from the year; 0 only when unreadable, said
    odo=''.join(ch for ch in ((re.search(r"\d{1,3}(?:[,.]\d{3})+(?!\d)|\d{1,3}(?: \d{3})+(?![\d.,])|\d+",str(ve.get("odo") or xv.get("odo") or "")) or [""])[0]) if ch.isdigit()).lstrip("0") or "0"  # whole km: a tenths digit is cut
    if odo=="0": print(p,"| check by hand: odometer 0 (no reading from the dashboard photo)")
    _or=str(ve.get("odo") or xv.get("odo") or "");_om=re.search(r"\d{1,3}(?:[,.]\d{3})+(?!\d)|\d{1,3}(?: \d{3})+(?![\d.,])|\d+",_or)
    if _om and re.search(r"\d",re.sub(r"^[.,]\d+","",_or[_om.end():])): print(p,"| check by hand: odometer",odo,"(the reading holds another number too)")
    tm=c["insCOID"]=="72"
    R[p]={"cid":E[p]["cid"],"extid":E[p]["extid"],"TL":"No","adjFile":"EXT/"+E[p]["cid"]+"/TP","reserve":"10000.00","repdays":"25",
     "inspectAt":"Bengkel Kereta Sinar Gemilang, Kemaman",
     "police":c["police"]["reportno"],"policeDate":ac["date"],"policeTimeBand":str(min(int(ac["time"][:2])+2,22)).zfill(2),"policeStation":c["police"]["station"],"ipdCode":ipd_code.code(c["police"]["station"],c["police"]["reportno"]),
     "lossDescCat":"Motor Collision" if tm else ("Head to Rear" if "rear" in ac["impact"] else "Head to Side"),
     "accPlace":ac["place"],"lossState":ac["state"],"lossCity":ac["city"],"lossPostcode":ac["postcode"],
     "insured":ins,"insDriver":dict(drv,exp=ex(idob,ac.get("date"))),
     "claimant":{"isCompany":bool(cl.get("isCompany")),"name":cl["name"],"nric":cl["nric"],"dob":cdob,"gender":cg,"addr":cl["addr"],"state":cl["state"],"city":cl["city"],"postcode":cl["postcode"],"phone":cl["phone"]},
     "clmDriver":{"name":dn,"nric":dnr,"idType":"NRIC","dob":mdob,"gender":mg,"exp":ex(mdob,ac.get("date"))},
     "veh":{"eng":ve["engine"],"jpjLogbook":"-","jpjReg":xv["regDate"],"manYear":ve["year"],"cc":ve["cc"],"assembly":"Locally Assembled","vehClass":"Private","colour":ve["colour"],"fuel":"Petrol","odo":odo,"body":xv["body"]},
     "afplate":af["plate"],"impact":ac["impact"],"betterment":"","isCompanyInsured":False}
    if tm: R[p].update(damType="THIRD PARTY PROPERTY DAMAGE",lossSelect="Collision")
    print(p,"| insured",ins["name"],"| drv",drv["name"],"| tm" if tm else "")
json.dump(R,open(sys.argv[4],"w"),indent=0)
