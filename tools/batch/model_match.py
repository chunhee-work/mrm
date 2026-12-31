"""✅ in the car-model table when everything matches (user 2026-12-31: "moving forward always update me with ✅ when it all match").
mark(...) -> "✅ 全部对上：…" or "⚠️ <what does not match>" for one case. Facts only: the RC data against the Merimen option's own words."""
import re

AUTO = re.compile(r"^(auto\w*|a/?t|at|cvt|m/?t|mt|manual)$", re.I)


def _ym(s):
    """'08/19' -> 201908, '20' -> 202000, '' -> None"""
    m = re.match(r"^(?:(\d\d)/)?(\d\d)$", (s or "").strip())
    if not m: return None
    y = int(m.group(2)); return (2000 + y if y < 60 else 1900 + y) * 100 + int(m.group(1) or 0)


def in_range(reg, rng):
    """registration date dd/mm/yyyy inside the option's range '08/19-08/22' / '20-'; None = cannot be checked"""
    m = re.match(r"^\d\d/(\d\d)/(\d{4})$", (reg or "").strip())
    if not m or "-" not in (rng or ""): return None
    d = int(m.group(2)) * 100 + int(m.group(1)); a, z = rng.split("-", 1); a, z = _ym(a), _ym(z)
    if a is None and z is None: return None
    if z and z % 100 == 0: z += 12
    return (a is None or d >= a) and (z is None or d <= z)


def mark(rc, cc, trans, reg, name, rng, green=True, status="OK"):
    bad, ok = [], []
    body = re.sub(r"\b(19|20)\d\d\b|\b\d Dr\b|\d+Bhp", " ", name, flags=re.I)
    words = {w.upper() for w in re.findall(r"[A-Za-z0-9-]+", body)}
    model = rc.split("/", 1)[1] if "/" in rc else rc
    grade = [w for w in re.split(r"[\s()]+", model.replace(" - ", " ")) if w and w != "-" and not re.match(r"^\d+(\.\d+)?L?$", w, re.I) and not AUTO.match(w)]
    miss = [w for w in grade if re.sub(r"^\d\.\d", "", w).upper() not in words and w.upper() not in ("2WD", "4WD") and not (rc.upper().startswith("MAZDA") and re.match(r"^\d\.\dG$", w, re.I))   # Mazda 2.0G = petrol, Toyota 2.0G = grade G
            and not any(len(w) > 4 and (w.upper() in x or w.upper().split("-")[-1] in x) for x in words)]
    if miss: bad.append("Merimen 选项没有 " + " ".join(miss))
    else: ok.append("型号")
    try:
        lit = round(int(re.sub(r"\D", "", str(cc))) / 1000, 1)
        sizes = [float(x) for x in re.findall(r"(?<![\w./-])\d(?:\.\d)?(?![\w./-])", body)]
        if lit in sizes: ok.append(f"{lit}L")
        else: bad.append(f"排量对不上（RC {cc}cc）" if sizes else "选项没写排量")
    except ValueError:
        bad.append("RC 没写排量")
    t = (trans or "").strip().lower()[:1]; opt = "a" if "(A)" in name else "m" if "(M)" in name else ""
    if not t: bad.append("文件没写自动还是手动")
    elif opt and opt != t: bad.append("变速箱不同")
    elif opt: ok.append("自动" if t == "a" else "手动")
    else: ok.append("变速箱选项没写")
    r = in_range(reg, rng)
    if r: ok.append("年份")
    else: bad.append("年份不在范围内" if r is False else "年份无法核对")
    if status != "OK": bad.append("还有另一个选项一样接近")
    if not green: bad.append("Merimen 没有价格资料")
    return "⚠️ " + "；".join(bad) if bad else "✅ 全部对上：" + "、".join(ok)
