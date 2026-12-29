"""Picks the comment and the badge text for a niche from config/promo_comments.json."""
import json, re
from common import ROOT

def _load(): return json.loads((ROOT / "config/promo_comments.json").read_text(encoding="utf-8"))
def _filled(n): return [t for t in n.get("templates", []) if all(n.get("values", {}).get(k, "").strip() for k in re.findall(r"{(\w+)}", t))]

def _niche(c, name): return c["niches"].get(c.get("aliases", {}).get(name, name)) or c["niches"]["mixed"]

def comment(niche, turn=0, template=None):
    """Text to post, or None when comments are switched off. turn changes the wording from video to video."""
    c = _load(); n = _niche(c, niche)
    if not c.get("enabled", True): return None
    if template is not None: t, ad = template, "{" in template
    else: offers = _filled(n); pool = offers or n.get("no_offer", []); ad = bool(offers); t = pool[turn % len(pool)] if pool else None
    if not t: return None
    miss = [k for k in re.findall(r"{(\w+)}", t) if not n.get("values", {}).get(k, "").strip()]
    if miss: raise SystemExit(f"Fill in {', '.join(miss)} for '{niche}' in config/promo_comments.json first.")
    t = re.sub(r"{(\w+)}", lambda m: n["values"][m[1]].strip(), t); d = c.get("disclosure", "#ad").strip() or "#ad"
    return f"{d} {t}" if ad and d.lower() not in t.lower() else t

def badge(niche):
    c = _load(); n = _niche(c, niche); return (n.get("cta_text_offer") if c.get("enabled", True) and _filled(n) else None) or n.get("cta_text")
