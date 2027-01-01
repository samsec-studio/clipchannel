"""Finds public Telegram channels that share raw scene packs, so that the harvester never hangs on a handful of them (user, 2026-12-31).
A few searches with the words in config/vault_sources.json ("telegram_discovery"), at most every third day, because the login is a new account. A channel is taken only when all of this is true:
at least 3000 subscribers, at least 100 videos and files, a video from the last 14 days, and at least three of its newest files pass the harvester's own size check (raw 1080p packs; not whole films, not finished edits).
It reads; it never joins, writes or forwards. The living list is in the vault (state/tg_channels.json); config/discovered_tg_channels.json is the copy to look at, brought up to date by the analytics loop.
   python tools/tg_channels.py          writes that copy from the vault"""
import json, re, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FILE, STATE = ROOT / "config/discovered_tg_channels.json", "state/tg_channels.json"
RULES = {"keywords": [], "members": 3000, "files": 100, "days": 14, "fitting": 3, "every_days": 3, "again_days": 30, "look_at": 12, "in_a_run": 8, "words": 8}
PAUSE = 5                                                                  # seconds between two questions to Telegram

def rules(): return {**RULES, **json.loads((ROOT / "config/vault_sources.json").read_text(encoding="utf-8")).get("telegram_discovery", {})}
def load():
    """{"searched": time of the last search, "channels": {name: facts}, "refused": {name: time}}: from the vault, else from the file."""
    import r2
    got = r2.get_json(STATE) if r2.ready() else None
    if not got and FILE.exists(): got = json.loads(FILE.read_text(encoding="utf-8"))
    return {"searched": 0, "channels": {}, "refused": {}, **(got or {})}
def copy(st): FILE.write_text(json.dumps({"_help": "Channels that tools/tg_channels.py found and checked. Written by the program; the living list is in the vault.", "searched": st["searched"], "channels": st["channels"]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
def keep(st):
    import r2
    if r2.ready(): r2.put_json(STATE, st)
    copy(st)

def names(st, own):
    """The channels of this run beside the ones in the config: those that were not read for the longest time first."""
    L = [n for n in st["channels"] if n.lower() not in own and re.fullmatch(r"\w{4,32}", n)]; return sorted(L, key=lambda n: st["channels"][n].get("read", 0))[:rules()["in_a_run"]]

def name_of(ch): return ch.username or next((u.username for u in getattr(ch, "usernames", None) or [] if getattr(u, "active", False)), None)

def judge(c, ch, fits, now, pause=time.sleep):
    """(why this channel is not taken or "", its facts). Two or three small questions."""
    from telethon.tl.functions.channels import GetFullChannelRequest
    from telethon.tl.types import InputMessagesFilterDocument, InputMessagesFilterVideo
    r = rules(); members = ch.participants_count
    if members is None: members = c(GetFullChannelRequest(ch)).full_chat.participants_count or 0; pause(PAUSE)
    if members < r["members"]: return "too few subscribers", {}
    films = c.get_messages(ch, limit=20, filter=InputMessagesFilterVideo()); pause(PAUSE); files = c.get_messages(ch, limit=20, filter=InputMessagesFilterDocument())
    total = (films.total or 0) + (files.total or 0); facts = {"members": members, "files": total}
    if total < r["files"]: return "too few files", facts
    L = {m.id: m for m in [*films, *files] if m.file and (m.file.duration or 0) > 0}.values(); newest = max((m.date for m in L), default=None)
    if not newest or newest < now - timedelta(days=r["days"]): return "nothing new for two weeks", facts
    good = sum(not fits(m) for m in L); facts |= {"newest": f"{newest:%Y-%m-%d}", "fitting": f"{good} of {len(L)}"}
    return "" if good >= r["fitting"] else "no raw 1080p packs", facts

def discover(c, fits, own, now=None, pause=time.sleep):
    """Searches and checks when it is time again: at most "words" questions, the words that were not asked for the longest time first, those of tg_memes.py among them (their channels are only noted here and read through their open pages). fits(message): why a file is not worth its download, or "". Returns (the list, whether Telegram asked for a pause)."""
    from telethon.errors import FloodError, RPCError
    from telethon.tl.functions.contacts import SearchRequest
    now = now or datetime.now(timezone.utc); t = now.timestamp(); r = rules(); st = load()
    import tg_memes; fun = tg_memes.rules(); mine = {w: True for w in fun["keywords"]}; asked = st.setdefault("asked", {}); words = sorted([*fun["keywords"], *r["keywords"]], key=lambda w: asked.get(w, 0))[:r["words"]]
    if not words or t - st["searched"] < r["every_days"] * 86400: return st, False
    st["searched"] = t; keep(st); found, why, new, stop = {}, {}, 0, False      # written down first: a run that breaks off does not search again at once
    st["refused"] = {n: x for n, x in st["refused"].items() if t - x < r["again_days"] * 86400}
    try:
        for w in words:
            asked[w] = t
            try: got = c(SearchRequest(q=w, limit=20)).chats
            except RPCError as x:
                if isinstance(x, FloodError): raise
                got = []
            pause(PAUSE)
            for ch in got:
                n = name_of(ch) if getattr(ch, "broadcast", False) and not any(getattr(ch, k, False) for k in ("scam", "fake", "restricted")) else None
                if n and w in mine:
                    if (ch.participants_count or 0) >= fun["members"]: st.setdefault("memes", {})[n] = {**st.get("memes", {}).get(n, {}), "members": ch.participants_count, "from": w}
                elif n and n.lower() not in own and n.lower() not in st["refused"] and t - (st["channels"].get(n) or {}).get("checked", 0) > r["again_days"] * 86400: found[n] = (ch, w)
        for n, (ch, w) in sorted(found.items(), key=lambda q: -(q[1][0].participants_count or 0))[:r["look_at"]]:
            try: no, facts = judge(c, ch, fits, now, pause)
            except FloodError: raise
            except (RPCError, ValueError): no, facts = "could not be read", {}
            if no: why[no] = why.get(no, 0) + 1; st["refused"][n.lower()] = t; st["channels"].pop(n, None)
            else: new += n not in st["channels"]; st["channels"][n] = {**st["channels"].get(n, {}), **facts, "checked": round(t), "from": w}
            pause(PAUSE)
    except FloodError: stop = True; print("telegram: asks for a pause, so that is all for today", flush=True)
    keep(st); print(f"telegram: {len(found)} new channels found, {new} taken, {len(st.get('memes', {}))} with funny videos known" + "".join(f", {k} {w}" for w, k in why.items()), flush=True); return st, stop

if __name__ == "__main__":
    import r2
    if r2.ready() and (st := r2.get_json(STATE)): copy({"searched": 0, "channels": {}, **st}); print(f"{len(st.get('channels', {}))} channels written")
    else: print("no list in the vault yet")
