"""Read-only aggregate catalogue evidence; never publish private titles or descriptions."""
import json,re,sys
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from scripts import publish_youtube as p
from scripts.check_youtube_oauth import check_lifecycle

def main():
    day=datetime.now(timezone.utc).date().isoformat()
    path=Path("catalogue-requests")/(day+".json")
    req=json.loads(path.read_text())
    p.need(req["date"]==day,"Request must be for current UTC day")
    candidates=req["candidates"]
    p.need(isinstance(candidates,dict) and 1<=len(candidates)<=30,"Candidate count invalid")
    for key,terms in candidates.items():
        p.need(bool(re.fullmatch(r"[a-z0-9-]{3,80}",key)),"Invalid candidate label")
        p.need(isinstance(terms,list) and 1<=len(terms)<=40 and all(isinstance(t,str) and 2<=len(p.norm(t))<=120 for t in terms),"Invalid terms")
    print(check_lifecycle(json.loads(Path("config/youtube-oauth-lifecycle.json").read_text()),datetime.now(timezone.utc)))
    token=p.oauth()
    items=p.catalog(token,p.channel(token))
    print("PASS: authenticated expected VOCE channel")
    print("Audit date UTC:",day)
    print("Catalogue size:",len(items))
    print("Visibility counts:",dict(Counter(v.get("status",{}).get("privacyStatus","unknown") for v in items)))
    print("Public uploads today:",sum(v.get("status",{}).get("privacyStatus")=="public" and v.get("snippet",{}).get("publishedAt","").startswith(day) for v in items))
    corpus=[" "+p.norm(v["snippet"].get("title","")+" "+v["snippet"].get("description",""))+" " for v in items]
    for key,terms in candidates.items():
        matches=sum(any(" "+p.norm(t)+" " in s for t in terms) for s in corpus)
        print("Candidate",key,":",matches,"possible lexical matches")
    known={v["id"]:v for v in items}
    for vid in req.get("reconcile_ids",[]):
        p.need(isinstance(vid,str) and bool(p.VIDEO_ID.fullmatch(vid)),"Invalid known ID")
        v=known.get(vid)
        print("Known ID",vid,":",v["status"].get("privacyStatus","unknown") if v else "not in accessible uploads")
    for i,t in enumerate(req.get("reconciliation_terms",[])):
        print("Reconciliation term",i,":",sum(" "+p.norm(t)+" " in s for s in corpus),"possible matches")
    print("PASS: full accessible uploads list compared; no writes, no private metadata disclosed")
if __name__=="__main__":
    main()
