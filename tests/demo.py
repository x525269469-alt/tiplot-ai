"""Synthetic inputs only, no real flight data."""
import csv
import math
from pathlib import Path

folder = Path(__file__).resolve().parents[1] / "examples"
with (folder / "demo-synthetic.csv").open("w",newline="",encoding="utf-8-sig") as file:
    out=csv.writer(file)
    out.writerow("time_ms,lat,lon,altitude_m,speed_mps,roll_deg,pitch_deg,yaw_deg,电池电压(V),电流(A),剩余电量(%),卫星数,HDOP".split(","))
    for i in range(601):
        t=i/10
        out.writerow([i*100,round(10+0.0001*math.cos(t/10),7),round(20+0.0001*math.sin(t/10),7),
            min(20,2*t,2*(60-t)),2,31 if i==240 else round(math.sin(t)*2,2),
            round(math.cos(t),2),round(t*6,1),19.6 if i==240 else round(24-t/50,2),
            28 if i==240 else 10,round(90-t/4,2),7 if 420<=i<=428 else 16,2.2 if 420<=i<=428 else .8])
(folder / "minimal-synthetic.csv").write_text("timestamp,高度(m)\n0,1\n1,2\n2,3\n",encoding="utf-8-sig")
