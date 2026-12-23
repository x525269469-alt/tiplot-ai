import http.client
import json
import re
from . import cloud_api

DEFAULTS = dict(mode="builtin", port=11434, base_url=cloud_api.BASE, model="", auto=True, angle="rad", time="auto", fields={})


def validate(values):
    if not isinstance(values, dict):
        raise ValueError("设置格式无效。")
    cfg = {k:values.get(k,v) for k,v in DEFAULTS.items()}
    if cfg["mode"] not in ("builtin","ollama","compat","cloud") or type(cfg["auto"]) is not bool:
        raise ValueError("请选择分析方式。")
    if cfg["angle"] not in ("rad","deg") or cfg["time"] not in ("auto","s","ms","us","ns"):
        raise ValueError("请检查时间和角度单位。")
    if type(cfg["port"]) is not int or not 1 <= cfg["port"] <= 65535:
        raise ValueError("端口范围为 1 至 65535。")
    if not isinstance(cfg["fields"],dict) or not all(isinstance(v,str) and len(v)<128 for v in cfg["fields"].values()):
        raise ValueError("请检查列名。")
    if cfg["mode"] == "cloud":
        cloud_api.endpoint(cfg["base_url"])
        if not isinstance(cfg["model"],str) or not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,180}", cfg["model"]):
            raise cloud_api.APIError("请填写服务商提供的 Model 模型标识。")
        return cfg
    cfg["base_url"] = cloud_api.BASE
    model = cfg["model"]
    if not isinstance(model,str) or (cfg["mode"] != "builtin" and (
        not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,128}", model) or "cloud" in model.lower() or "://" in model)):
        raise ValueError("请填写本机已部署的模型名称，禁止使用云模型。")
    return cfg


def infer(cfg, report=None):
    key = cfg.get("api_key")
    cfg = validate(cfg)
    if cfg["mode"] == "cloud":
        return cloud_api.complete(dict(cfg, api_key=key), report)
    if cfg["mode"] == "builtin":
        return "内置分析可用"
    prompt = "仅回复 OK"
    if report is not None:
        # Never include paths, original column labels, coordinates or free-text logs.
        evidence = {k:report[k] for k in ("duration","rows","events","unusual")}
        evidence["metrics"] = [{k:v for k,v in m.items() if k!="source"} for m in report["metrics"]]
        prompt = ("请用简体中文为博睿 X9 四旋翼撰写简短复盘。仅依据以下统计，引用数据和相对时间，"
                  "区分观察和推测，给出可复核的检查建议。记录时长不代表留空时间，"
                  "极值和少见点不等于故障。不得编造缺失信息、给出飞控调参值或适航判断。"
                  + json.dumps(evidence, ensure_ascii=False, allow_nan=False))
    ollama = cfg["mode"]=="ollama"
    payload = dict(model=cfg["model"], stream=False, messages=[{"role":"user","content":prompt}])
    if ollama:
        payload["options"] = {"temperature":0.1,"num_predict":700}
    else:
        payload.update(temperature=0.1,max_tokens=700)
    # Direct connection, no proxy or HTTP redirect handling.
    client = http.client.HTTPConnection("127.0.0.1", cfg["port"], timeout=90)
    try:
        client.request("POST", "/api/chat" if ollama else "/v1/chat/completions",
                       json.dumps(payload).encode(), {"Content-Type":"application/json"})
        res = client.getresponse()
        if res.status != 200:
            raise ValueError(f"本机模型返回 HTTP {res.status}，请检查模型名称和服务。")
        obj = json.loads(res.read(512000))
        answer = (obj if ollama else obj["choices"][0])["message"]["content"]
        answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()
        if not answer:
            raise ValueError("本机模型未返回正文。")
        return answer[:6000]
    finally:
        client.close()
