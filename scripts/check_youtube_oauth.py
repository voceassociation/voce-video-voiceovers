"""Read-only health check for the VOCE YouTube OAuth connection.
No upload, registry write, token output, or quota-intensive catalogue scan.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from scripts import publish_youtube as p

CONFIG = Path("config/youtube-oauth-lifecycle.json")

def check_lifecycle(cfg, current):
    mode = cfg.get("mode")
    p.need(mode in {"TESTING","PRODUCTION_PENDING_VALIDATION","PRODUCTION_AUTHENTICATED"}, "Unknown OAuth lifecycle state")
    if mode == "TESTING":
        deadline = datetime.fromisoformat(cfg["renew_before_utc"])
        p.need(deadline.tzinfo is not None, "Renewal deadline must be timezone-aware")
        remaining = (deadline-current).total_seconds()
        p.need(remaining > 0, "OAuth test-mode renewal deadline reached; obtain a fresh authorized token")
        if remaining <= 48*3600:
            return "WARN: OAuth test-mode renewal due within 48 hours"
    if mode == "PRODUCTION_PENDING_VALIDATION":
        return "WARN: production status or new-token validation pending"
    return "PASS: OAuth lifecycle monitoring active"

def health(cfg, current=None):
    current = current or datetime.now(timezone.utc)
    p.channel(p.oauth())
    print("PASS: authenticated expected VOCE channel; read-only probe")
    print(check_lifecycle(cfg,current))

def main():
    try:
        p.need(os.environ.get("GITHUB_REPOSITORY")==p.REPO and os.environ.get("GITHUB_REF")=="refs/heads/main", "Health probe allowed only on trusted main")
        health(json.loads(CONFIG.read_text()))
    except (p.GateError, ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print("HOLD:", str(exc) if isinstance(exc,p.GateError) else type(exc).__name__)
        raise SystemExit(1)

if __name__=="__main__":
    main()
