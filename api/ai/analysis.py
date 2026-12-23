"""Flight-specific nearest-neighbour screening, without remote inference."""
import numpy as np

METRICS = {
    "altitude": ("高度", "m"), "speed": ("速度", "m/s"),
    "roll": ("横滚", "°"), "pitch": ("俯仰", "°"), "yaw": ("航向", "°"),
    "voltage": ("电压", "V"), "current": ("电流", "A"),
    "battery": ("剩余电量", "%"), "satellites": ("卫星数", "颗"), "hdop": ("HDOP", ""),
}
ADVICE = {
    "roll": "对照横滚指令及转弯动作，检查是否存在非指令摆动。",
    "pitch": "对照俯仰指令及加减速动作，检查姿态跟踪。",
    "voltage": "对照同一时刻的电流、负载和电池规格，复核压降。",
    "current": "对照油门与电压曲线，查明电流峰值对应的动作。",
    "satellites": "对照定位状态与遮挡环境，复核卫星数变化。",
    "hdop": "结合定位类型与卫星数复核定位质量。",
    "speed": "核对当时的速度指令与飞行阶段。",
    "altitude": "对照爬升指令和高度基准，排查高度突变。",
    "battery": "结合实际耗电及返航记录复核剩余电量估算。",
}


def screen(frame):
    # Bound CPU and memory on long logs. Ignore angular wrap and coordinates.
    keys = [k for k in ADVICE if k in frame and frame[k].nunique() > 1]
    if not keys:
        return [], "没有可用于比较的变化量。"
    valid = frame[keys].dropna()
    if len(valid) < 30:
        return [], "有效联合样本不足 30 行，跳过近邻筛查。"
    def sample(table, limit):
        return table.iloc[np.linspace(0, len(table)-1, min(len(table),limit), dtype=int)]
    rows = sample(valid, 6000)
    reference = sample(rows, 256)
    scale = reference.std().replace(0, 1)
    x = (rows / scale).to_numpy()
    ref = (reference / scale).to_numpy()
    scores = []
    for chunk in np.array_split(x, (len(x)+255)//256):
        d2 = ((chunk[:,None,:] - ref[None,:,:])**2).sum(axis=2)
        scores.extend(np.sqrt(np.partition(d2, 5, axis=1)[:,5]))
    scores = np.asarray(scores)
    median = np.median(scores)
    threshold = max(1.5, median + 6 * np.median(np.abs(scores-median)))
    result = []
    for i in np.argsort(-scores):
        if scores[i] <= threshold or len(result) >= 3:
            break
        t = float(frame.t.loc[rows.index[i]])
        if any(abs(t-other[0]) < 2 for other in result):
            continue
        nearest = ref[np.argsort(((ref-x[i])**2).sum(axis=1))[:6]]
        j = np.argmax(np.abs(nearest-x[i]).mean(axis=0))
        result.append((t, keys[j], float(rows.iloc[i,j]), float(scores[i])))
    return result, f"近邻筛查使用 {len(rows)} 行、{len(ref)} 个参考点。少见组合也可能来自正常机动。"


def summarize(frame, sources, basis):
    metrics, events, tips, notes, missing = [], [], [], [], []
    t = frame.t
    def event(i, key, label):
        name, unit = METRICS[key]
        events.append(f"{t.loc[i]:.2f} s · {name}{label} {frame[key].loc[i]:.2f} {unit}")
        if ADVICE[key] not in tips:
            tips.append(ADVICE[key])
    for key, (title, unit) in METRICS.items():
        vals = frame[key].dropna() if key in frame else None
        if vals is None or vals.empty:
            missing.append(title)
            continue
        low, high = float(vals.min()), float(vals.max())
        metrics.append(dict(name=title, unit=unit, source=sources[key], count=len(vals),
                            low=round(low,3), high=round(high,3),
                            mean=None if key=="yaw" else round(float(vals.mean()),3)))
        if len(vals) != len(t):
            notes.append(f"{title}缺失或无效 {len(t)-len(vals)} 行，统计已排除。")
        if high == low:
            continue
        if key in ("voltage","satellites","battery"):
            event(vals.idxmin(), key, "最低值")
        if key in ("roll","pitch","current","hdop"):
            event(vals.abs().idxmax(), key, "绝对值峰值")
    if "voltage" in frame and "current" in frame and frame.voltage.nunique() > 1:
        row = frame.voltage.idxmin()
        current = frame.current.loc[row]
        if np.isfinite(current):
            tips[tips.index(ADVICE["voltage"])] = (
                f"{t.loc[row]:.2f} s 电压最低 {frame.voltage.loc[row]:.2f} V，同步电流 {current:.2f} A。"
                "对照前后负载和电池规格复核压降，不能仅凭最低电压判断电池状态。")
    dt = t.diff()
    step = dt[dt>0].median()
    if (dt == 0).any():
        notes.append(f"存在 {int((dt == 0).sum())} 个重复时间戳。")
    if dt.max() > step * 5:
        notes.append(f"{t.loc[dt.idxmax()]:.2f} s 前记录间隔达 {dt.max():.3f} s，请检查采样连续性。")
    if {"lat","lon"} <= set(frame.columns):
        gps = frame[["lat","lon"]]
        good = (gps.lat.abs() <= 90) & (gps.lon.abs() <= 180) & ((gps.lat != 0) | (gps.lon != 0))
        positions = np.deg2rad(gps.where(good))
        delta = positions.diff()
        hav = (np.sin(delta.lat/2)**2 + np.cos(positions.lat)*np.cos(positions.lat.shift())*np.sin(delta.lon/2)**2)
        distances = 12742000 * np.arcsin(np.sqrt(hav.clip(0,1)))
        if distances.notna().any():
            notes.append(f"有效相邻定位点的水平轨迹约 {distances.sum():.1f} m，含定位漂移，缺失段未跨越。")
    if missing:
        notes.append("数据不足，无法判断 · " + "、".join(missing))
    if not tips:
        tips.append("请核对列名与单位，补充姿态、电池和定位数据后再做比较。" if not metrics else
                    "将极值与对应的操作记录对照，补充同工况样本后再比较。")
    peaks, status = screen(frame)
    unusual = []
    for offset, key, value, score in peaks:
        title, unit = METRICS[key]
        unusual.append(f"{offset:.2f} s · {title} {value:.2f} {unit} · 近邻距离 {score:.2f}")
        if ADVICE[key] not in tips:
            tips.insert(0, ADVICE[key])
    duration = round(float(t.iloc[-1]), 4)
    summary = f"记录覆盖 {duration:g} 秒，识别到 {len(metrics)} 项指标。"
    if peaks:
        summary += f"优先核对 {peaks[0][0]:.2f} 秒附近的{METRICS[peaks[0][1]][0]}与飞行动作。"
    elif metrics:
        summary += "未筛出少见组合，仍需根据飞行阶段复核各项极值。"
    else:
        summary += "未识别到可分析的有效飞行指标。"
    return dict(duration=duration, rows=len(t), basis=basis, summary=summary,
                metrics=metrics, events=events, tips=tips, notes=notes,
                unusual=unusual, method=status)
