import json, re, subprocess, datetime, time, os, sys

# PUBLISH=0 -> check everything, print the result, write nothing (the job stays green
# but the page numbers stay as they are). PUBLISH=1 -> write stats.json so the workflow
# commits the fresh counts. A scrape that fails for any video always exits 1 (red).
PUBLISH = os.environ.get("PUBLISH", "1").strip() == "1"

OWN = "UCoPRcf3z3_1qdQBdwgq9t1A"
OWN_HANDLE = "lordtago"
API = "https://returnyoutubedislikeapi.com/votes?videoId="

html = open('index.html', encoding='utf-8').read()
works = re.findall(r'<section id="work".*?</section>', html, re.S)
ids = []
for w in works:
    for m in re.findall(r'youtu\.be/([\w-]{11})', w):
        if m not in ids:
            ids.append(m)
for block in re.findall(r'var (?:WORKS|PIN)=\[(.*?)\];', html, re.S):
    for x in re.findall(r'id:"([\w-]{11})"', block):
        if x not in ids:
            ids.append(x)

try:
    stats = json.load(open('stats.json', encoding='utf-8'))
except Exception:
    stats = {"channel_views_base": 5346624, "videos": {}}
vids = stats.get("videos", {})
own = set(stats.get("own", []))


def ytdlp(vid, extractor_args=None):
    cmd = ["yt-dlp", "--skip-download", "--no-warnings",
           "--print", "%(view_count)s|%(channel_id)s"]
    if extractor_args:
        cmd += ["--extractor-args", extractor_args]
    cmd.append("https://youtu.be/" + vid)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except Exception:
        return "", ""
    lines = out.stdout.strip().splitlines()
    if not lines:
        return "", ""
    parts = lines[0].split("|")
    return parts[0], (parts[1] if len(parts) > 1 else "")


def api_views(vid):
    """Fallback for when YouTube blocks yt-dlp from the runner (bot check)."""
    try:
        out = subprocess.run(["curl", "-s", "--max-time", "25", API + vid],
                             capture_output=True, text=True, timeout=60)
        v = json.loads(out.stdout).get("viewCount")
        return str(int(v)) if v else ""
    except Exception:
        return ""


def author_handle(vid):
    try:
        out = subprocess.run(["curl", "-s", "--max-time", "25",
                              "https://www.youtube.com/oembed?url=https://youtu.be/%s&format=json" % vid],
                             capture_output=True, text=True, timeout=60)
        u = json.loads(out.stdout).get("author_url", "")
        return u.rsplit("@", 1)[-1].strip("/").lower()
    except Exception:
        return ""


failed = []
sources = {"yt-dlp": 0, "yt-dlp+player_client": 0, "api": 0}
for vid in ids:
    views, ch = ytdlp(vid)
    src = "yt-dlp"
    if not views and not ch:
        time.sleep(2)
        views, ch = ytdlp(vid, "youtube:player_client=web_safari,tv")
        src = "yt-dlp+player_client"
    if not views and not ch:
        views = api_views(vid)
        src = "api"
    if ch and ch == OWN:
        vids.pop(vid, None)
        own.add(vid)
        continue
    if not ch and vid in own:
        continue
    if not ch and vid not in vids and author_handle(vid) == OWN_HANDLE:
        vids.pop(vid, None)
        own.add(vid)
        continue
    if not views:
        print("SCRAPE-FAILED", vid)
        failed.append(vid)
        continue
    sources[src] = sources.get(src, 0) + 1
    vids[vid] = int(views)

for vid in list(vids):
    if vid not in ids:
        del vids[vid]

print("sources", sources)
print("own", len(own), "external videos", len(vids),
      "external_total", sum(vids.values()), "ids", len(ids))

if failed:
    print("FAILED %d of %d videos: %s" % (len(failed), len(ids), " ".join(failed)))
    sys.exit(1)

stats["videos"] = vids
stats["own"] = sorted(own)
stats["external_total"] = sum(vids.values())

if not PUBLISH:
    print("PUBLISH=0, stats.json not written")
    sys.exit(0)

stats["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
json.dump(stats, open('stats.json', 'w', encoding='utf-8'), indent=1)
print("wrote stats.json", stats["updated"])
