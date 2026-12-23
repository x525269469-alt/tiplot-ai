"""Normalise a copy for analysis. Keep source columns available to TiPlot."""
import re
import numpy as np
import pandas as pd

ALIASES = {
    "time": "timestamp time elapsed elapsedtime timems timeus 时间 时间戳 记录时间 飞行时间",
    "altitude": "altitude height alt relativealtitude relalt 高度 相对高度 飞行高度 海拔",
    "speed": "speed groundspeed gspeed horizontalvelocity 水平速度 地速 速度",
    "roll": "roll angleRoll 滚转 横滚 滚转角 横滚角",
    "pitch": "pitch anglePitch 俯仰 俯仰角",
    "yaw": "yaw heading 偏航 偏航角 航向 航向角",
    "voltage": "voltage voltagev batteryvoltage battvoltage batvolt vbat 电压 电池电压 总电压",
    "current": "current batterycurrent battcurrent 电流 电池电流",
    "battery": "batterypercent remainingpercent soc 剩余电量 电量 电池电量",
    "satellites": "gpssat satellites satellitesused satnum gpsnum numsat sats gpssats 星数 卫星数 卫星数量 GPS卫星数",
    "hdop": "hdop gpshdop 水平精度因子",
    "lat": "lat latitude 纬度",
    "lon": "lon lng longitude 经度",
}
UNITS = {
    "time": {"s":1, "秒":1, "ms":.001, "毫秒":.001, "us":1e-6, "微秒":1e-6, "ns":1e-9},
    "altitude": {"m":1,"米":1,"cm":.01,"mm":.001},
    "speed": {"m/s":1,"mps":1,"km/h":1/3.6,"kmh":1/3.6},
    "voltage": {"v":1,"mv":.001,"伏":1},
    "current": {"a":1,"ma":.001,"安":1},
    "battery": {"%":1},
}
for key in ("roll","pitch","yaw","lat","lon"):
    UNITS[key] = {"°":1,"deg":1,"度":1,"rad":180/np.pi,"弧度":180/np.pi}


def match(columns, key, custom):
    for col in columns:
        name = re.sub(r"[\s_\-()\[\]（）]", "", col.lower()).replace("μ","u").replace("µ","u")
        for alias in ALIASES[key].lower().split():
            if name.startswith(alias):
                suffix = name[len(alias):]
                if suffix in UNITS.get(key, {}):
                    return col, UNITS[key][suffix]
                if not suffix:
                    return col, None
        if col == custom.get(key):
            return col, None
    return None, None


def read_log(filename, cfg):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            data = pd.read_csv(filename, encoding=encoding, low_memory=False)
            if len(data.columns) == 1:
                data = pd.read_csv(filename, encoding=encoding, sep=None, engine="python")
            break
        except UnicodeDecodeError:
            if encoding == "gb18030":
                raise ValueError("请使用 UTF-8 或 GB18030 编码保存 CSV。")
    if data.empty:
        raise ValueError("CSV 没有数据行。")
    data.columns = data.columns.str.strip()
    if not data.columns.is_unique:
        raise ValueError("CSV 表头去空格后有重名列。")
    custom = cfg.get("fields", {})
    mapping = {}
    for key in ALIASES:
        choices = [custom[key]] if custom.get(key) in data.columns else data.columns
        mapping[key] = match(choices, key, custom)
    col, scale = mapping.pop("time")
    if not col:
        raise ValueError("找不到时间列。请在 AI 设置中填写 CSV 时间列名，再导入。")
    raw = data[col]
    numeric = pd.to_numeric(raw, errors="coerce")
    if numeric.notna().all():
        unit = cfg.get("time", "auto")
        if unit != "auto":
            scale = UNITS["time"][unit]
        if not scale:
            first = abs(numeric.iloc[0])
            scale = 1e-9 if first >= 1e17 else 1e-6 if first >= 1e14 else .001 if first >= 1e11 else 1
        seconds = (numeric.astype(float) - float(numeric.iloc[0])) * scale
        basis = f"{col} × {scale:g} s"
    else:
        if re.match(r"^\d{1,2}:\d\d:\d\d", str(raw.iloc[0])):
            dt = pd.to_timedelta(raw, errors="coerce")
        else:
            dt = pd.to_datetime(raw, format="mixed", utc=True, errors="coerce")
        seconds = (dt - dt.iloc[0]).dt.total_seconds()
        basis = f"{col}（时间文本）"
    if not np.isfinite(seconds).all() or (seconds.diff() < 0).any():
        raise ValueError("时间列含无效值或发生回退，请检查时间格式及顺序。")
    frame = pd.DataFrame({"t": seconds})
    sources = {}
    for key, (name, factor) in mapping.items():
        if not name:
            continue
        if key in ("roll","pitch","yaw") and factor is None:
            factor = 180/np.pi if cfg.get("angle","rad") == "rad" else 1
        vals = pd.to_numeric(data[name], errors="coerce").astype(float) * (factor or 1)
        frame[key] = vals.replace([np.inf, -np.inf], np.nan)
        sources[key] = name
        if factor not in (None, 1):
            sources[key] += f" × {factor:.5g}"
        if key in ("lat","lon","altitude","roll","pitch","yaw"):
            canonical = np.deg2rad(frame[key]) if key in ("roll","pitch","yaw") else frame[key]
            if key == name and key in ("roll","pitch","yaw") and factor == 1:
                data[key + "_deg"] = data[name]
                data[key] = canonical
            elif key not in data:
                data[key] = canonical
    data["timestamp_tiplot"] = seconds
    data["timestamp"] = seconds * 1e6
    return data, (frame, sources, basis)
