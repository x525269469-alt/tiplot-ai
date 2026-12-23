from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread, Event
from unittest.mock import patch
import json
import sys
import tempfile
import time
import unittest
import math
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
from ai.csv_data import read_log
from ai.analysis import summarize
from ai.local_model import infer, validate
from ai.service import Analysis


class Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=ROOT/".work")
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.sample = read_log(ROOT / "examples/demo-synthetic.csv", {})[1]

    def csv(self, text, cfg=None, encoding="utf-8-sig"):
        path = self.folder/"test.csv"
        path.write_text(text, encoding=encoding)
        return read_log(path, cfg or {})

    def test_evidence(self):
        report = summarize(*self.sample)
        self.assertEqual(report["duration"], 60)
        self.assertEqual(len(report["metrics"]), 10)
        self.assertIn("24.00", report["summary"])
        self.assertTrue(any("19.60 V" in s and "28.00 A" in s for s in report["tips"]))
        self.assertTrue(any("轨迹" in s for s in report["notes"]))
        self.assertTrue(any("卫星数" in s for s in report["events"]))
        json.dumps(report, allow_nan=False)

    def test_text_and_radians(self):
        data, payload = self.csv("timestamp,roll\n2024-01-01T10:01:01.0,0\n2024-01-01T10:01:02.5,1\n")
        self.assertEqual(data.timestamp.iloc[1], 1500000)
        self.assertAlmostEqual(payload[0].roll.iloc[1], math.degrees(1))

    def test_chinese_units(self):
        data, payload = self.csv("时间戳(ms);俯仰角(度);电压(mV);地速(km/h)\n100;0;23300;36\n350;90;21200;72\n",encoding="gb18030")
        self.assertAlmostEqual(data.pitch.iloc[-1],math.pi/2)
        self.assertEqual(payload[0].speed.iloc[0],10)
        self.assertAlmostEqual(payload[0].voltage.iloc[0],23.3)
        self.assertEqual(payload[0].t.iloc[-1],.25)

    def test_mapping(self):
        data, payload = self.csv("tick,ax,roll\n0,0,0\n100,90,180\n",
            {"fields":{"time":"tick","pitch":"ax"},"angle":"deg","time":"us"})
        self.assertAlmostEqual(data.roll.iloc[-1],math.pi)
        self.assertAlmostEqual(payload[0].t.iloc[-1],.0001)
        self.assertEqual(payload[0].pitch.iloc[-1],90)

    def test_invalid(self):
        for text in ("foo,bar\n1,2","time,speed\n1,0\n0,1","time,foo\n?bad,2","time,foo\n"):
            with self.assertRaises(ValueError):
                self.csv(text)

    def test_partial(self):
        _, payload = self.csv("时间,卫星数\n12:01:01,7\n12:01:01,\n12:01:03,9\n")
        r = summarize(*payload)
        self.assertEqual(r["duration"],2)
        self.assertEqual(r["metrics"][0]["count"],2)
        self.assertIn("不足",str(r["notes"]))
        self.assertIn("重复",str(r["notes"]))
        self.assertEqual(r["unusual"],[])

    def test_local_protocols(self):
        seen=[]
        class Local(BaseHTTPRequestHandler):
            def do_POST(self):
                obj = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path,obj))
                if obj["model"]=="redirect":
                    self.send_response(302)
                    self.send_header("Location","/other")
                    self.end_headers()
                    return
                message={"message":{"content":"模拟本机回复"}}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(message if self.path=="/api/chat" else {"choices":[message]}).encode())
        server=HTTPServer(("127.0.0.1",0),Local)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever,daemon=True).start()
        report=summarize(*self.sample)
        report["metrics"][0]["source"]="private_location"
        for mode, path in [("compat","/v1/chat/completions"),("ollama","/api/chat")]:
            cfg=dict(mode=mode,model="model",port=server.server_port)
            self.assertEqual(infer(cfg,report),"模拟本机回复")
            self.assertEqual(seen[-1][0],path)
            prompt=seen[-1][1]["messages"][0]["content"]
            self.assertNotIn("private_location",prompt)
            self.assertNotIn("10.0001",prompt)
            self.assertIn("19.60",prompt)
        with self.assertRaises(ValueError):
            infer(dict(cfg,model="redirect"),report)
        self.assertEqual(len(seen),3)

    def test_block_cloud(self):
        for model in ("test:cloud","model-cloud","https://example.invalid"):
            with self.assertRaises(ValueError):
                validate({"mode":"ollama","model":model})
        for port in (0,65536,"remote"):
            with self.assertRaises(ValueError):
                validate({"port":port})
        self.assertNotIn("url",validate({"url":"https://example.invalid"}))

    def test_manual_and_fallback(self):
        app=Flask(__name__)
        service=Analysis(app,self.folder)
        client=app.test_client()
        self.assertEqual(client.post("/ai/settings",json={"auto":False,"mode":"compat","model":"demo"}).status_code,200)
        service.load("a",self.sample)
        self.assertEqual(client.get("/ai/report").json["status"],"idle")
        with patch("ai.service.infer",side_effect=TimeoutError):
            client.post("/ai/report")
            for _ in range(100):
                job=client.get("/ai/report").json
                if job["status"]=="done":
                    break
                time.sleep(.02)
            self.assertIn("error",job)
            self.assertEqual(job["report"]["rows"],601)

    def test_late_reply(self):
        app=Flask(__name__)
        service=Analysis(app,self.folder)
        started,release=Event(),Event()
        def wait(*args):
            started.set()
            release.wait(3)
            return "first"
        with patch("ai.service.infer",side_effect=wait):
            service.cfg=validate({"mode":"ollama","model":"stub"})
            service.load("a",self.sample)
            self.assertTrue(started.wait(3))
            service.cfg=validate({"auto":False})
            service.load("b",self.sample)
            release.set()
            time.sleep(.1)
            self.assertEqual(service.state,{"name":"b","status":"idle"})
