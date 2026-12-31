"""Which look and which footage each account may have (user, 2026-12-31). One lock for every way a video can be made: make_clip.py, vault.py, landscape.py and the Reddit job all ask here.
  Lumacue  football, UFC, F1            -> cinema_landscape_90: the full wide picture turned 90 degrees, no black bars, no captions, cuts on the beat ("football_aura" is drawn this way now)
  Lumacue  K-drama and anime            -> the NO MERCY layout: full 9:16 picture, a short title in capitals at y 64%, the name at y 84%, nothing else on the screen
  NEARR    everything                   -> the NO MERCY layout
  Doomroast                             -> its own looks (wasted_meme, streamer_hype, action_cinema)
Black bars, the meme layout and top banners are banned on Lumacue and NEARR, and word-by-word captions too, except in a NEARR scene in which people really speak English ("spoken", set by tools/scenes.py; user, 2026-12-31). There is no switch."""
import re
from pathlib import Path
import branding, hook_lab

CLEAN = ("channel_lumacue", "channel_nearr"); WIDE = "cinema_landscape_90"; LAYOUT = "no_mercy"
MEMES = ("wasted_meme", "wasted_trilogy"); SPORT = ("sport", "football")
WORDY = ("hook_banner", "header", "banner", "hook", "labels", "stickers", "hook_cold_open", "text_behind_subject", "debate_tag", "cta_text", "music_cutout", "page", "force_subtitles", "subtitle_twin")      # what else could put words or a band on the picture
LINES = {      # the words on a video of the two calm accounts (user, 2026-12-31)
    "channel_lumacue": 'exactly "NO MERCY:" for violence, revenge or a fight, or exactly "COLDEST:" for a stare, an entrance, a refusal or silent power; nothing else',
    "channel_nearr": hook_lab.rule("channel_nearr", "one sentence, all lowercase, no emoji, at most 60 characters")}
SAYS = {"heartbreak_emotional": "he only understood it after she was gone.", "romantic_euphoria": "neither of them said it, both of them knew."}      # when the model wrote none that keeps the rules
TITLES = {"dark_high_tension": "NO WAY OUT:", "cold_badass_aura": "NO MERCY:", "heartbreak_emotional": "TOO LATE:", "romantic_euphoria": "ONLY YOU:", "chaotic_hype": "NO MERCY:"}      # when the vision model wrote none that fits

NICHE = {      # what an account is about, in the words the vision model gets
    "channel_nearr": "ONLY romantic couples: K-drama, C-drama or Hollywood romance with tension or feeling between two lovers, or a genuine emotional reunion of a real couple. Not in it: applause or a show on a stage, a speech, one person alone, friends, parents or pets, a crowd, sport, comedy without a couple",
    "channel_lumacue": "ONLY badass or emotional K-drama, aura and power scenes of films and series, anime fights in sharp quality, and aura moments of football, UFC or Formula 1. Not in it: streamers and creators, comedy, vlogs, games, a crowd or a studio, two people who only talk",
    "channel_doomroast": "ONLY high-tension film and thriller scenes, streamer comedy and chaos, instant karma, contagious laughter, and jaw-dropping stunts, saves or skill. Not in it: calm talk, romance, speeches, a show on a stage, slow pretty pictures"}
OFF = {      # what a title gives away before anything is downloaded
    "channel_nearr": r"applause|standing ovation|speech|concert|award|graduation|choir|talent show|\bcrowd\b|stadium|goal\b|knockout|gameplay|prank|\bdogs?\b|\bcats?\b|soldier surprises (?:his |her )?(?:mom|dad|son|daughter|kids?|school)",
    "channel_lumacue": r"streamer|livestream|twitch|vlog|podcast|prank|gameplay|trailer|speech|stand.?up",
    "channel_doomroast": r"speech|concert|award show|choir|podcast|lo-?fi|romantic|wedding|proposal"}

LEAST = 8                                                                  # of 10: how well a clip must fit its account (user, 2026-12-31)
SCORE = "niche_score, 0 to 10 (how clearly what you SEE belongs to this account: {}; 8 and more only when nobody could doubt it, 0 when it does not)"
def on_niche(got):
    """Did the vision model give at least 8 of 10? No number is a no."""
    try: return float(got.get("niche_score")) >= LEAST
    except (TypeError, ValueError): return False

class ClipRejectedError(SystemExit):
    """This clip is out, and nothing simpler is drawn instead of it: the caller takes the next one."""

def off_niche(title, channel):
    """Why a title does not belong to the account, or ""."""
    m = re.search(OFF.get(channel, r"(?!)"), str(title or ""), re.I); return f"not this account's kind of clip ({m[0].lower()})" if m else ""

def title(line, vibe=None, channel=None):
    """The words at y 64%. Lumacue: NO MERCY: or COLDEST:. NEARR: one lowercase sentence of 5 to 9 words. Anything else: capitals, no emoji, at most four words and 24 characters."""
    if channel == "channel_lumacue": return "COLDEST:" if re.search(r"\bcold", str(line or ""), re.I) or vibe == "cold_badass_aura" and not re.search(r"mercy", str(line or ""), re.I) else "NO MERCY:"
    if channel == "channel_nearr": return hook_lab.good_line(" ".join(re.sub(r"[^\w' .,?!-]", "", str(line or "").replace("’", "'")).lower().split()), 60) or SAYS.get(vibe, "some goodbyes never needed a single word.")
    t = " ".join(re.sub(r"[^\w' .:!?$-]", "", str(line or "")).split()).upper().rstrip(" .:!-")
    return (t + (":" if t[-1:] != "?" else "")) if 3 <= len(t) <= 24 and len(t.split()) <= 4 else TITLES.get(vibe, "TOO LATE:")

def sporty(plan): return plan.get("preset") == "football_aura" or plan.get("scene") in SPORT or plan.get("niche") in ("football_aura", "sport")

def route(plan):
    """The plan in the look its account must have. Football cannot be turned into a wide edit here, because that needs other shots: banned() stops it."""
    channel = branding.channel_of(plan)
    if channel not in CLEAN or plan.get("style") in ("kdrama_velocity", WIDE) or sporty(plan) or plan.get("ranks") or any("rank" in s for s in plan.get("segments", [])): return plan
    p = {k: v for k, v in plan.items() if k not in WORDY}; said = plan.get("title") if plan.get("layout") == LAYOUT else plan.get("hook_banner") or plan.get("header") or plan.get("caption") or plan.get("title")
    p.update(style="hype", preset="cinematic_drama", layout=LAYOUT, channel=channel, title=title(said, plan.get("vibe"), channel), captions=channel == "channel_nearr" and plan.get("spoken") is True, reaction_pip=False, music=plan.get("music") if plan.get("music") not in (None, "off") else "auto", gate="off", scene=plan.get("scene") or ("couples" if channel == "channel_nearr" else "romance"))
    if "segments" in p: p["segments"] = [{**{k: v for k, v in s.items() if k not in WORDY}, "transition": "cut"} for s in p["segments"]]
    return p

def source_id(path):
    """Which video a piece of footage comes from, by its file name."""
    s = Path(str(path)).stem; m = re.match(r"(?:lib_)?([\w-]{11})_\d+(?:_|$)", s) or re.match(r"([0-9a-f]{16})_[sb]\d*$", s); return m[1] if m else s

def footage(plan): return [str(q.get("source") or plan.get("source")) for k in ("segments", "setup", "shots") for q in (plan.get(k) if isinstance(plan.get(k), list) else []) if isinstance(q, dict) and (q.get("source") or plan.get("source"))]

def banned(plan):
    """Why this plan may not be drawn for its account, or None. Called after route()."""
    channel = branding.channel_of(plan); style, preset = plan.get("style"), plan.get("preset")
    if channel in CLEAN:
        name = channel.removeprefix("channel_").capitalize()
        if style in MEMES or preset in (*MEMES, "action_cinema", "streamer_hype"): return f"{name} never gets the meme layout, a top banner or black bars"
        if style == WIDE: pass
        elif sporty(plan): return "football, UFC and F1 are drawn as a full widescreen edit (cinema_landscape_90), never as a cropped clip with captions"
        elif style != "kdrama_velocity" and plan.get("layout") != LAYOUT: return f"{name} gets only the NO MERCY layout"
        if style == WIDE and channel != "channel_lumacue": return "the widescreen edit belongs to Lumacue"
        if plan.get("captions") and not (channel == "channel_nearr" and plan.get("spoken") is True) or any(plan.get(k) for k in WORDY if k != "music_cutout"): return f"{name} has no captions, banners or stickers on the picture"
        many = {source_id(f) for f in footage(plan)}
        if len(many) > 1 and not (plan.get("one_show") or plan.get("subject")): return f"shots from {len(many)} different videos: one edit is one scene, one show or one athlete"      # the shots themselves are checked by visual_director.protagonist()
    return None
