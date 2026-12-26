import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import render_voce_daily as r

DAY="2026-12-27"
def manifest(series="mcp", slug="tool-discovery"):
    link="https://voce.life/#guide"
    return {"date":DAY,"series":series,"language":"en","topic":"Illustrative renderer test","angle":"Test of visual composition only","title":"VOCE | Render QA fixture","editorial_approved":True,"non_overlap_reviewed":True,"resource_link":link,"sources":["https://modelcontextprotocol.io/"],"description":"QA only. https://modelcontextprotocol.io/ "+link,"match_terms":["renderer fixture","test scene"],"made_for_kids":False,"contains_synthetic_media":False,"history":{"test_only":True},"scenes":[
      {"heading":"A tool can be discovered","caption":"Conceptual illustration","visual":"network","labels":["APPLICATION","TOOL"],"narration":"An application can discover a tool using a documented interface. A clear description helps the application understand the available inputs and outputs."},
      {"heading":"A validated request","caption":"Permission and context matter","visual":"circuit","labels":["INPUT","CHECK","OUTPUT"],"narration":"A request should be validated before an operation is performed. This diagram is a conceptual animation, not a benchmark or a live system demonstration."},
      {"heading":"Learn through VOCE","caption":"Illustrative, not a live system","visual":"flow","labels":["DISCOVER","VALIDATE","VERIFY"],"narration":"Explore how intelligent tools can support research and education at [VOCE](/ˈvotʃe/) dot life. This is a visual quality test, not a published episode. No one left unheard."}]}

class RenderGates(unittest.TestCase):
    def path(self,series="mcp",slug="tool-discovery"):
        return Path("render-requests")/f"{DAY}-{series}-{slug}.json"
    def test_valid(self):
        x=r.validate(self.path(),manifest())
        self.assertEqual(x["tag"],"daily-2026-12-27-mcp-tool-discovery")
    def test_invalid_path_or_series(self):
        for p in ("../oops.json","render-requests/2026-12-27-other-bad.json"):
            with self.assertRaises(r.RenderError): r.validate(p,manifest())
        with self.assertRaises(r.RenderError): r.validate(self.path("health"),manifest())
    def test_only_approved(self):
        for key in ("editorial_approved","non_overlap_reviewed"):
            m=manifest();m[key]=False
            with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_require_voice_and_brand(self):
        m=manifest();m["scenes"][-1]["narration"]=m["scenes"][-1]["narration"].replace("dot life","website")
        with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_service_cta(self):
        m=manifest();m["scenes"][-1]["narration"]=m["scenes"][-1]["narration"].replace("tools","ideas")
        with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_visual_enum(self):
        m=manifest();m["scenes"][0]["visual"]="run code"
        with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_canonical_resource(self):
        for link in ("https://voce.life.evil.invalid/a","https://voce.life@evil.invalid/a","http://voce.life/a"):
            m=manifest();m["resource_link"]=link
            with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_sources_required_in_description(self):
        m=manifest();m["description"]="A long description with https://voce.life/#guide"
        with self.assertRaises(r.RenderError):r.validate(self.path(),m)
    def test_immutable_and_unique_batch(self):
        with self.assertRaises(r.RenderError):r.batch([("M",str(self.path()))])
        with patch.object(r,"read_manifest",side_effect=lambda p:(None,{"series":"mcp"})):
            with self.assertRaises(r.RenderError):r.batch([("A",str(self.path())),("A",str(self.path(slug="other-test")))])
        self.assertEqual(r.batch([("A","docs/test.md")]),[])
    def test_batch_three_series(self):
        with patch.object(r,"read_manifest",side_effect=lambda p:(None,{"series":r.REQUEST.fullmatch(p).group(2)})):
            self.assertEqual(len(r.batch([("A",str(self.path(s))) for s in r.SERIES])),3)
    def test_text_wrap(self):
        class D:
            def textlength(self,x,font=None):return len(x)*10
        self.assertEqual(r.wrap(D(),"This is a test",None,85,2),["This is","a test"])
        with self.assertRaises(r.RenderError):r.wrap(D(),"Extraordinarilylong",None,85,2)
if __name__=="__main__":unittest.main()
