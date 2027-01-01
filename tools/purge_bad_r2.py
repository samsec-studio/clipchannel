"""Looks at every footage package that waits in the vault with today's rules and deletes the ones that fail (user, 2026-12-31).
   python tools/purge_bad_r2.py          shows what would go and why
   python tools/purge_bad_r2.py --yes    deletes it
Size and bit rate (of the stream it was made from, when the package says so), sharpness, logos and subtitles, stream graphics and mere talk, and whether it fits its account (8 of 10).
Only raw/ is touched: finished clips, approved clips and the sounds stay. A package nobody could look at (no key, no answer) stays too and is named."""
import json, re, sys, tarfile, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import quality_gate, r2, routing, vault
UNSURE = re.compile(r"nobody could look")

def talk_of(z, names):
    """The words a package brings along, for the vision judge."""
    out = []
    for n in names:
        if n.startswith("work/") and n.endswith(".json"): out += [w["w"] for g in json.loads(z.extractfile(n).read()).get("segments", []) for w in g.get("words", [])]
    return " ".join(out)

def verdict(tar, d):
    """Why a package has to go, or ""."""
    import branding, visual_director
    with tarfile.open(tar) as z:
        N = z.getnames(); plan, meta = (json.loads(z.extractfile(n).read()) for n in ("plan.json", "meta.json")); said = talk_of(z, N); files = []
        for m in z.getmembers():
            if m.isfile() and vault.SAFE.fullmatch(m.name) and Path(m.name).suffix.lower() in vault.VIDEO:
                f = Path(d) / Path(m.name).name; src = z.extractfile(m)
                with open(f, "wb") as o:
                    while b := src.read(1 << 20): o.write(b)
                files.append(f)
    if not files: return "no footage in it"
    plan = {**plan, "channel": meta["channel"]}
    known = meta.get("footage") or {}; single = len(files) == 1; own = plan.get("own_channel") or meta["kind"] in ("streamers", "skit")
    title = "" if own else f"{meta.get('title')} {plan.get('source_title')}"                          # a creator's skit about a concert is not a concert: there only the picture decides
    if why := branding.wrong_channel(routing.route(plan)) or routing.off_niche(title, meta["channel"]): return why
    easy = quality_gate.ease(quality_gate.relaxed(plan)); poor = quality_gate.poor(known, **easy) if known.get("kbps") else next((w for w in (quality_gate.poor(quality_gate.stream(f), **easy) for f in files) if w), "")
    if poor: return poor
    spans = {}
    if single and plan.get("segments"): S = [(s["start"] - s.get("offset", plan.get("offset", 0)), s["end"] - s.get("offset", plan.get("offset", 0))) for s in plan["segments"]]; spans = {files[0]: (max(0.0, min(a for a, _ in S)), max(b for _, b in S))}
    if why := quality_gate.clean(files, marks=not own, spans=spans, **easy) or (quality_gate.creator(files, spans) if own else ""): return why
    if single:                                                             # one filmed stretch: does it belong to the account, and is it strong?
        eye = visual_director.judge(files[0], said, "stream" if meta["kind"] == "streamers" and not plan.get("scene") else plan.get("scene") if plan.get("scene") in visual_director.KINDS else "stream", title=plan.get("source_title") or meta.get("title") or "", start=spans.get(files[0], (0, None))[0], end=spans.get(files[0], (0, None))[1], channel=meta["channel"])
        if not eye: return "nobody could look at what it shows"
        if not eye["passed"]: return visual_director.verdict(eye)
    return ""

def main(yes):
    gone = 0; L = [q for c in vault.CHANNELS for q in vault.waiting(c)]; (ROOT / "temp").mkdir(exist_ok=True)
    for key, size, _ in L:
        with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:
            why = verdict(r2.get(key, Path(d) / "p.tar"), d)
        bad = why and not UNSURE.search(why); print(f"{key}  {size / 1e6:.0f} MB  " + (("DELETED: " if yes else "would be deleted: ") + why if bad else "stays" + (f" ({why})" if why else "")), flush=True)
        if bad and yes: r2.delete(key); r2.delete(vault.note_of(key))
        gone += bool(bad)
    print(f"{len(L)} packages, {gone} {'deleted' if yes else 'would be deleted'}"); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try: sys.exit(main("--yes" in sys.argv))
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
