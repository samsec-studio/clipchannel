"""Which look and which footage each account may have (user, 2026-12-31). One lock for every way a video can be made: make_clip.py, vault.py, landscape.py and the Reddit job all ask here.
The picture of every kind of video (user, 2027-01-01; letterbox() is the one place that decides):
  streamers, creators (Doomroast)       -> full 9:16, the crop follows the face, kinetic captions (onscreen.STREAM)
  K-drama, romance, films, action       -> the whole wide picture, 16:9, in the middle of pure black, on all three accounts: nobody is cropped out of a scene
  football, UFC, F1 (daily)             -> the same wide picture on black, cuts on the beat, no words at all
  the Saturday special                  -> cinema_landscape_90 turned by 90 degrees, full screen
  anime                                 -> full 9:16; wide on black only where two fighters stand too far apart for a tall crop ("wide_scene")
Lumacue and NEARR have one line for the first four seconds (above a wide picture, at y 64% of a full one) and the name, nothing else. The meme layout is banned on both, and word-by-word captions too, except in a NEARR scene in which people really speak English ("spoken", set by tools/scenes.py; user, 2026-12-31). There is no switch."""
import json, re
from pathlib import Path
import branding, hook_lab, onscreen

CLEAN = ("channel_lumacue", "channel_nearr"); WIDE = "cinema_landscape_90"; LAYOUT = "no_mercy"
MEMES = ("wasted_meme", "wasted_trilogy"); SPORT = ("sport", "football")
WORDY = ("hook_banner", "header", "banner", "hook", "labels", "stickers", "hook_cold_open", "text_behind_subject", "debate_tag", "cta_text", "music_cutout", "page", "force_subtitles", "subtitle_twin")      # what else could put words or a band on the picture
LINES = {      # the words on a video of the two calm accounts (user, 2026-12-31)
    "channel_lumacue": hook_lab.rule("channel_lumacue", "one normal sentence, never in capitals, no label or tag before it, no emoji, at most 60 characters"),
    "channel_nearr": hook_lab.rule("channel_nearr", "one sentence, all lowercase or a normal sentence, never in capitals, no emoji, at most 60 characters")}

NICHE = {      # what an account is about, in the words the vision model gets
    "channel_nearr": "ONLY romantic couples: K-drama, C-drama or Hollywood romance with tension or feeling between two lovers, or a genuine emotional reunion of a real couple. Not in it: applause or a show on a stage, a speech, one person alone, friends, parents or pets, a crowd, sport, comedy without a couple",
    "channel_lumacue": "ONLY badass or emotional K-drama, aura and power scenes of films and series, anime fights in sharp quality, and aura moments of football, UFC or Formula 1. Not in it: streamers and creators, comedy, vlogs, games, a crowd or a studio, two people who only talk",
    "channel_doomroast": "ONLY high-tension film and thriller scenes, streamer comedy and chaos, instant karma, contagious laughter, and jaw-dropping stunts, saves or skill. Not in it: calm talk, romance, speeches, a show on a stage, slow pretty pictures"}
OFF = {      # what a title gives away before anything is downloaded
    "channel_nearr": r"applause|standing ovation|speech|concert|award|graduation|choir|talent show|\bcrowd\b|stadium|goal\b|knockout|gameplay|prank|\bdogs?\b|\bcats?\b|soldier surprises (?:his |her )?(?:mom|dad|son|daughter|kids?|school)",
    "channel_lumacue": r"streamer|livestream|twitch|vlog|podcast|prank|gameplay|trailer|speech|stand.?up",
    "channel_doomroast": r"speech|concert|award show|choir|podcast|lo-?fi|romantic|wedding|proposal"}

_SET = json.loads((Path(__file__).resolve().parent.parent / "config/vault_sources.json").read_text(encoding="utf-8")); LEAST = float(_SET["quality"]["niche_least"])      # of 10: how well a clip must fit its account (user: 8 on 2026-12-31, 6.5 since 2027-01-01, because the taps on Approve and Reject decide the rest)
PICKED = {m[1] for g in _SET.get("youtube_cloud", {}).get("streams", []) if not g.get("usual") for u in g.get("urls", []) if (m := re.search(r"(?:v=|youtu\.be/|live/)([\w-]{11})", u))}      # the Speed and Kai streams the user chose; "usual": other streamers, with the marks of everybody
PICKED_SCORE, PICKED_NICHE = _SET["quality"]["picked_score"], float(_SET["quality"]["picked_niche"])      # their own marks (user, 2027-01-01): 70 of 100 instead of 82, 6 of 10 instead of 6.5. Nothing else gets them
def picked(what):
    """Is this footage from one of the streams the user picked? what: a plan (its source_video) or a file cut from a stream (its name starts with the video)."""
    return str(what.get("source_video") or "")[:11] in PICKED and what.get("channel", "channel_doomroast") == "channel_doomroast" if isinstance(what, dict) else Path(str(what)).name[:11] in PICKED
SCORE = "niche_score, 0 to 10 (how clearly what you SEE belongs to this account: {}; 8 and more only when nobody could doubt it, 0 when it does not)"
def on_niche(got, least=None):
    """Did the vision model give at least LEAST of 10? No number is a no."""
    try: return float(got.get("niche_score")) >= (LEAST if least is None else least)
    except (TypeError, ValueError): return False

class ClipRejectedError(SystemExit):
    """This clip is out, and nothing simpler is drawn instead of it: the caller takes the next one."""

def off_niche(title, channel):
    """Why a title does not belong to the account, or ""."""
    m = re.search(OFF.get(channel, r"(?!)"), str(title or ""), re.I); return f"not this account's kind of clip ({m[0].lower()})" if m else ""

def title(line, vibe=None, channel=None):
    """The words at y 64%: 4 to 7 of them, written for this scene, no label before them. "" when the line does not keep the rules: then the video has no words, never a stock line (user, 2026-12-31)."""
    return hook_lab.good_line(" ".join(re.sub(r"[^\w' .,:?!-]", "", str(line or "").replace("’", "'")).split()), 60) or ""

def sporty(plan): return plan.get("preset") == "football_aura" or plan.get("scene") in SPORT or plan.get("niche") in ("football_aura", "sport")

FILMS = ("movie_action", "romance", "cinema", "couples", "drama", "kdrama", "kdrama_action")
def turned(plan): return plan.get("style") == WIDE and str(plan.get("out", "")).replace("\\", "/").startswith("output/weekly/")      # only the Saturday special is turned by 90 degrees
def letterbox(plan):
    """Is this video drawn as a whole 16:9 picture in the middle of black (user, 2027-01-01)?"""
    if plan.get("style") == WIDE: return not turned(plan)
    if plan.get("ranks") or any("rank" in s for s in plan.get("segments") or []) or plan.get("style") in MEMES: return False      # a meme has its own layout on black
    if "anime" in (plan.get("scene"), plan.get("world_kind")): return plan.get("wide_scene") is True
    return plan.get("style") == "kdrama_velocity" or plan.get("preset") == "action_cinema" or plan.get("scene") in FILMS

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
    s = Path(str(path)).stem
    if m := re.fullmatch(r"lib_([\w-]{4,40})_\d\d", s): return m[1]      # the single shots of one stored arc are one video (until 2027-01-02 each counted as its own, and no edit from the library was ever stored)
    m = re.match(r"(?:lib_)?([\w-]{11})_\d+(?:_|$)", s) or re.match(r"([0-9a-f]{16})_[sb]\d*$", s); return m[1] if m else s

def footage(plan): return [str(q.get("source") or plan.get("source")) for k in ("segments", "setup", "shots") for q in (plan.get(k) if isinstance(plan.get(k), list) else []) if isinstance(q, dict) and (q.get("source") or plan.get("source"))]

def banned(plan):
    """Why this plan may not be drawn for its account, or None. Called after route()."""
    channel = branding.channel_of(plan); style, preset = plan.get("style"), plan.get("preset")
    if channel in CLEAN:
        name = channel.removeprefix("channel_").capitalize()
        if style in MEMES or preset in (*MEMES, "action_cinema", "streamer_hype"): return f"{name} never gets the meme layout or the look of another account"
        if style == WIDE: pass
        elif sporty(plan): return "football, UFC and F1 are drawn as a wide edit (cinema_landscape_90: on black every day, turned on Saturdays), never as a cropped clip with captions"
        elif style != "kdrama_velocity" and plan.get("layout") != LAYOUT: return f"{name} gets only the NO MERCY layout"
        if style == WIDE and channel != "channel_lumacue": return "the widescreen edit belongs to Lumacue"
        if plan.get("captions") and not (channel == "channel_nearr" and plan.get("spoken") is True) or any(plan.get(k) for k in WORDY if k != "music_cutout"): return f"{name} has no captions, banners or stickers on the picture"
        many = {source_id(f) for f in footage(plan)}
        if len(many) > 1 and not (plan.get("one_show") or plan.get("subject") or plan.get("ends")): return f"shots from {len(many)} different videos: one edit is one scene, one show or one athlete"      # the shots themselves are checked by visual_director.protagonist()
    return None
