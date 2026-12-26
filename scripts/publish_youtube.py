"""Fail-closed VOCE upload of a validated, approved GitHub release via YouTube Data API.
Only stdlib; OAuth scopes: youtube.readonly + youtube.upload.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

CHANNEL = "UCBHc3V7TD9afe2uYwehgHNw"
REPO = "voceassociation/voce-video-voiceovers"
API = "https://www.googleapis.com/youtube/v3/"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
TOKEN = "https://oauth2.googleapis.com/token"
REGISTRY = re.compile(r"registry/\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.json")
SAFE_NAME = re.compile(r"[A-Za-z0-9_.-]+")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
SHA256 = re.compile(r"[0-9a-f]{64}")
TAG = re.compile(r"daily-\d{4}-\d{2}-\d{2}(?:-[a-z0-9-]+)?")
UTC = timezone.utc

class GateError(RuntimeError):
    pass

def need(condition, message):
    if not condition:
        raise GateError(message)

def now():
    return datetime.now(UTC).isoformat()

def norm(s):
    plain = "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain))

SERIES = frozenset({"health", "quantum-sdk", "mcp"})
UNRESOLVED = {"SUBMISSION_STARTED", "PROCESSING", "API_REVIEW_REQUIRED"}

def publication_series(entry):
    # Existing records predate the series field and are the historical Health series.
    series = entry.get("series", "health")
    need(isinstance(series, str) and series in SERIES, "Unknown VOCE editorial series")
    return series

def canonical_resource(entry):
    link = entry.get("resource_link", entry.get("health_link", ""))
    need(isinstance(link, str), "Canonical resource link missing")
    u = urlsplit(link)
    need(u.scheme == "https" and u.netloc == "voce.life" and u.path.startswith("/"), "Canonical VOCE link not verified")
    qa = entry.get("asset", {}).get("qa", {})
    need(qa.get("resource_link_http", qa.get("health_link_http")) == 200, "Canonical link not verified")
    return link

def daily_slot_guard(path, entry, today, registry_paths=None):
    """One submission per UTC day per approved series; unresolved attempts block all series."""
    series = publication_series(entry)
    digest = entry.get("asset", {}).get("sha256")
    registry_paths = sorted(Path("registry").glob("*.json")) if registry_paths is None else registry_paths
    for other_path in registry_paths:
        if other_path == path:
            continue
        other_entry = json.loads(other_path.read_text())
        other = other_entry.get("publication", {})
        other_series = publication_series(other_entry)
        need(other.get("status") not in UNRESOLVED, "Unresolved prior API publication; reconcile first")
        if other.get("publication_day_utc") == today:
            need(other_series != series, "Daily VOCE publication already recorded for series " + series)
        if digest and other.get("status") == "PUBLISHED":
            need(other_entry.get("asset", {}).get("sha256") != digest, "Exact asset already published in another registry")

def load_entry(path):
    need(bool(REGISTRY.fullmatch(str(path))), "Unsafe registry path")
    value = json.loads(path.read_text())
    return value

def validate(path, entry):
    asset, pub = entry.get("asset", {}), entry.get("publication", {})
    cfg = pub.get("youtube_api", {})
    need(entry.get("language") == "en", "Only English approved Shorts")
    publication_series(entry)
    need(asset.get("status") == "RENDERED_VALIDATED" and asset.get("actions_status") == "success", "Render not validated")
    need(asset.get("qa", {}).get("decode") == "PASS" and 30 <= asset["qa"].get("duration_sec", 0) <= 45, "Missing validated decode/duration")
    link = canonical_resource(entry)
    need(pub.get("status") in {"PENDING", "PUBLISHED", "SUBMISSION_STARTED", "PROCESSING", "API_REVIEW_REQUIRED"}, "Registry status not eligible")
    need(cfg.get("approved") is True and cfg.get("non_overlap_reviewed") is True, "Explicit editorial and overlap gates required")
    need(bool(TAG.fullmatch(asset.get("release_tag",""))) and bool(SAFE_NAME.fullmatch(asset.get("filename",""))) and asset["filename"].lower().endswith(".mp4"), "Unsafe release reference")
    need(bool(SHA256.fullmatch(asset.get("sha256",""))), "Missing release hash")
    need(isinstance(cfg.get("title"), str) and 1 <= len(cfg["title"]) <= 100, "Title missing/too long")
    need(isinstance(cfg.get("description"), str) and 1 <= len(cfg["description"]) < 4700, "Description missing/too long")
    need(isinstance(cfg.get("match_terms"), list) and len(cfg["match_terms"]) >= 2 and all(isinstance(t,str) and len(norm(t)) >= 3 for t in cfg["match_terms"]), "Missing semantic collision terms")
    need(cfg.get("made_for_kids") is False, "Audience not approved")
    need(isinstance(cfg.get("contains_synthetic_media"), bool), "Synthetic-content decision required")
    need(entry.get("sources") and all(s in cfg["description"] for s in entry["sources"]), "Source links missing")
    need(link in cfg["description"], "Canonical VOCE resource link missing")
    return cfg

def marker(entry):
    return "VOCE release: " + entry["asset"]["sha256"]

def media_metadata(entry, cfg):
    return {"snippet": {"title": cfg["title"], "description": cfg["description"] + "\n\n" + marker(entry), "categoryId": "27", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": cfg["contains_synthetic_media"]}}

def check_file(path, expected):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    need(digest == expected, "Release checksum mismatch")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,codec_type,width,height", "-of", "json", str(path)], capture_output=True, check=True, text=True)
    info = json.loads(probe.stdout)
    need(30 <= float(info["format"]["duration"]) <= 45, "Duration gate failed")
    v = [s for s in info["streams"] if s.get("codec_type") == "video"]
    a = [s for s in info["streams"] if s.get("codec_type") == "audio"]
    need(len(v) == 1 and v[0]["width"] == 720 and v[0]["height"] == 1280 and v[0]["codec_name"] == "h264" and any(s["codec_name"] == "aac" for s in a), "Encoding gate failed")

def request(url, method="GET", data=None, headers=None):
    try:
        with urlopen(Request(url, data=data, headers=headers or {}, method=method), timeout=90) as r:
            return r.status, dict(r.headers), r.read()
    except HTTPError as e:
        # Never print response bodies, token URLs or secret values. Only permit known OAuth error codes.
        hint = ""
        if url == TOKEN:
            try:
                code = json.loads(e.read(8192)).get("error")
                if code in {"invalid_client", "invalid_grant", "unauthorized_client", "invalid_request", "unsupported_grant_type", "invalid_scope", "access_denied"}:
                    hint = " (" + code + ")"
            except (ValueError, OSError, AttributeError, TypeError):
                pass
        raise GateError("HTTP " + str(e.code) + " from " + urlsplit(url).hostname + hint) from None
    except (URLError, TimeoutError, OSError):
        raise GateError("Network failure contacting " + urlsplit(url).hostname) from None

def oauth():
    names = ["YOUTUBE_CLIENT_ID","YOUTUBE_CLIENT_SECRET","YOUTUBE_REFRESH_TOKEN"]
    values = [os.environ.get(n,"") for n in names]
    labels = ["client ID", "client secret", "refresh token"]
    for label, value in zip(labels, values):
        need(bool(value), "Missing OAuth " + label)
        need(value not in names and value.casefold().strip() not in {"client id","client secret","refresh token","refresh_token","secret","value","your client id","your client secret","your refresh token"}, "OAuth " + label + " contains a placeholder instead of the Google value")
        need(value == value.strip() and not any(c.isspace() for c in value), "OAuth " + label + " contains extra whitespace")
    need(values[0].endswith(".apps.googleusercontent.com") and len(values[0]) > len(".apps.googleusercontent.com"), "OAuth client ID is not a Google OAuth client ID (expected .apps.googleusercontent.com)")
    _, _, raw = request(TOKEN, "POST", urlencode(dict(client_id=values[0], client_secret=values[1], refresh_token=values[2], grant_type="refresh_token")).encode(), {"Content-Type":"application/x-www-form-urlencoded"})
    token = json.loads(raw).get("access_token")
    need(bool(token), "OAuth token response incomplete")
    return token

def call(token, endpoint, params):
    _, _, raw = request(API + endpoint + "?" + urlencode(params), headers={"Authorization":"Bearer " + token})
    return json.loads(raw)

def channel(token):
    c = call(token, "channels", {"part":"id,snippet,contentDetails","mine":"true","maxResults":50})
    items = c.get("items", [])
    need(len(items) == 1 and items[0].get("id") == CHANNEL, "OAuth token belongs to a different or ambiguous channel")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]

def get_video(token, vid):
    need(bool(VIDEO_ID.fullmatch(vid)), "Invalid video ID")
    items = call(token,"videos",{"part":"snippet,status,processingDetails","id":vid}).get("items",[])
    need(len(items) == 1 and items[0]["snippet"]["channelId"] == CHANNEL, "Cannot verify uploaded ID against channel")
    return items[0]

def catalog(token, playlist):
    ids, seen_pages = [], set()
    page = None
    while True:
        params = {"part":"contentDetails","playlistId":playlist,"maxResults":50}
        if page: params["pageToken"] = page
        data = call(token,"playlistItems",params)
        ids.extend(i["contentDetails"]["videoId"] for i in data.get("items", []))
        page = data.get("nextPageToken")
        if not page: break
        need(page not in seen_pages, "Playlist pagination repeated")
        seen_pages.add(page)
    need(len(ids) == len(set(ids)), "Catalog returned duplicate IDs; review required")
    need(bool(ids), "Catalog unexpectedly empty")
    out = []
    for start in range(0,len(ids),50):
        batch = ids[start:start+50]
        data = call(token, "videos", {"part":"snippet,status","id":",".join(batch),"maxResults":50})
        got = data.get("items", [])
        need({v["id"] for v in got} == set(batch), "Incomplete private/public metadata; review required")
        need(all(v["snippet"]["channelId"] == CHANNEL for v in got), "Unexpected channel in catalog")
        out.extend(got)
    return out

def exact_or_collision(entry,cfg,videos):
    exact, collisions = [], []
    title = norm(cfg["title"])
    terms = [norm(t) for t in cfg["match_terms"]]
    for v in videos:
        s = v["snippet"]
        if marker(entry) in s.get("description","") or title == norm(s.get("title","")):
            exact.append(v)
            continue
        combined = " " + norm(s.get("title","") + " " + s.get("description","")) + " "
        if any(" " + t + " " in combined for t in terms):
            collisions.append(v)
    return exact, collisions

def upload(token, path, metadata):
    n = path.stat().st_size
    hdr = {"Authorization": "Bearer "+token,"Content-Type":"application/json; charset=utf-8","X-Upload-Content-Length":str(n),"X-Upload-Content-Type":"video/mp4"}
    _, headers, _ = request(UPLOAD + "?" + urlencode({"uploadType":"resumable","part":"snippet,status"}),"POST",json.dumps(metadata).encode(),hdr)
    session = next((v for k,v in headers.items() if k.casefold()=="location"),"")
    u = urlsplit(session)
    need(u.scheme == "https" and u.hostname in {"www.googleapis.com","youtube.googleapis.com"} and u.path.startswith("/upload/youtube/v3/videos"), "Unexpected resumable endpoint")
    # One submission only. If the network fails, the durable registry lock remains.
    _, _, raw = request(session,"PUT",path.read_bytes(),{"Authorization":"Bearer "+token,"Content-Type":"video/mp4","Content-Length":str(n)})
    vid = json.loads(raw).get("id","")
    need(bool(VIDEO_ID.fullmatch(vid)), "Upload response missing video ID")
    return vid

def git(*args):
    subprocess.run(["git",*args],check=True,capture_output=True,text=True)

def persist(path,entry,message):
    # No force push. A changed main branch fails; an already-persisted lock prevents reruns.
    path.write_text(json.dumps(entry,indent=2,ensure_ascii=False)+"\n")
    git("add","--",str(path))
    git("commit","-m",message)
    git("push","origin","HEAD:main")

def observed_state(v):
    status = v.get("status", {})
    processing = v.get("processingDetails", {}).get("processingStatus")
    return {"id":v["id"], "privacy":status.get("privacyStatus"),"upload_status":status.get("uploadStatus"),"processing":processing}

def public_processed(v):
    state = observed_state(v)
    return state["privacy"]=="public" and state["upload_status"]=="processed" and state["processing"] in {"succeeded",None}

def verify_and_record(token,path,entry,vid):
    p = entry["publication"]
    p["api_video_id"] = vid
    p["status"] = "PROCESSING"
    p["method"] = "YouTube Data API v3"
    p["api_verification"] = {"checked_at":now(),"id":vid}
    persist(path,entry,"Record YouTube upload ID before public verification")
    for i in range(5):
        video = get_video(token,vid)
        need(marker(entry) in video.get("snippet",{}).get("description",""),"Uploaded ID lacks exact release marker")
        state = observed_state(video)
        p["api_verification"] = {"checked_at":now(),**state}
        if public_processed(video):
            p["status"] = "PUBLISHED"
            p["youtube_url"] = "https://www.youtube.com/shorts/" + vid
            p["blocker"] = None
            p["published_verified_at"] = now()
            p["publication_day_utc"] = datetime.now(UTC).date().isoformat()
            persist(path,entry,"Record verified public YouTube Short")
            print("PUBLISHED",p["youtube_url"])
            return
        if state["upload_status"] in {"failed","rejected","deleted"} or state["processing"] in {"failed","terminated"}:
            break
        if i < 4: time.sleep(30)
    p["status"] = "API_REVIEW_REQUIRED"
    p["blocker"] = "Upload ID recorded but processed Public visibility not verified. Do not re-upload."
    persist(path,entry,"Record YouTube processing or visibility pending")
    raise GateError("YouTube has not confirmed processed public visibility")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--registry",type=Path,required=True)
    parser.add_argument("--mode",choices=["validate","preflight","publish"],default="validate")
    args=parser.parse_args()
    path=args.registry
    entry=load_entry(path)
    expected=os.environ.get("EXPECTED_REGISTRY_SHA256")
    if expected:
        need(bool(SHA256.fullmatch(expected)) and hashlib.sha256(path.read_bytes()).hexdigest()==expected,"Request registry snapshot mismatch")
    cfg=validate(path,entry)
    if args.mode=="validate":
        print("PASS: registry, asset reference and editorial gates")
        return
    p=entry["publication"]
    token=oauth()
    playlist=channel(token)
    all_videos=catalog(token,playlist)
    exact, collisions=exact_or_collision(entry,cfg,all_videos)
    print("Authenticated VOCE channel; inspected",len(all_videos),"uploads, exact matches:",len(exact),"semantic term matches:",len(collisions))
    if args.mode=="preflight":
        need(not collisions and len(exact)<=1,"Collision requires editorial review")
        if exact: print("Existing exact ID:",exact[0]["id"],exact[0]["status"].get("privacyStatus"))
        print("PASS: authenticated API preflight; no write performed")
        return
    # No write modes from alternate repos/refs or inside PRs.
    need(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main","Publication allowed only on trusted main")
    need(os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" or (os.environ.get("GITHUB_EVENT_NAME")=="push" and bool(expected)), "Explicit dispatch or immutable request required")
    git("config","user.name","github-actions[bot]")
    git("config","user.email","41898282+github-actions[bot]@users.noreply.github.com")
    if p.get("api_video_id"):
        existing=get_video(token,p["api_video_id"])
        need(marker(entry) in existing.get("snippet", {}).get("description",""),"Recorded video ID lacks exact release marker")
        if p.get("status")=="PUBLISHED" and public_processed(existing):
            print("ALREADY PUBLISHED", "https://www.youtube.com/shorts/"+existing["id"])
            return
        verify_and_record(token,path,entry,p["api_video_id"])
        return
    need(len(exact)<=1,"Multiple exact matches; manual review")
    if exact:
        need(exact[0]["status"].get("privacyStatus")=="public","Exact nonpublic item exists; use Studio to review; no reupload")
        # Only reconcile marker-authenticated prior submissions or an exact title with verified content.
        need(marker(entry) in exact[0]["snippet"].get("description",""),"Exact title already exists but asset identity unproven; review in Studio")
        verify_and_record(token,path,entry,exact[0]["id"])
        return
    need(not collisions,"Potential overlapping topic; no upload")
    need(p.get("status")=="PENDING","Previous submission state overrides upload; reconcile first")
    need(cfg.get("public_upload_eligible") is True,"Google API project ownership and current public-upload policy eligibility must be verified")
    today=datetime.now(UTC).date().isoformat()
    daily_slot_guard(path,entry,today)
    entry["series"]=publication_series(entry)
    print("Approved daily series:",entry["series"])
    asset=entry["asset"]
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["gh","release","download",asset["release_tag"],"--repo",REPO,"--pattern",asset["filename"],"--dir",d],check=True,capture_output=True)
        media=Path(d)/asset["filename"]
        check_file(media,asset["sha256"])
        p["status"]="SUBMISSION_STARTED"
        p["method"]="YouTube Data API v3"
        p["api_attempt"]={"started_at":now(),"run_id":os.environ.get("GITHUB_RUN_ID"),"asset_sha256":asset["sha256"]}
        p["blocker"]="Submission may have occurred; do not retry until channel reconciliation"
        persist(path,entry,"Lock exact asset before YouTube API submission")
        vid=upload(token,media,media_metadata(entry,cfg))
        verify_and_record(token,path,entry,vid)

if __name__=="__main__":
    try:
        main()
    except (GateError, subprocess.CalledProcessError, KeyError, ValueError, OSError) as exc:
        # Avoid printing raw subprocess stdout, network response bodies, or secret material.
        print("HOLD:", str(exc) if isinstance(exc,GateError) else type(exc).__name__)
        raise SystemExit(1)
