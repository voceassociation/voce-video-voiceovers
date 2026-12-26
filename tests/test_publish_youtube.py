import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import publish_youtube as p

class Gates(unittest.TestCase):
    def entry(self):
        return {"language":"en","sources":["https://source.example"],"health_link":"https://voce.life/health-agent","asset":{"status":"RENDERED_VALIDATED","actions_status":"success","qa":{"decode":"PASS","duration_sec":36,"health_link_http":200},"release_tag":"daily-2026-12-23-abi","filename":"voce.mp4","sha256":"b"*64},"publication":{"status":"PENDING","youtube_api":{"approved":True,"non_overlap_reviewed":True,"title":"VOCE | Ankle-brachial index","description":"https://source.example https://voce.life/health-agent","match_terms":["ankle brachial","artériopathie"],"made_for_kids":False,"contains_synthetic_media":False}}}
    def cfg(self,e): return p.validate(Path("registry/2026-12-23-abi.json"),e)
    def test_valid(self): self.assertTrue(self.cfg(self.entry())["approved"])
    def test_unapproved_and_hash(self):
        e=self.entry(); e["publication"]["youtube_api"]["approved"]=False
        with self.assertRaises(p.GateError): self.cfg(e)
        e=self.entry();e["asset"]["sha256"]="bad"
        with self.assertRaises(p.GateError):self.cfg(e)
    def test_exact_and_collision(self):
        e=self.entry();c=self.cfg(e)
        rows=[{"id":"abcdefghijk","snippet":{"title":"VOCE | Ankle-brachial index","description":""}},{"id":"bbbbbbbbbbb","snippet":{"title":"L’artériopathie des jambes","description":""}},{"id":"ccccccccccc","snippet":{"title":"Syrebo robotics","description":""}}]
        exact,collision=p.exact_or_collision(e,c,rows)
        self.assertEqual(len(exact),1);self.assertEqual(len(collision),1)
    def test_marker(self):
        e=self.entry();c=self.cfg(e)
        exact,_=p.exact_or_collision(e,c,[{"id":"abcdefghijk","snippet":{"title":"Renamed","description":p.marker(e)}}])
        self.assertEqual(len(exact),1)
    def test_public_requires_processing(self):
        v={"id":"abcdefghijk","status":{"privacyStatus":"public","uploadStatus":"processed"},"processingDetails":{"processingStatus":"succeeded"}}
        self.assertTrue(p.public_processed(v));v["status"]["privacyStatus"]="private"
        self.assertFalse(p.public_processed(v));v["status"]["privacyStatus"]="public";v["status"]["uploadStatus"]="uploaded"
        self.assertFalse(p.public_processed(v))
    def test_wrong_channel(self):
        with patch.object(p,"call",return_value={"items":[{"id":"wrong"}]}):
            with self.assertRaises(p.GateError):p.channel("token")
    def test_incomplete_catalog(self):
        with patch.object(p,"call",side_effect=[{"items":[{"contentDetails":{"videoId":"abcdefghijk"}}]},{"items":[]}]):
            with self.assertRaises(p.GateError):p.catalog("token","uploads")
    def test_metadata(self):
        e=self.entry();m=p.media_metadata(e,self.cfg(e))
        self.assertEqual(m["status"]["privacyStatus"],"public")
        self.assertFalse(m["status"]["selfDeclaredMadeForKids"])
        self.assertIn(p.marker(e),m["snippet"]["description"])

class RequestGates(unittest.TestCase):
    def test_no_request(self):
        from scripts.resolve_youtube_request import resolve
        self.assertIsNone(resolve([("A","docs/test.md")]))
    def test_reject_modified_or_multiple(self):
        from scripts.resolve_youtube_request import resolve
        with self.assertRaises(p.GateError):
            resolve([("M","publication-requests/2026-12-24-abi.json")])
        with self.assertRaises(p.GateError):
            resolve([("A","publication-requests/2026-12-24-abi.json"),("A","publication-requests/2026-12-24-abi2.json")])

class DailySeriesGates(unittest.TestCase):
    def record(self, root, name, series=None, date="2026-12-26", status="PUBLISHED", digest="a"*64):
        path=root/(name+".json")
        e={"asset":{"sha256":digest},"publication":{"status":status,"publication_day_utc":date}}
        if series is not None: e["series"]=series
        path.write_text(json.dumps(e))
        return path

    def test_legacy_health_blocks_health_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            existing=self.record(root,"health")
            with self.assertRaises(p.GateError):
                p.daily_slot_guard(root/"new.json",{"asset":{"sha256":"b"*64}},"2026-12-26",[existing])
            for series in ("quantum-sdk","mcp"):
                p.daily_slot_guard(root/"new.json",{"series":series,"asset":{"sha256":"b"*64}},"2026-12-26",[existing])

    def test_each_series_only_once(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            records=[self.record(root,s,s,digest=str(i)*64) for i,s in enumerate(("health","quantum-sdk","mcp"),1)]
            for series in ("health","quantum-sdk","mcp"):
                with self.assertRaises(p.GateError):
                    p.daily_slot_guard(root/"new.json",{"series":series,"asset":{"sha256":"b"*64}},"2026-12-26",records)
            p.daily_slot_guard(root/"new.json",{"series":"mcp","asset":{"sha256":"b"*64}},"2026-12-27",records)

    def test_unknown_series_rejected(self):
        for s in ("sports","",None,[],1):
            with self.assertRaises(p.GateError): p.publication_series({"series":s})

    def test_unresolved_prior_blocks_all_series(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for status in p.UNRESOLVED:
                existing=self.record(root,"prior","quantum-sdk",date="2026-12-25",status=status)
                for series in ("health","quantum-sdk","mcp"):
                    with self.assertRaises(p.GateError):
                        p.daily_slot_guard(root/"new.json",{"series":series},"2026-12-26",[existing])

    def test_no_reuse_of_published_asset_across_series_or_days(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            existing=self.record(root,"prior","quantum-sdk",date="2026-12-25")
            with self.assertRaises(p.GateError):
                p.daily_slot_guard(root/"new.json",{"series":"mcp","asset":{"sha256":"a"*64}},"2026-12-26",[existing])

    def test_new_technology_resource_and_legacy_health_link(self):
        e=Gates().entry()
        self.assertEqual(p.canonical_resource(e),"https://voce.life/health-agent")
        e["series"]="quantum-sdk"
        e["resource_link"]="https://voce.life/quantique"
        e["asset"]["qa"]["resource_link_http"]=200
        e["publication"]["youtube_api"]["description"]+=" https://voce.life/quantique"
        self.assertTrue(Gates().cfg(e)["approved"])
        for invalid in ("https://voce.life.evil.invalid/quantique","http://voce.life/quantique","https://voce.life@evil.invalid/quantique"):
            e["resource_link"]=invalid
            with self.assertRaises(p.GateError): p.canonical_resource(e)

if __name__=="__main__": unittest.main()
