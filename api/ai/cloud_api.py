"""OpenAI-compatible HTTPS requests. Credentials never enter the public settings."""
import base64
import ctypes
from ctypes import wintypes
import http.client
import json
import os
from pathlib import Path
import re
import ssl
from urllib.parse import urlsplit

BASE = "https://api.deepseek.com"
MODEL = "deepseek-flash"


class APIError(ValueError):
    """Safe to display. Never pass through provider bodies or headers."""


def endpoint(value):
    try:
        if not isinstance(value, str) or not value.isascii() or len(value) > 512:
            raise ValueError
        if re.search(r"[\\\s?#@]", value):
            raise ValueError
        u = urlsplit(value)
        if u.scheme != "https" or not u.hostname or u.port == 0:
            raise ValueError
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", u.hostname):
            raise ValueError
        path = u.path.rstrip("/")
        if not re.fullmatch(r"[a-zA-Z0-9._~/-]*", path):
            raise ValueError
        if not path.endswith("/chat/completions"):
            path += "/chat/completions"
        return u.hostname, u.port or 443, path
    except ValueError:
        raise APIError("请填写可信的 HTTPS Base URL，不要包含账号、密钥、查询参数或空格。") from None


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def protect(raw, decrypt=False):
    # Windows DPAPI, current user, no UI and no machine-wide fallback.
    buf = ctypes.create_string_buffer(raw)
    src, dst = Blob(len(raw), ctypes.addressof(buf)), Blob()
    lib = ctypes.windll.crypt32
    fn = lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise APIError("Windows 凭据保护不可用，请用当前账户重新输入密钥。")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.data))


def seal(base_url, key):
    raw = json.dumps([endpoint(base_url), key]).encode()
    return base64.b64encode(protect(raw)).decode()


def unseal(token, base_url):
    try:
        dest, key = json.loads(protect(base64.b64decode(token), True))
        if tuple(dest) == endpoint(base_url):
            return key
    except (ValueError, TypeError, OSError, AttributeError):
        pass
    return ""


def read_file():
    path = Path(os.environ.get("TIPLOT_API_CONFIG") or Path(__file__).with_name("api_config.json"))
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError
        if not data.get("api_key"):
            return None
        return {k:data[k].strip() for k in ("api_key","model","base_url")}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, AttributeError, KeyError):
        raise APIError("api_config.json 格式错误，请检查三项配置和英文双引号。") from None


def check_key(key):
    if not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,2048}", key):
        raise APIError("请输入 API Key。更换服务地址后请重新输入，勿包含 Bearer 或空格。")


def prompt_for(report):
    if report is None:
        return "只回复 OK。"
    metrics = [{k:m[k] for k in ("name","unit","count","low","mean","high")} for m in report["metrics"]]
    evidence = {k:report[k] for k in ("duration","rows","events","unusual")}
    evidence["metrics"] = metrics
    return ("你负责复盘博睿 X9 四旋翼飞行记录。只依据以下统计，用简体中文纯文本分段撰写约500至800字，"
            "数据不足时宁可简短。依次给出飞行概况、值得复核的事件、可能解释和按优先级排列的改进建议。"
            "引用原数值、单位和相对秒数。每条建议说明依据和验证方法。区分观测与推测，缺失项明确说明。"
            "记录时长不等于留空时长，峰值和少见组合不证明故障，不编造飞行阶段、原因或阈值，"
            "不给出飞控参数修改值或适航判断。\n" + json.dumps(evidence, ensure_ascii=False, allow_nan=False))


def complete(cfg, report=None):
    host, port, path = endpoint(cfg["base_url"])
    key = cfg.get("api_key")
    check_key(key)
    payload = {"model":cfg["model"], "messages":[{"role":"user","content":prompt_for(report)}],
               "stream":False, "max_tokens":2048 if report is not None else 128}
    if host == "api.deepseek.com":
        payload["thinking"] = {"type":"disabled"}
    conn = http.client.HTTPSConnection(host, port, timeout=120, context=ssl.create_default_context())
    try:
        conn.request("POST", path, json.dumps(payload,ensure_ascii=False,allow_nan=False).encode(),
                     {"Authorization":"Bearer "+key, "Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            hint = {400:"检查模型和请求格式",401:"检查 API Key",402:"检查账户余额",
                    403:"检查模型权限",404:"检查地址或模型名称",422:"检查参数",
                    429:"请求过多或额度不足，请稍后重试"}.get(response.status,"检查服务地址或稍后重试")
            raise APIError(f"API 返回 HTTP {response.status}，{hint}。")
        choice = json.loads(response.read(512000))["choices"][0]
        if choice.get("finish_reason") == "length":
            raise APIError("回复超出长度限制，请选择适合短报告的模型。")
        answer = choice["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise APIError("API 未返回正文，请检查模型是否支持 Chat Completions。")
        return answer.strip().replace(key, "[已隐藏]")[:8000]
    except APIError:
        raise
    except TimeoutError:
        raise APIError("API 响应超时，请稍后重试。") from None
    except ssl.SSLError:
        raise APIError("HTTPS 证书验证失败，请核对服务地址和系统时间。") from None
    except (OSError, http.client.HTTPException):
        raise APIError("网络连接失败，请检查联网状态和 Base URL。") from None
    except (TypeError, KeyError, ValueError, IndexError, AttributeError):
        raise APIError("接口响应不符合 Chat Completions 格式。") from None
    finally:
        conn.close()
