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

if __name__=="__main__": unittest.main()
