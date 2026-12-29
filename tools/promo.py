"""Picks the comment and the badge text for a niche from config/promo_comments.json, and builds tracked App Store links.
   python tools/promo.py        prints every link, to paste into bios, and what is still missing"""
import json, re, sys
from common import ROOT

def _load(): return json.loads((ROOT / "config/promo_comments.json").read_text(encoding="utf-8"))
def _key(c, name): name = c.get("aliases", {}).get(name, name); return name if name in c["niches"] else "streamer_hype"

def link(c, app, niche, platform):
    """Campaign link when the app's number and your provider number are filled in, a plain one with only the app's number, else ""."""
    s = c.get("app_store", {}); i = str(s.get("apps", {}).get(app, {}).get("app_id", "")).strip(); pt = str(s.get("provider_token", "")).strip(); ct = s.get("campaigns", {}).get(niche, {}).get(app, {}).get(platform, "")
    if not i: return ""
    return f"https://apps.apple.com/app/apple-store/id{i}?pt={pt}&ct={ct[:30]}&mt=8" if pt and ct else f"https://apps.apple.com/app/id{i}"

def _niche(c, name, platform="youtube"):
    """The niche with its {app_link} values filled in. A link typed by hand under 'values' wins."""
    k = _key(c, name); n = c["niches"][k]; v = {f"{a}_link": link(c, a, k, platform) for a in c.get("app_store", {}).get("campaigns", {}).get(k, {})}
    return {**n, "values": {**v, **{a: b for a, b in n.get("values", {}).items() if b.strip()}}}
def _filled(n): return [t for t in n.get("templates", []) if all(n["values"].get(k, "").strip() for k in re.findall(r"{(\w+)}", t))]

def comment(niche, turn=0, template=None, platform="youtube"):
    """Text to post, or None when comments are switched off. turn changes the wording from video to video."""
    c = _load(); n = _niche(c, niche, platform)
    if not c.get("enabled", True): return None
    if template is not None: t, ad = template, "{" in template
    else: offers = _filled(n); pool = offers or n.get("no_offer", []); ad = bool(offers); t = pool[turn % len(pool)] if pool else None
    if not t: return None
    miss = [k for k in re.findall(r"{(\w+)}", t) if not n["values"].get(k, "").strip()]
    if miss: raise SystemExit(f"Fill in {', '.join(miss)} for '{niche}' in config/promo_comments.json first.")
    t = re.sub(r"{(\w+)}", lambda m: n["values"][m[1]].strip(), t); d = c.get("disclosure", "#ad").strip() or "#ad"
    return f"{d} {t}" if ad and d.lower() not in t.lower() else t

def badge(niche):
    c = _load(); n = _niche(c, niche); return (n.get("cta_text_offer") if c.get("enabled", True) and _filled(n) else None) or n.get("cta_text")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); c = _load(); s = c.get("app_store", {})
    for niche, apps in s.get("campaigns", {}).items():
        for app, P in apps.items():
            for platform, ct in P.items(): print(f"{niche:<16} {platform:<10} {app:<12} {ct:<12} {link(c, app, niche, platform) or '(no app number yet)'}")
    miss = [a for a, v in s.get("apps", {}).items() if not str(v.get("app_id", "")).strip()]
    if miss or not str(s.get("provider_token", "")).strip(): print(f"\nStill missing: {', '.join(['app_id for ' + a for a in miss] + ([] if str(s.get('provider_token', '')).strip() else ['provider_token (installs are not tracked without it)']))}")
