from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import json
import sys
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"api"))
from ai import cloud_api as cloud
from ai.local_model import infer
from ai.service import Analysis
from ai.analysis import summarize
from ai.csv_data import read_log


class CloudTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT/".work")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.file = self.root/"api_config.json"
        env = patch.dict(os.environ, TIPLOT_API_CONFIG=str(self.file))
        env.start()
        self.addCleanup(env.stop)
        self.cfg = dict(mode="cloud",base_url=cloud.BASE, model=cloud.MODEL,api_key="fake-test-value")
        self.report = summarize(*read_log(ROOT/"examples/demo-synthetic.csv",{})[1])

    def test_endpoint(self):
        for prefix in ("https://demo.example/v1/","https://demo.example/v1/chat/completions"):
            self.assertEqual(cloud.endpoint(prefix),("demo.example",443,"/v1/chat/completions"))
        for invalid in ("http://example.org","https://user:pass@demo.example","https://x?api_key=x","https://x#f","https://x:70000",""):
            with self.assertRaises(cloud.APIError):
                cloud.endpoint(invalid)

    def test_auth_redaction(self):
        self.report["metrics"][0]["source"]="sensitive-column"
        self.report["notes"].append("restricted")
        with patch("ai.cloud_api.http.client.HTTPSConnection") as conn:
            req=conn.return_value
            res=req.getresponse.return_value
            res.status=200
            res.read.return_value=json.dumps({"choices":[{"message":{"content":"测试结果"}}]}).encode()
            self.assertEqual(infer(self.cfg,self.report),"测试结果")
            method,path,body,headers=req.request.call_args.args
            self.assertEqual(path,"/chat/completions")
            self.assertEqual(method,"POST")
            self.assertEqual(headers["Authorization"],"Bearer fake-test-value")
            text=json.loads(body)["messages"][0]["content"]
            self.assertIn("19.60",text)
            for item in ("fake-test-value","10.0001","sensitive-column","restricted","demo-synthetic"):
                self.assertNotIn(item,text)
            infer(self.cfg)
            self.assertNotIn("19.60",json.loads(req.request.call_args.args[2])["messages"][0]["content"])

    def test_api_failures(self):
        with patch("ai.cloud_api.http.client.HTTPSConnection") as conn:
            res=conn.return_value.getresponse.return_value
            for status in (301,401,402,403,404,429,500):
                res.status=status
                with self.assertRaisesRegex(cloud.APIError,str(status)):
                    infer(self.cfg)
            self.assertEqual(conn.return_value.request.call_count,7)
            res.status=200
            for data in (b"invalid", b'{"choices":[]}',b'{"choices":[{"finish_reason":"length"}]}'):
                res.read.return_value=data
                with self.assertRaises(cloud.APIError):
                    infer(self.cfg)

    @unittest.skipUnless(sys.platform=="win32","Windows DPAPI")
    def test_saved_key(self):
        service=Analysis(Flask(__name__),self.root)
        self.assertEqual(service.cfg["mode"],"builtin")
        app=Flask(__name__)
        service=Analysis(app,self.root)
        client=app.test_client()
        self.assertEqual(client.post("/ai/settings",json=self.cfg).status_code,200)
        self.assertNotIn(b"fake-test-value",(self.root/"analysis.json").read_bytes())
        self.assertNotIn(b"fake-test-value",client.get("/ai/settings").data)
        restored=Analysis(Flask(__name__),self.root)
        self.assertEqual(restored.cfg["api_key"],self.cfg["api_key"])
        self.assertTrue(restored.public()["has_key"])
        with self.assertRaises(cloud.APIError):
            restored.resolve(dict(self.cfg,api_key="",base_url="https://other.example/v1"))
        client.post("/ai/settings",json={"mode":"builtin"})
        self.assertNotIn("protected",(self.root/"analysis.json").read_text())

    def test_file(self):
        self.file.write_text(json.dumps(self.cfg))
        service=Analysis(Flask(__name__),self.root)
        self.assertEqual(service.cfg["mode"],"cloud")
        self.assertTrue(service.public()["file_config"])
        self.assertNotIn("fake-test-value",json.dumps(service.public()))
        self.file.write_text("{bad")
        bad=Analysis(Flask(__name__),self.root)
        self.assertEqual(bad.cfg["mode"],"builtin")
        self.assertTrue(bad.warning)
