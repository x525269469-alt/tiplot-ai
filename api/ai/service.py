from pathlib import Path
import json
from threading import Lock, Thread

from flask import request
from .analysis import summarize
from . import cloud_api as cloud
from .local_model import infer, validate, DEFAULTS


class Analysis:
    def __init__(self, app, root):
        self.file = Path(root) / "analysis.json"
        self.lock = Lock()
        self.warning = ""
        self.connection_test = infer
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            self.cfg = validate(saved)
            if self.cfg["mode"] == "cloud":
                self.cfg["api_key"] = cloud.unseal(saved.get("protected"), self.cfg["base_url"])
                if not self.cfg["api_key"]:
                    self.warning = "密钥不可用，请重新填写并保存。"
                    self.cfg["mode"] = "builtin"
        except (ValueError, OSError, TypeError):
            self.cfg = DEFAULTS.copy()
            saved = {}
        self.file_config = None
        try:
            entry = cloud.read_file()
            if entry:
                cloud.check_key(entry["api_key"])
                checked = validate(dict(self.cfg, mode="cloud", **entry))
                self.file_config = entry
                if not saved.get("pause_file"):
                    self.cfg = dict(checked, api_key=entry["api_key"])
                    self.warning = ""
        except ValueError as exc:
            self.warning = str(exc)
            self.cfg = dict(DEFAULTS)
        self.snapshot = None
        self.state = {"status":"empty"}
        app.add_url_rule("/ai/report", "report", self.report, methods=["GET","POST"])
        app.add_url_rule("/ai/settings", "settings", self.settings, methods=["GET","POST"])
        app.add_url_rule("/ai/test", "test_ai", self.test, methods=["POST"])

    def public(self):
        return {**{k:self.cfg[k] for k in DEFAULTS},
                "has_key":bool(self.cfg.get("api_key") or self.file_config),
                "file_config":bool(self.file_config),
                "warning":self.warning,
                "provider":{k:(self.file_config or {}).get(k,v) for k,v in
                            (("base_url",cloud.BASE),("model",cloud.MODEL))}}

    def resolve(self, values):
        cfg = validate(values)
        if cfg["mode"] == "cloud":
            if self.file_config:
                return dict(cfg, **self.file_config)
            key = values.get("api_key") or ""
            if not key and self.cfg["mode"] == "cloud" and cloud.endpoint(cfg["base_url"]) == cloud.endpoint(self.cfg["base_url"]):
                key = self.cfg.get("api_key")
            cloud.check_key(key)
            cfg["api_key"] = key
        return cfg

    def settings(self):
        if request.method == "POST":
            try:
                cfg = self.resolve(request.get_json())
                saved = {k:cfg[k] for k in DEFAULTS}
                if self.file_config:
                    saved["pause_file"] = cfg["mode"] != "cloud"
                elif cfg["mode"] == "cloud":
                    saved["protected"] = cloud.seal(cfg["base_url"], cfg["api_key"])
                with self.lock:
                    tmp = self.file.with_suffix(".tmp")
                    tmp.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
                    tmp.replace(self.file)
                    self.cfg = cfg
                    self.warning = ""
            except ValueError as exc:
                return {"error":str(exc)}, 400
            except (OSError, AttributeError):
                return {"error":"无法加密或写入设置，请检查 Windows 账户与目录权限。"}, 400
        return self.public()

    def test(self):
        try:
            cfg = self.resolve(request.get_json())
            self.connection_test(cfg)
            return {"ok":True}
        except ValueError as exc:
            if isinstance(exc, cloud.APIError):
                return {"error":str(exc)}, 400
            return {"error":"请检查设置、模型名称和端口。"}, 400
        except Exception:
            return {"error":"连接失败，请检查模型服务。"}, 400

    def load(self, name=None, data=None):
        with self.lock:
            self.snapshot = (name, data) if data is not None else None
            self.state = {"name":name, "status":"idle" if self.snapshot else "empty"}
            if self.snapshot and self.cfg["auto"]:
                self.start()

    def report(self):
        with self.lock:
            if request.method == "POST" and self.snapshot and self.state["status"] not in ("running","model"):
                self.start()
            return dict(self.state, warning=self.warning)

    def start(self):
        name, data = self.snapshot
        self.state = {"name":name, "status":"running"}
        Thread(target=self.run, args=(self.state, data, self.cfg), daemon=True).start()

    def run(self, job, data, cfg):
        # Replacing the job on import detaches late results from previous flights.
        try:
            report = summarize(*data)
        except Exception:
            with self.lock:
                job.update(status="error", error="数据分析失败，请检查 CSV 数值与单位。")
            return
        use_model = cfg["mode"] != "builtin" and bool(report["metrics"])
        with self.lock:
            if job is not self.state:
                return
            job.update(report=report, mode=cfg["mode"], status="model" if use_model else "done")
        if use_model:
            try:
                answer = infer(cfg, report)
                with self.lock:
                    job.update(status="done", answer=answer, model=cfg["model"])
            except Exception as exc:
                detail = str(exc) if isinstance(exc, cloud.APIError) else "模型服务不可用，请检查设置。"
                with self.lock:
                    job.update(status="done", error=detail + " 已保留本机统计，可重新分析。")
