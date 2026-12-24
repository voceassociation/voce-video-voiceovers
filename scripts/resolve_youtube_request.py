"""Resolve a single newly added immutable request from a GitHub push. No secrets."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from scripts.publish_youtube import REGISTRY, SHA256, GateError, need
REQ = re.compile(r"publication-requests/\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.json")
def resolve(changes):
    relevant=[(status,path) for status,path in changes if path.startswith("publication-requests/")]
    if not relevant: return None
    need(len(relevant)==1 and relevant[0][0]=="A" and bool(REQ.fullmatch(relevant[0][1])),"Only one new immutable publication request is permitted")
    data=json.loads(Path(relevant[0][1]).read_text())
    need(set(data)=={"registry","mode","registry_sha256"},"Invalid request fields")
    need(bool(REGISTRY.fullmatch(data["registry"])),"Invalid registry request")
    need(data["mode"] in {"preflight","publish"},"Invalid request mode")
    need(bool(SHA256.fullmatch(data["registry_sha256"])),"Registry snapshot digest required")
    need(hashlib.sha256(Path(data["registry"]).read_bytes()).hexdigest()==data["registry_sha256"],"Registry snapshot mismatch")
    return data
def main():
    before=os.environ["BEFORE"]
    after=os.environ["AFTER"]
    need(bool(re.fullmatch(r"[0-9a-f]{40}",before)) and bool(re.fullmatch(r"[0-9a-f]{40}",after)),"Invalid push SHAs")
    output=subprocess.check_output(["git","diff","--name-status","--no-renames",before,after],text=True)
    changes=[tuple(line.split("\t",1)) for line in output.splitlines() if "\t" in line]
    result=resolve(changes)
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:
        if result is None: f.write("run=false\n")
        else:
            f.write("run=true\n")
            for k,v in result.items():f.write(f"{k}={v}\n")
if __name__=="__main__":
    try: main()
    except (GateError,ValueError,OSError,KeyError,subprocess.CalledProcessError) as e:
        print("HOLD:",str(e) if isinstance(e,GateError) else type(e).__name__)
        raise SystemExit(1)
