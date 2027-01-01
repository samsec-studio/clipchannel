"""The user's own list of public Mega links with scene packs (2027-01-01), beside what Telegram posts link to.
   python tools/mega_sources.py --check      reads the lists of files only (no video), for the links in the vault's state/mega_links.json, and writes state/mega_report.json there
The links are keys to somebody's files and the repository is public: they live in the private vault alone, and logs get numbers only. Mega is asked directly, never through the paid proxy."""
import collections, sys, time
import tg_links
LINKS, REPORT = "state/mega_links.json", "state/mega_report.json"      # [{"channel", "name", "link": [service, id, key]}]; the same with "state", "files"

def check(entries, pause=1.0):
    """Each entry with "state" ("open", "dead", "empty", "no videos", "busy") and its "files": [{"path", "size", "media", "link"}]."""
    out = []
    for e in entries:
        for turn in range(3):
            try: L = tg_links.tree(tuple(e["link"])); state = "dead" if L is None else "empty" if not L else "open" if any(tg_links.VIDEO.search(x["name"]) for x in L) else "no videos"; break
            except tg_links.Later: L, state = [], "busy"; time.sleep(5 * (turn + 1))
            except (ValueError, KeyError, TypeError): L, state = [], "wrong key"; break
        out.append({**e, "state": state, "files": [{"path": x["path"], "size": x["size"], "media": x["media"], "link": x["link"]} for x in L or []]}); time.sleep(pause)
    return out

def main():
    import r2
    got = check(r2.get_json(LINKS) or []); r2.put_json(REPORT, {"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "links": got})
    for n, e in enumerate(got, 1):
        V = [f for f in e["files"] if tg_links.VIDEO.search(f["path"])]; print(f"{n}. {e['channel'].removeprefix('channel_')} {e['link'][0]}: {e['state']}" + (f", {len(V)} videos of {len(e['files'])} files, {sum(f['size'] > tg_links.MOST for f in V)} over 2.5 GB, {sum(bool(f['media']) for f in V)} with known length" if e["files"] else ""), flush=True)
    print(f"{len(got)} links: " + ", ".join(f"{n} {s}" for s, n in collections.Counter(e["state"] for e in got).most_common())); return 0

if __name__ == "__main__": sys.exit(main() if sys.argv[1:] == ["--check"] else __doc__)
