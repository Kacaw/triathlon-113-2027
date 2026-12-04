#!/usr/bin/env python3
"""
Intervals.icu API -> 2027 113 鐵人三項實績與 16 週週期儀表板自動同步腳本
執行環境：GitHub Actions（或本機），僅使用 Python 3 標準函式庫。
需要環境變數：
  INTERVALS_API_KEY  (於 Intervals.icu 設定頁 Developer Settings 取得)
選用環境變數：
  INTERVALS_ATHLETE_ID (預設 "0"，代表 API Key 所屬運動員)

說明：
  因 Strava API 條款限制，透過 Strava 匯入 Intervals.icu 的舊紀錄在 API 中僅回傳空白占位物件。
  本腳本會自動合併 scripts/history_baseline.json（2026/09/07–12/03 完整基準紀錄）與
  Intervals.icu API 即時原生紀錄（Coros ＋ MyWhoosh 直連），自動去重不重複計算。
"""
import base64
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
OUT_HTML = os.path.join(REPO_ROOT, "index.html")
BASELINE_FILE = os.path.join(SCRIPT_DIR, "history_baseline.json")
HISTORY_START = datetime.date(2026, 9, 7)

PLANNED_WEEKS = [
    {
        "w": "W1", "mon_date": "2026-12-07", "dates": "12/07–12/13", "phase": "P1", "phaseName": "基礎收尾高峰", "type": "normal",
        "swim": 1.6, "bike": 4.8, "run": 3.5, "tss": 580,
        "mon": "休息 或 40m Z1 恢復騎",
        "tue": "游 45m (10×100m 休20s) + 騎 55m Z2",
        "wed": "田徑場 400m×14（休60–75s，基礎期收尾）",
        "thu": "單車甜蜜點 2×20m @ 88–92% FTP (60m)",
        "fri": "游 50m (3×400m+200m) + 輕鬆跑 40m",
        "sat": "長騎 2h (50–55km，練 50g/h 補給) + 15m 轉換跑",
        "sun": "長跑 95m (16–17km 純有氧 Z2)",
        "focus": "銜接前 3 週 500+ 打底滿 4 週！單車首破 2 小時＋甜蜜點 2×20m。"
    },
    {
        "w": "W2", "mon_date": "2026-12-14", "dates": "12/14–12/20", "phase": "P1", "phaseName": "恢復＋校準 #1", "type": "deload",
        "swim": 1.3, "bike": 3.0, "run": 2.2, "tss": 360,
        "mon": "完全休息",
        "tue": "游 40m (6×100m 輕鬆技術) + 騎 45m Z1-Z2",
        "wed": "田徑場 400m×6（輕快流暢，維持彈性）",
        "thu": "單車 20m FTP 測試 (55m，新鮮雙腿精準校準)",
        "fri": "游 40m (1,400m 輕鬆巡航)",
        "sat": "長騎縮短 75m (輕鬆有氧)",
        "sun": "長跑縮短 65m (輕鬆有氧)",
        "focus": "收掉連 4 週 500+ 疲勞！週四用新鮮雙腿測 20m FTP，準備進專項建構。"
    },
    {
        "w": "W3", "mon_date": "2026-12-21", "dates": "12/21–12/27", "phase": "P2", "phaseName": "專項建構 I", "type": "normal",
        "swim": 1.6, "bike": 5.2, "run": 3.5, "tss": 600,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 45m (6×200m CSS閾值 休20s) + 騎 55m Z2",
        "wed": "早上自跑：1000m×5（閾值配速，休75–90s）",
        "thu": "單車閾值 3×10m @ 95–100% FTP (58m)",
        "fri": "游 50m (4×400m 練抬頭定位) + 輕鬆跑 40m",
        "sat": "長騎 2h15m (55–65km) + 15m 轉換跑",
        "sun": "長跑 95m (16km 穩定有氧)",
        "focus": "提前進入專項建構期！全面升級中長段閾值（200m 游／10m 閾值騎／1000m 跑）。"
    },
    {
        "w": "W4", "mon_date": "2026-12-28", "dates": "12/28–01/03", "phase": "P2", "phaseName": "專項建構 I", "type": "normal",
        "swim": 1.7, "bike": 5.5, "run": 3.6, "tss": 640,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 50m (6×200m 閾值) + 騎 55m Z2",
        "wed": "早上自跑：1600m×3（閾值巡航，休90s）",
        "thu": "單車低轉肌耐 3×10m @ 65–70rpm / 85–90% (58m)",
        "fri": "游 50m (2×800m 含定位) + 輕鬆跑 40m",
        "sat": "長騎 2h30m (65–70km，元旦連假) + 20m 轉換跑",
        "sun": "長跑 100m (17km 穩定有氧)",
        "focus": "趁元旦連假拉出 2.5 小時長騎，週四導入低轉速肌耐力，週五升級 2×800m。"
    },
    {
        "w": "W5", "mon_date": "2027-01-04", "dates": "01/04–01/10", "phase": "P2", "phaseName": "專項高峰 I", "type": "normal",
        "swim": 1.7, "bike": 5.8, "run": 3.8, "tss": 680,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 50m (7×200m 閾值) + 騎 55m Z2",
        "wed": "早上自跑：2000m×3（閾值配速，休2m）",
        "thu": "單車閾值 3×10m @ 95–100% FTP (58m)",
        "fri": "游 50m (2×800m+400m) + 輕鬆跑 40m",
        "sat": "長騎 2h45m (70–75km，含 2×20m 113賽速) + 20m 跑",
        "sun": "長跑 105m (18–19km 穩定長跑)",
        "focus": "專項第一波高峰（TSS ~680）：2000m×3 閾值跑＋長騎首加 113 賽速段。"
    },
    {
        "w": "W6", "mon_date": "2027-01-11", "dates": "01/11–01/17", "phase": "P2", "phaseName": "恢復週 #2", "type": "deload",
        "swim": 1.3, "bike": 3.4, "run": 2.4, "tss": 400,
        "mon": "完全休息",
        "tue": "游 40m (4×200m 輕鬆) + 騎 45m Z2",
        "wed": "早上自跑：1000m×3（輕鬆閾值）",
        "thu": "單車輕鬆騎 45m (Z2，不拚強度)",
        "fri": "游 40m (1,500m 輕鬆游)",
        "sat": "長騎縮短 90m (Z2 輕鬆踩)",
        "sun": "長跑縮短 70m (11–12km Z2)",
        "focus": "練 3 減 1（W3–W5 → W6）！吸收第一波專項負荷，檢視體重是否逼近 68–69 kg。"
    },
    {
        "w": "W7", "mon_date": "2027-01-18", "dates": "01/18–01/24", "phase": "P2", "phaseName": "專項強化 II", "type": "normal",
        "swim": 1.7, "bike": 6.0, "run": 3.7, "tss": 680,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 50m (4×300m 略快賽速 休20s) + 騎 55m Z2",
        "wed": "早上自跑：1600m×4（12K 目標賽速，休90s）",
        "thu": "單車高甜蜜點 2×20m @ 92–96% FTP (60m)",
        "fri": "游 50m (1,500m 連續游) + 輕鬆跑 40m",
        "sat": "長騎 3h (75–80km，含 2×25m 賽速) + 20m 轉換跑",
        "sun": "長跑 95m (16–17km Z2)",
        "focus": "單車首次突破 3 小時（75–80 km），週五進入 1,500m 連續游不休。"
    },
    {
        "w": "W8", "mon_date": "2027-01-25", "dates": "01/25–01/31", "phase": "P3", "phaseName": "巔峰建構", "type": "normal",
        "swim": 1.8, "bike": 6.3, "run": 3.8, "tss": 720,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 50m (5×300m 休20s) + 騎 55m Z2",
        "wed": "早上自跑：2000m×3（12K 目標賽速，休2m）",
        "thu": "單車 113 連續巡航 1×35m @ 80–85% FTP (55m)",
        "fri": "游 50m (1,600m 連續游) + 輕鬆跑 40m",
        "sat": "長騎 3h15m (80km，練 65–70g/h 補給) + 25m 跑",
        "sun": "長跑 100m (17–18km Z2)",
        "focus": "TSS 站上 720！單車距離推到 80 km，週四練 35 分鐘連續賽速巡航。"
    },
    {
        "w": "W9", "mon_date": "2027-02-01", "dates": "02/01–02/07", "phase": "P3", "phaseName": "春節訓練營", "type": "normal",
        "swim": 1.8, "bike": 6.6, "run": 3.8, "tss": 760,
        "mon": "休息 或 45m Z1 恢復騎",
        "tue": "游 50m (5×300m 休20s) + 騎 55m Z2",
        "wed": "早上自跑：3000m×2（12K 賽速，休2.5m）",
        "thu": "單車高甜蜜點 2×20m @ 92–96% FTP (60m)",
        "fri": "游 50m (1,700m 連續游) + 輕鬆跑 40m",
        "sat": "🔥 春節長騎 3h15–3h30 (85km) + 20m 轉換跑",
        "sun": "長跑 100m (17–18km 穩定有氧)",
        "focus": "趁春節連假時間充裕吃下高量訓練營（TSS ~760），3000m×2 替 B 賽熱機！"
    },
    {
        "w": "W10", "mon_date": "2027-02-08", "dates": "02/08–02/14", "phase": "P3", "phaseName": "恢復週 #3", "type": "deload",
        "swim": 1.4, "bike": 3.5, "run": 2.4, "tss": 420,
        "mon": "完全休息",
        "tue": "游 40m (4×200m 輕鬆水感) + 騎 45m Z2",
        "wed": "早上自跑：1000m×3（12K 賽速開腳，不累積疲勞）",
        "thu": "單車輕鬆騎 45m（含 2×8m 賽速維持手感）",
        "fri": "游 45m (1,500m 輕鬆巡航)",
        "sat": "長騎縮短 90m (Z2 輕鬆踩)",
        "sun": "長跑縮短 65m (輕鬆有氧)",
        "focus": "練 3 減 1（W7–W9 → W10）！徹底恢復並替下週 2/21 12K B 賽養出新鮮雙腿。"
    },
    {
        "w": "W11", "mon_date": "2027-02-15", "dates": "02/15–02/21", "phase": "P3", "phaseName": "B 級賽事週", "type": "brace",
        "swim": 1.5, "bike": 3.6, "run": 2.8, "tss": 500,
        "mon": "完全休息",
        "tue": "游 45m (4×300m 輕鬆巡航) + 騎 45m Z2",
        "wed": "田徑場 400m×6（陪兒子輕鬆開腳）",
        "thu": "單車輕鬆騎 45m（含 3×3m 賽速維持手感）",
        "fri": "游 45m (1,500m 輕鬆水感)",
        "sat": "輕鬆單車 60m Z1-Z2（留腿給週日比賽）",
        "sun": "🏁 2/21 12K 路跑 B 級賽（新鮮雙腿全力驗收！）",
        "focus": "W10 剛恢復完、週六主動保腿，2/21 12K B 賽準備跑出漂亮成績！"
    },
    {
        "w": "W12", "mon_date": "2027-02-22", "dates": "02/22–02/28", "phase": "P3", "phaseName": "113 終極模擬", "type": "normal",
        "swim": 1.8, "bike": 6.5, "run": 3.2, "tss": 760,
        "mon": "完全休息（B 賽後恢復）",
        "tue": "游 50m (4×300m) + 騎 50m Z1 恢復騎",
        "wed": "輕鬆跑 45m（B 賽後保護，不跑間歇）",
        "thu": "單車 113 連續巡航 1×35m @ 80–85% FTP (55m)",
        "fri": "游 50m (1,900m 一次游完 113 距離模擬)",
        "sat": "🔥 終極模擬日：2/27 長騎 3h15–3h30 (85–90km) + 10km 轉換跑",
        "sun": "輕鬆恢復跑 50m 或完全休息（接 228 連假充分恢復）",
        "focus": "113 最關鍵的一週（TSS ~760）！2/27 完整演練 90km 補給、裝備與轉換跑。"
    },
    {
        "w": "W13", "mon_date": "2027-03-01", "dates": "03/01–03/07", "phase": "P3", "phaseName": "恢復過渡 #4", "type": "deload",
        "swim": 1.5, "bike": 3.8, "run": 2.7, "tss": 460,
        "mon": "完全休息（228 連假補眠）",
        "tue": "游 45m (4×300m 輕鬆巡航) + 騎 45m Z2",
        "wed": "早上自跑：8 km 穩定節奏跑（113 目標半馬配速）",
        "thu": "單車 50m（含 2×12m 113 比賽瓦數）",
        "fri": "游 45m (1,600m 巡航)",
        "sat": "長騎縮短 105m (50km 輕鬆巡航) + 10m 轉換跑",
        "sun": "長跑縮短 75m (12–13km 輕鬆有氧)",
        "focus": "吸收終極模擬疲勞；3/7 起正式停止減重熱量赤字，體重定型於 66–68 kg！"
    },
    {
        "w": "W14", "mon_date": "2027-03-08", "dates": "03/08–03/14", "phase": "P4", "phaseName": "調整賽週", "type": "crace",
        "swim": 1.5, "bike": 3.5, "run": 2.4, "tss": 460,
        "mon": "完全休息",
        "tue": "游 45m (6×100m 賽速抓水) + 騎 45m Z2",
        "wed": "早上自跑：1000m×3（113 賽速，休90s）",
        "thu": "單車 45m（含 2×10m 113 比賽瓦數）",
        "fri": "游 45m (1,400m 輕鬆水感)",
        "sat": "🏁 3/13 太平洋馬拉松 12K（以 113 半馬配速順跑，勿力竭）",
        "sun": "輕鬆長騎 90m（Z2 排乳酸、活動雙腿）",
        "focus": "報 12K 當作最後一次 113 賽速節奏課順跑完賽，保護兩週後的 A 賽。"
    },
    {
        "w": "W15", "mon_date": "2027-03-15", "dates": "03/15–03/21", "phase": "P4", "phaseName": "減量 Taper", "type": "deload",
        "swim": 1.3, "bike": 3.0, "run": 1.9, "tss": 350,
        "mon": "完全休息",
        "tue": "游 40m (6×100m 賽速抓水) + 騎 45m Z2",
        "wed": "田徑場 400m×6（陪兒子輕快開腳，休90s）",
        "thu": "單車 45m（含 3×5m 113 賽速瓦數）",
        "fri": "游 40m (1,200m 輕鬆水感)",
        "sat": "最後長騎 75m（輕鬆＋10m 賽速）+ 10m 轉換跑",
        "sun": "輕鬆跑 50m（含 4 趟 20s 加速跑）",
        "focus": "減量期把總量降約 45%，保留短段賽速維持神經彈性；檢查器材與胎壓。"
    },
    {
        "w": "W16", "mon_date": "2027-03-22", "dates": "03/22–03/27", "phase": "P4", "phaseName": "113 比賽週", "type": "arace",
        "swim": 0.7, "bike": 1.1, "run": 0.6, "tss": 380,
        "mon": "完全休息（打包檢查清單）",
        "tue": "游 30m (1,000m 輕鬆水感) + 騎 35m Z1-Z2",
        "wed": "輕鬆跑 30m（含 3 趟 20s 加速跑）",
        "thu": "單車 30m（含 2×3m 賽速開腳，開始碳水超補）",
        "fri": "休息＋交車報到（可輕游 10m 或散步 15m）",
        "sat": "🏆 3/27 113 鐵人三項正式開賽！穩配速、照表補給！",
        "focus": "TSB 回彈至 +8 至 +15，週四起碳水超補、早睡補眠，享受比賽！"
    },
]


def api_get(path, api_key):
    url = f"https://intervals.icu{path}"
    token = base64.b64encode(f"API_KEY:{api_key}".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Basic {token}",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        print(f"HTTP {e.code} calling {path}: {body}", file=sys.stderr)
        raise


def map_sport(t):
    t = (t or "").lower()
    if "swim" in t:
        return "Swim"
    if "ride" in t or "bike" in t or "cycl" in t:
        return "Bike"
    if "run" in t:
        return "Run"
    return "Other"


def fmt_pace_run(mps):
    if not mps or mps <= 0:
        return ""
    sec_km = 1000.0 / mps
    mm = int(sec_km // 60)
    ss = int(round(sec_km % 60))
    if ss == 60:
        mm += 1
        ss = 0
    return f"{mm}:{ss:02d}/km"


def fmt_pace_swim(sec, km):
    if not km or km <= 0 or not sec or sec <= 0:
        return ""
    sec100 = sec / (km * 10.0)
    mm = int(sec100 // 60)
    ss = int(round(sec100 % 60))
    if ss == 60:
        mm += 1
        ss = 0
    return f"{mm}:{ss:02d}/100m"


def load_baseline():
    if not os.path.exists(BASELINE_FILE):
        return []
    with open(BASELINE_FILE, "r", encoding="utf-8") as fp:
        return json.load(fp)


def fetch_intervals_data():
    api_key = os.environ.get("INTERVALS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少環境變數 INTERVALS_API_KEY")
    athlete_id = os.environ.get("INTERVALS_ATHLETE_ID", "0").strip() or "0"

    tw_now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)
    today = tw_now.date()
    oldest = HISTORY_START.isoformat()
    newest = today.isoformat()

    acts = api_get(f"/api/v1/athlete/{athlete_id}/activities?oldest={oldest}&newest={newest}", api_key)
    wellness = api_get(f"/api/v1/athlete/{athlete_id}/wellness?oldest={oldest}&newest={newest}", api_key)

    latest_weight = None
    for w in wellness:
        if w.get("weight") is not None and float(w["weight"]) > 0:
            latest_weight = round(float(w["weight"]), 1)

    # 1. Collect valid non-stub activities from Intervals.icu API first
    cleaned = []
    seen = []  # (sport, ts, sec)
    for a in sorted(acts, key=lambda x: (x.get("start_date_local") or "", 1 if x.get("source") == "STRAVA" else 0)):
        if a.get("ignored"):
            continue
        if a.get("source") == "STRAVA" and not (a.get("moving_time") or a.get("elapsed_time") or a.get("icu_training_load")):
            continue
        sdl = a.get("start_date_local") or ""
        if len(sdl) < 10:
            continue
        sp = map_sport(a.get("type"))
        try:
            ts = datetime.datetime.fromisoformat(sdl[:19])
        except Exception:
            continue
        sec = float(a.get("moving_time") or a.get("elapsed_time") or 0)
        if any(p_sp == sp and abs((ts - p_ts).total_seconds()) <= 600 for p_sp, p_ts, _ in seen):
            continue
        seen.append((sp, ts, sec))
        cleaned.append((sp, ts, a))

    # 2. Fill Strava-blocked historical gaps (2026-09-07 to 2026-12-03) from baseline
    baseline_added = 0
    for b in load_baseline():
        sdl = b.get("start_date_local") or ""
        if len(sdl) < 10:
            continue
        sp = map_sport(b.get("type"))
        try:
            ts = datetime.datetime.fromisoformat(sdl[:19])
        except Exception:
            continue
        b_sec = float(b.get("moving_time") or 0)
        # Skip if Intervals.icu already returned a matching native activity (same sport within 45 min, or same day with similar duration)
        is_dup = False
        for p_sp, p_ts, p_sec in seen:
            if p_sp != sp:
                continue
            if abs((ts - p_ts).total_seconds()) <= 2700:
                is_dup = True
                break
            if ts.date() == p_ts.date() and p_sec > 0 and b_sec > 0 and abs(p_sec - b_sec) / max(p_sec, b_sec) <= 0.20:
                is_dup = True
                break
        if is_dup:
            continue
        seen.append((sp, ts, b_sec))
        cleaned.append((sp, ts, b))
        baseline_added += 1

    cleaned.sort(key=lambda x: x[1])
    print(f"Intervals native={len(cleaned) - baseline_added}, baseline_filled={baseline_added}, total={len(cleaned)}")

    actual_weeks = defaultdict(lambda: {
        "swim_h": 0.0, "bike_h": 0.0, "run_h": 0.0, "other_h": 0.0,
        "swim_km": 0.0, "bike_km": 0.0, "run_km": 0.0,
        "tss": 0.0, "sessions": 0,
        "days": {i: [] for i in range(7)},
    })
    daily_load = defaultdict(float)
    latest_ride_date = HISTORY_START

    for sp, ts, a in cleaned:
        d = ts.date()
        if d > latest_ride_date:
            latest_ride_date = d
        mon = d - datetime.timedelta(days=d.weekday())
        mon_iso = mon.isoformat()
        wk = actual_weeks[mon_iso]

        sec = float(a.get("moving_time") or a.get("elapsed_time") or 0)
        hrs = sec / 3600.0
        mins = sec / 60.0
        km = float(a.get("distance") or 0) / 1000.0
        load = float(a.get("icu_training_load") or 0)
        avg_hr = float(a.get("average_heartrate") or 0)
        np_w = float(a.get("icu_weighted_avg_watts") or a.get("icu_average_watts") or 0)
        avg_mps = float(a.get("average_speed") or 0)

        daily_load[d] += load
        wk["tss"] += load
        wk["sessions"] += 1
        if sp == "Swim":
            wk["swim_h"] += hrs
            wk["swim_km"] += km
            pace = fmt_pace_swim(sec, km)
            desc = f"<span class='tag-swim'>游</span> {mins:.0f}m / {km*1000:.0f}m"
            if pace:
                desc += f" ({pace})"
            desc += f" <span class='mini-tss'>L:{load:.0f}</span>"
        elif sp == "Bike":
            wk["bike_h"] += hrs
            wk["bike_km"] += km
            p_str = f" NP {np_w:.0f}W" if np_w > 0 else ""
            desc = f"<span class='tag-bike'>騎</span> {mins:.0f}m / {km:.1f}km{p_str} <span class='mini-tss'>L:{load:.0f}</span>"
        elif sp == "Run":
            wk["run_h"] += hrs
            wk["run_km"] += km
            pace = fmt_pace_run(avg_mps)
            hr_str = f" HR{avg_hr:.0f}" if avg_hr > 0 else ""
            desc = f"<span class='tag-run'>跑</span> {mins:.0f}m / {km:.1f}km"
            if pace:
                desc += f" ({pace}{hr_str})"
            desc += f" <span class='mini-tss'>L:{load:.0f}</span>"
        else:
            wk["other_h"] += hrs
            desc = f"<span class='tag-rest'>{a.get('type', 'Other')}</span> {mins:.0f}m <span class='mini-tss'>L:{load:.0f}</span>"
        wk["days"][d.weekday()].append(desc)

    # Compute consistent daily PMC (CTL 42d / ATL 7d) from merged daily_load
    # Seeded at actual 2026-09-06 baseline (CTL 20.0, ATL 20.0)
    pmc = {}
    ctl, atl = 20.0, 20.0
    cur = HISTORY_START
    while cur <= today:
        dl = daily_load.get(cur, 0.0)
        ctl = ctl + (dl - ctl) / 42.0
        atl = atl + (dl - atl) / 7.0
        pmc[cur] = (round(ctl, 1), round(atl, 1), round(ctl - atl, 1))
        cur += datetime.timedelta(days=1)

    latest_ctl, latest_atl, latest_tsb = pmc.get(today, (round(ctl, 1), round(atl, 1), round(ctl - atl, 1)))

    combined = []
    first_plan_mon = datetime.date.fromisoformat(PLANNED_WEEKS[0]["mon_date"])
    hist_mon = HISTORY_START
    n_hist = ((first_plan_mon - HISTORY_START).days) // 7
    h_idx = 0

    while hist_mon < first_plan_mon:
        h_idx += 1
        sun = hist_mon + datetime.timedelta(days=6)
        mon_iso = hist_mon.isoformat()
        wk = actual_weeks.get(mon_iso)
        e_ctl, e_atl, e_tsb = pmc.get(min(sun, today), (0.0, 0.0, 0.0))
        is_current = hist_mon <= today <= sun
        day_texts = []
        for wd in range(7):
            items = wk["days"][wd] if wk else []
            day_texts.append("<br>".join(items) if items else "<span class='tag-rest'>休息</span>")

        combined.append({
            "w": f"P-{n_hist - h_idx + 1}" if not is_current else "本週",
            "mon_date": mon_iso,
            "dates": f"{hist_mon.strftime('%m/%d')}–{sun.strftime('%m/%d')}",
            "phase": "HIST",
            "phaseName": "已訓練" if not is_current else "進行中",
            "type": "hist",
            "isActual": True,
            "swim": round(wk["swim_h"], 1) if wk else 0.0,
            "bike": round(wk["bike_h"], 1) if wk else 0.0,
            "run": round(wk["run_h"], 1) if wk else 0.0,
            "tss": round(wk["tss"]) if wk else 0,
            "ctl": e_ctl,
            "tsb": e_tsb,
            "mon": day_texts[0],
            "tue": day_texts[1],
            "wed": day_texts[2],
            "thu": day_texts[3],
            "fri": day_texts[4],
            "sat": day_texts[5],
            "sun": day_texts[6],
            "focus": f"實際完成 {wk['sessions'] if wk else 0} 堂課｜游 {wk['swim_km']:.1f}km・騎 {wk['bike_km']:.1f}km・跑 {wk['run_km']:.1f}km｜CTL {e_ctl} / TSB {e_tsb}" if wk else "無紀錄",
        })
        hist_mon += datetime.timedelta(days=7)

    proj_ctl = latest_ctl
    for pw in PLANNED_WEEKS:
        mon_d = datetime.date.fromisoformat(pw["mon_date"])
        sun_d = mon_d + datetime.timedelta(days=6)
        mon_iso = pw["mon_date"]
        wk = actual_weeks.get(mon_iso)
        has_actual = wk is not None and wk["sessions"] > 0

        if sun_d <= today and sun_d in pmc:
            e_ctl, _, e_tsb = pmc[sun_d]
            proj_ctl = e_ctl
        else:
            daily_s = pw["tss"] / 7.0
            for _ in range(7):
                proj_ctl = proj_ctl + (daily_s - proj_ctl) / 42.0
            e_ctl = round(proj_ctl, 1)
            e_tsb = None

        entry = dict(pw)
        entry["isActual"] = False
        entry["hasActual"] = has_actual
        entry["ctl"] = e_ctl
        entry["tsb"] = e_tsb
        entry["act_swim"] = round(wk["swim_h"], 1) if has_actual else None
        entry["act_bike"] = round(wk["bike_h"], 1) if has_actual else None
        entry["act_run"] = round(wk["run_h"], 1) if has_actual else None
        entry["act_tss"] = round(wk["tss"]) if has_actual else None
        if has_actual:
            day_keys = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
            for wd, dk in enumerate(day_keys):
                if wk["days"][wd]:
                    entry[dk] = f"<div class='plan-txt'>{entry[dk]}</div><div class='act-box'>✅ {'<br>'.join(wk['days'][wd])}</div>"
        combined.append(entry)

    peak_ctl = max((x["ctl"] for x in combined), default=0.0)
    tot_s = round(sum(x["swim"] for x in combined if x["isActual"]), 1)
    tot_b = round(sum(x["bike"] for x in combined if x["isActual"]), 1)
    tot_r = round(sum(x["run"] for x in combined if x["isActual"]), 1)

    meta = {
        "source": "Intervals.icu API（自動同步）",
        "syncedAt": tw_now.strftime("%Y/%m/%d %H:%M"),
        "latestRide": latest_ride_date.strftime("%Y/%m/%d"),
        "ctl": latest_ctl,
        "atl": latest_atl,
        "tsb": latest_tsb,
        "peakCtl": peak_ctl,
        "weight": latest_weight,
        "histSwimH": tot_s,
        "histBikeH": tot_b,
        "histRunH": tot_r,
        "nHist": n_hist,
    }
    return combined, meta


def generate_html(combined, meta):
    data_json = json.dumps(combined, ensure_ascii=False)
    meta_json = json.dumps(meta, ensure_ascii=False)
    html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-title" content="2027 113課表" />
  <title>2027 113 鐵人三項｜Intervals.icu 實績與 16 週週期儀表板</title>
  <style>
    :root {{
      --bg: #0b1120; --surface: #111827; --surface-2: #1e293b; --border: #334155;
      --text: #f1f5f9; --muted: #94a3b8;
      --swim: #06b6d4; --bike: #22c55e; --run: #f97316;
      --tss: #60a5fa; --ctl: #facc15;
      --race-a: #ef4444; --race-b: #a855f7; --race-c: #eab308; --deload: #38bdf8;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.55;
    }}
    .container {{ max-width: 1320px; margin: 0 auto; padding: 20px 14px 64px; }}
    header {{
      background: linear-gradient(135deg, #0f172a 0%, #1e1b4b 55%, #0c4a6e 100%);
      border: 1px solid var(--border); border-radius: 18px; padding: 22px; margin-bottom: 20px;
    }}
    .header-top {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 12px; }}
    header h1 {{ margin: 0 0 6px; font-size: 1.6rem; }}
    header p {{ margin: 0; color: #cbd5e1; font-size: 0.9rem; }}
    .sync-pill {{
      background: rgba(15, 23, 42, 0.72); border: 1px solid rgba(56, 189, 248, 0.45);
      color: #7dd3fc; border-radius: 999px; padding: 6px 14px; font-size: 0.78rem; white-space: nowrap;
    }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-top: 18px; }}
    .kpi {{ background: rgba(15, 23, 42, 0.8); border: 1px solid rgba(148, 163, 184, 0.25); border-radius: 12px; padding: 12px 14px; }}
    .kpi .label {{ font-size: 0.76rem; color: var(--muted); }}
    .kpi .val {{ font-size: 1.15rem; font-weight: 700; margin-top: 4px; }}
    .kpi .sub {{ font-size: 0.78rem; color: #cbd5e1; margin-top: 2px; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; vertical-align: middle; }}
    .b-a {{ background: rgba(239, 68, 68, 0.2); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.5); }}
    .b-b {{ background: rgba(168, 85, 247, 0.2); color: #d8b4fe; border: 1px solid rgba(168, 85, 247, 0.5); }}
    .b-c {{ background: rgba(234, 179, 8, 0.2); color: #fde047; border: 1px solid rgba(234, 179, 8, 0.5); }}
    .b-deload {{ background: rgba(56, 189, 248, 0.18); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.45); }}
    .b-hist {{ background: rgba(148, 163, 184, 0.2); color: #e2e8f0; border: 1px solid rgba(148, 163, 184, 0.45); }}
    .b-p1 {{ background: rgba(6, 182, 212, 0.18); color: #67e8f9; }}
    .b-p2 {{ background: rgba(34, 197, 94, 0.18); color: #86efac; }}
    .b-p3 {{ background: rgba(249, 115, 22, 0.18); color: #fdba74; }}
    .b-p4 {{ background: rgba(239, 68, 68, 0.18); color: #fca5a5; }}
    .section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 18px; margin-bottom: 18px; }}
    .section-head {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }}
    .section h2 {{ margin: 0; font-size: 1.15rem; }}
    .race-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }}
    .race-card {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px; border-left: 4px solid var(--race-a); }}
    .race-card.b-race {{ border-left-color: var(--race-b); }}
    .race-card.c-race {{ border-left-color: var(--race-c); }}
    .race-card h3 {{ margin: 6px 0 5px; font-size: 1rem; }}
    .race-card p {{ margin: 0; font-size: 0.86rem; color: #cbd5e1; }}
    .tabs {{ display: flex; flex-wrap: wrap; gap: 7px; }}
    .tab-btn {{ background: var(--surface-2); color: #cbd5e1; border: 1px solid var(--border); border-radius: 999px; padding: 6px 12px; font-size: 0.81rem; cursor: pointer; }}
    .tab-btn.active {{ background: #2563eb; border-color: #3b82f6; color: #fff; font-weight: 600; }}
    .chart-wrap {{ width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; padding-bottom: 4px; }}
    .legend {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 10px; font-size: 0.8rem; color: #cbd5e1; }}
    .legend span {{ display: inline-flex; align-items: center; gap: 5px; }}
    .dot {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
    .table-wrap {{ overflow-x: auto; -webkit-overflow-scrolling: touch; margin-top: 12px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.8rem; min-width: 1080px; }}
    th, td {{ border-bottom: 1px solid #1f2937; padding: 9px 7px; text-align: left; vertical-align: top; }}
    th {{ background: #0f172a; color: #cbd5e1; font-weight: 600; position: sticky; top: 0; z-index: 1; }}
    tr.is-hist td {{ background: rgba(15, 23, 42, 0.45); }}
    tr.is-deload td {{ background: rgba(56, 189, 248, 0.06); }}
    tr.is-race td {{ background: rgba(168, 85, 247, 0.08); }}
    tr.is-arace td {{ background: rgba(239, 68, 68, 0.09); }}
    .wk-cell {{ white-space: nowrap; font-weight: 700; }}
    .wk-dates {{ display: block; font-size: 0.73rem; color: var(--muted); font-weight: 400; }}
    .metric-col {{ white-space: nowrap; font-size: 0.76rem; line-height: 1.5; }}
    .tag-swim {{ color: #67e8f9; font-weight: 700; }}
    .tag-bike {{ color: #86efac; font-weight: 700; }}
    .tag-run {{ color: #fdba74; font-weight: 700; }}
    .tag-rest {{ color: #64748b; }}
    .mini-tss {{ display: inline-block; font-size: 0.69rem; color: #93c5fd; background: rgba(59, 130, 246, 0.14); padding: 0 4px; border-radius: 4px; margin-left: 2px; }}
    .act-box {{ margin-top: 5px; padding-top: 4px; border-top: 1px dashed #334155; color: #e2e8f0; font-size: 0.76rem; }}
    .done-check {{ transform: scale(1.12); cursor: pointer; accent-color: #22c55e; }}
    tr.row-done td {{ opacity: 0.52; }}
    .ref-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
    .ref-card {{ background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }}
    .ref-card h3 {{ margin: 0 0 8px; font-size: 0.96rem; }}
    .ref-card ul {{ margin: 0; padding-left: 18px; color: #cbd5e1; font-size: 0.84rem; }}
    .ref-card li {{ margin-bottom: 5px; }}
    footer {{ text-align: center; color: var(--muted); font-size: 0.78rem; margin-top: 22px; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="header-top">
        <div>
          <h1>2027 113 鐵人三項｜訓練實績與 16 週週期儀表板</h1>
          <p>自動同步 Intervals.icu（Coros ＋ MyWhoosh）實績 ＋ 16 週極簡高效率週期規劃</p>
        </div>
        <div class="sync-pill" id="syncPill"></div>
      </div>
      <div class="kpi-grid" id="kpiGrid"></div>
    </header>

    <section class="section">
      <div class="section-head"><h2>三場賽事定位與銜接策略</h2></div>
      <div class="race-grid">
        <div class="race-card b-race">
          <span class="badge b-b">B 級賽事｜賽前 5 週（W11）</span>
          <h3>2027/02/21（日）12K 路跑賽</h3>
          <p><strong>速度與閾值驗收。</strong>W10 剛好先恢復一週養腿，2/20 週六輕騎 60m 開腳，週日全力順跑 12K 檢驗成果，隔週進 113 終極模擬週。</p>
        </div>
        <div class="race-card c-race">
          <span class="badge b-c">C 級調整賽｜賽前 2 週（W14）</span>
          <h3>2027/03/13（六）太平洋馬拉松（報 12K）</h3>
          <p><strong>113 賽速微調（切勿報 21K）。</strong>距 113 僅 14 天，報 12K 並以 113 目標半馬配速（85–90% 體感）穩跑，週日接 90m 輕鬆單車。</p>
        </div>
        <div class="race-card">
          <span class="badge b-a">A 級目標賽｜第 16 週（W16）</span>
          <h3>2027/03/27（六）113 鐵人三項</h3>
          <p><strong>年度主戰場。</strong>3/15 起減量 Taper，3/24 起碳水超補，讓 TSB 回彈至 +8 至 +15，確保 90 km 單車後仍有新鮮雙腿跑完半馬。</p>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>訓練趨勢總覽（過去實績 ⇄ 未來 16 週規劃）</h2>
        <div class="tabs" id="chartModeTabs">
          <button class="tab-btn active" data-mode="hours">各單項每週時數（小時）</button>
          <button class="tab-btn" data-mode="tss">每週 Load / TSS 與 CTL 趨勢</button>
        </div>
      </div>
      <div class="legend" id="chartLegend"></div>
      <div class="chart-wrap">
        <svg id="mainChart" viewBox="0 0 1240 330" width="100%" style="min-width:920px;display:block;"></svg>
      </div>
      <div id="chartTooltip" style="margin-top:8px;font-size:0.84rem;color:#cbd5e1;min-height:22px;">
        點選或將滑鼠移至任一週柱狀圖上，可查看該週三項時數、每週 Load / TSS 與 CTL 細節。
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2>週訓練紀錄與課表總表（含單項時數 &amp; 每週 Load / TSS）</h2>
        <div class="tabs" id="phaseTabs">
          <button class="tab-btn active" data-phase="all">全部週次（實績＋規劃）</button>
          <button class="tab-btn" data-phase="HIST">過去已訓練紀錄</button>
          <button class="tab-btn" data-phase="P1">P1 基礎收尾與校準（W1–W2）</button>
          <button class="tab-btn" data-phase="P2">P2 專項建構（W3–W7）</button>
          <button class="tab-btn" data-phase="P3">P3 巔峰・春節營・B賽（W8–W13）</button>
          <button class="tab-btn" data-phase="P4">P4 調整賽與 113（W14–W16）</button>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th style="width:34px;">✓</th>
              <th style="width:94px;">週次 / 日期</th>
              <th style="width:138px;">單項時數 &amp; 週 Load</th>
              <th>週一</th>
              <th>週二（游泳）</th>
              <th>週三（間歇／閾值）</th>
              <th>週四（單車品質）</th>
              <th>週五（游泳）</th>
              <th>週六（長騎/賽事）</th>
              <th>週日（長跑/賽事）</th>
            </tr>
          </thead>
          <tbody id="planBody"></tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <div class="section-head"><h2>四階段極簡課表演進摘要</h2></div>
      <div class="ref-grid">
        <div class="ref-card">
          <h3><span class="tag-swim">週二・週五 游泳四階段演進（45–50m）</span></h3>
          <ul>
            <li><strong>P1 基礎</strong>：週二 <code>10×100m</code>（2:20–2:25，休20s）；週五 <code>3×400m</code>（2:30–2:35，休30s）。</li>
            <li><strong>P2 專項</strong>：週二升級 <code>6→7×200m</code> CSS 閾值；週五升級 <code>4×400m → 2×800m</code>（練抬頭定位）。</li>
            <li><strong>P3 巔峰</strong>：週二升級 <code>4→5×300m</code>；週五 <code>1,500m → 1,900m</code> 一次游完模擬。</li>
            <li><strong>P4 減量</strong>：週二 <code>6×100m</code> 賽速抓水；週五 <code>1,000–1,400m</code> 輕鬆長划距。</li>
          </ul>
        </div>
        <div class="ref-card">
          <h3><span class="tag-bike">週四單車品質（55–60m，FTP 176W）</span></h3>
          <ul>
            <li><strong>P1 基礎</strong>：W1 甜蜜點 <code>2×20m</code>（155–164W）→ W2 恢復週新鮮雙腿測 20m FTP。</li>
            <li><strong>P2 專項</strong>：輪替閾值 <code>3×10m</code>（95–100%）與低轉肌耐 <code>3×10m</code>（65–70 rpm @ 85–90%）。</li>
            <li><strong>P3 巔峰</strong>：高甜蜜點 <code>2×20m</code>（92–96%）與 113 連續巡航 <code>1×35m</code>（80–85%）。</li>
            <li><strong>P4 減量</strong>：<code>2×10m → 3×5m</code> 比賽瓦數開腳，保持腳感不積疲勞。</li>
          </ul>
        </div>
        <div class="ref-card">
          <h3><span class="tag-run">週三跑步品質・減脂與補給守則</span></h3>
          <ul>
            <li><strong>四階段單一距離</strong>：P1 田徑場 <code>400×14</code> → P2 早上自跑 <code>1000×5 → 1600×3 → 2000×3</code> → P3 <code>1600×4 → 3000×2 → 8K 節奏跑</code> → P4 <code>1000×3 → 400×6</code>。</li>
            <li><strong>體重（72 → 66–68 kg）</strong>：長課正常補碳，赤字留在輕鬆日（每日 -300~450 kcal），蛋白質 <strong>115–130g/天</strong>；<strong>3/7 起停止減重</strong>。</li>
            <li><strong>113 補給</strong>：單車超過 90m 起，每小時練習吃進 <strong>50 → 70g 碳水</strong>＋電解質。</li>
          </ul>
        </div>
      </div>
    </section>

    <footer>
      2027 113 鐵人三項自動同步儀表板｜資料來源：Intervals.icu API（每日 06:00 與 22:00 自動更新）
    </footer>
  </div>

  <script>
    const WEEKS = {data_json};
    const META = {meta_json};

    document.getElementById("syncPill").textContent = `Intervals.icu 自動同步：${{META.syncedAt}}（最新紀錄 ${{META.latestRide}}）`;
    const wtSub = META.weight ? `目前紀錄 ${{META.weight}} kg → 目標 66–68 kg` : `體重 72 → 66–68 kg｜W2 測 20m FTP`;
    document.getElementById("kpiGrid").innerHTML = `
      <div class="kpi">
        <div class="label">目前體能狀態（Intervals.icu）</div>
        <div class="val">CTL ${{META.ctl}}｜ATL ${{META.atl}}</div>
        <div class="sub">TSB：${{META.tsb > 0 ? "+" : ""}}${{META.tsb}}｜預估巔峰 CTL ${{META.peakCtl}}</div>
      </div>
      <div class="kpi">
        <div class="label">9/7 起累計實績</div>
        <div class="val">${{(META.histSwimH + META.histBikeH + META.histRunH).toFixed(1)}} 小時</div>
        <div class="sub">游 ${{META.histSwimH}}h｜騎 ${{META.histBikeH}}h｜跑 ${{META.histRunH}}h</div>
      </div>
      <div class="kpi">
        <div class="label">A 級目標賽</div>
        <div class="val">2027/03/27（六）113</div>
        <div class="sub">B 賽 2/21 12K｜C 賽 3/13 太平洋 12K</div>
      </div>
      <div class="kpi">
        <div class="label">負荷與體重目標</div>
        <div class="val">TSS 580 → 760</div>
        <div class="sub">${{wtSub}}</div>
      </div>
    `;

    const tbody = document.getElementById("planBody");
    const STORAGE_KEY = "kacaw_113_2027_done_v3";
    let doneMap = {{}};
    try {{ doneMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{{}}"); }} catch(e) {{}}

    function renderTable(filterPhase) {{
      tbody.innerHTML = "";
      WEEKS.forEach(item => {{
        if (filterPhase !== "all" && item.phase !== filterPhase) return;
        const tr = document.createElement("tr");
        if (item.isActual) tr.classList.add("is-hist");
        if (item.type === "deload") tr.classList.add("is-deload");
        if (item.type === "brace" || item.type === "crace") tr.classList.add("is-race");
        if (item.type === "arace") tr.classList.add("is-arace");
        if (!item.isActual && doneMap[item.w]) tr.classList.add("row-done");

        const totalH = (item.swim + item.bike + item.run).toFixed(1);
        const phaseClass = item.isActual ? "b-hist"
          : item.type === "deload" ? "b-deload"
          : item.type === "brace" ? "b-b"
          : item.type === "crace" ? "b-c"
          : item.type === "arace" ? "b-a"
          : "b-" + item.phase.toLowerCase();

        const checkHtml = item.isActual
          ? `<span title="已由 Intervals.icu 自動匯入" style="color:#22c55e;font-weight:700;">●</span>`
          : `<input type="checkbox" class="done-check" data-w="${{item.w}}" ${{doneMap[item.w] ? "checked" : ""}} />`;

        let metricsHtml = `
          <span class="badge ${{phaseClass}}">${{item.phaseName}}</span>
          <div style="margin-top:4px;"><strong>${{totalH}}h</strong>｜<strong>Load ${{item.tss}}</strong></div>
          <div><span class="tag-swim">游 ${{item.swim}}h</span> · <span class="tag-bike">騎 ${{item.bike}}h</span> · <span class="tag-run">跑 ${{item.run}}h</span></div>
          <div style="color:#94a3b8;">CTL ${{item.ctl}}${{item.tsb !== null && item.tsb !== undefined ? "｜TSB " + item.tsb : "（預估）"}}</div>
        `;
        if (!item.isActual && item.hasActual) {{
          const actTot = (item.act_swim + item.act_bike + item.act_run).toFixed(1);
          metricsHtml += `<div style="color:#86efac;margin-top:3px;">實績：${{actTot}}h｜Load ${{item.act_tss}}</div>`;
        }}

        tr.innerHTML = `
          <td style="text-align:center;">${{checkHtml}}</td>
          <td class="wk-cell">${{item.w}}<span class="wk-dates">${{item.dates}}</span></td>
          <td class="metric-col">${{metricsHtml}}</td>
          <td>${{item.mon}}</td>
          <td>${{item.tue}}</td>
          <td>${{item.wed}}</td>
          <td>${{item.thu}}</td>
          <td>${{item.fri}}</td>
          <td>${{item.sat}}</td>
          <td>${{item.sun}}</td>
        `;
        tbody.appendChild(tr);
      }});

      document.querySelectorAll(".done-check").forEach(cb => {{
        cb.addEventListener("change", (e) => {{
          const w = e.target.dataset.w;
          doneMap[w] = e.target.checked;
          try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(doneMap)); }} catch(err) {{}}
          e.target.closest("tr").classList.toggle("row-done", e.target.checked);
        }});
      }});
    }}

    document.querySelectorAll("#phaseTabs .tab-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#phaseTabs .tab-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        renderTable(btn.dataset.phase);
      }});
    }});

    let chartMode = "hours";
    document.querySelectorAll("#chartModeTabs .tab-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#chartModeTabs .tab-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        chartMode = btn.dataset.mode;
        renderChart();
      }});
    }});

    function renderChart() {{
      const svg = document.getElementById("mainChart");
      const legend = document.getElementById("chartLegend");
      const tooltip = document.getElementById("chartTooltip");
      const W = 1240, H = 330;
      const padL = 46, padR = 46, padT = 38, padB = 48;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;
      const step = plotW / WEEKS.length;
      const barW = Math.min(28, step * 0.64);
      const splitIdx = META.nHist;

      legend.innerHTML = chartMode === "hours" ? `
        <span><i class="dot" style="background:var(--swim)"></i>游泳（小時）</span>
        <span><i class="dot" style="background:var(--bike)"></i>自行車（小時）</span>
        <span><i class="dot" style="background:var(--run)"></i>跑步（小時）</span>
        <span><i class="dot" style="background:#cbd5e1;opacity:0.45"></i>右側半透明為未來 16 週規劃</span>
        <span><i class="dot" style="background:var(--race-b)"></i>2/21 B 賽</span>
        <span><i class="dot" style="background:var(--race-c)"></i>3/13 太平洋 12K</span>
        <span><i class="dot" style="background:var(--race-a)"></i>3/27 113 A 賽</span>
      ` : `
        <span><i class="dot" style="background:var(--tss)"></i>每週 Load / TSS（左軸）</span>
        <span><i class="dot" style="background:var(--ctl)"></i>體能負荷 CTL 曲線（右軸）</span>
        <span><i class="dot" style="background:var(--race-b)"></i>2/21 B 賽</span>
        <span><i class="dot" style="background:var(--race-c)"></i>3/13 太平洋 12K</span>
        <span><i class="dot" style="background:var(--race-a)"></i>3/27 113 A 賽</span>
      `;

      let html = "";
      const splitX = padL + splitIdx * step;
      html += `<rect x="${{padL}}" y="${{padT}}" width="${{splitX - padL}}" height="${{plotH}}" fill="rgba(148,163,184,0.05)"/>`;
      html += `<rect x="${{splitX}}" y="${{padT}}" width="${{W - padR - splitX}}" height="${{plotH}}" fill="rgba(37,99,235,0.04)"/>`;
      html += `<line x1="${{splitX}}" y1="${{padT - 10}}" x2="${{splitX}}" y2="${{padT + plotH}}" stroke="#38bdf8" stroke-dasharray="4,3" stroke-width="1.5"/>`;
      html += `<text x="${{splitX - 6}}" y="${{padT - 14}}" text-anchor="end" fill="#94a3b8" font-size="11" font-weight="600">◀ 過去實績（Intervals.icu）</text>`;
      html += `<text x="${{splitX + 6}}" y="${{padT - 14}}" text-anchor="start" fill="#7dd3fc" font-size="11" font-weight="600">未來 16 週規劃 ▶</text>`;

      if (chartMode === "hours") {{
        const maxH = 14;
        for (let h = 0; h <= maxH; h += 2) {{
          const y = padT + plotH - (h / maxH) * plotH;
          html += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="#1f2937" stroke-width="1"/>`;
          html += `<text x="${{padL - 8}}" y="${{y + 4}}" text-anchor="end" fill="#94a3b8" font-size="10.5">${{h}}h</text>`;
        }}
        WEEKS.forEach((wk, i) => {{
          const cx = padL + i * step + step / 2;
          const x = cx - barW / 2;
          const tot = wk.swim + wk.bike + wk.run;
          const hS = (wk.swim / maxH) * plotH;
          const hB = (wk.bike / maxH) * plotH;
          const hR = (wk.run / maxH) * plotH;
          const yR = padT + plotH - hR;
          const yB = yR - hB;
          const yS = yB - hS;
          const op = wk.isActual ? "0.95" : (wk.type === "deload" ? "0.45" : "0.72");

          html += `<g class="bar-g" data-idx="${{i}}" style="cursor:pointer;">`;
          html += `<rect x="${{x}}" y="${{yR}}" width="${{barW}}" height="${{hR}}" fill="#f97316" opacity="${{op}}"/>`;
          html += `<rect x="${{x}}" y="${{yB}}" width="${{barW}}" height="${{hB}}" fill="#22c55e" opacity="${{op}}"/>`;
          html += `<rect x="${{x}}" y="${{yS}}" width="${{barW}}" height="${{hS}}" fill="#06b6d4" opacity="${{op}}"/>`;
          html += `<text x="${{cx}}" y="${{yS - 4}}" text-anchor="middle" fill="#cbd5e1" font-size="9.5" font-weight="600">${{tot.toFixed(1)}}</text>`;
          html += raceMarker(wk, cx, yS - 18);
          html += xAxisLabel(wk, cx, H);
          html += `</g>`;
        }});
      }} else {{
        const maxTss = 900;
        const maxCtl = 100;
        for (let t = 0; t <= maxTss; t += 150) {{
          const y = padT + plotH - (t / maxTss) * plotH;
          html += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="#1f2937" stroke-width="1"/>`;
          html += `<text x="${{padL - 8}}" y="${{y + 4}}" text-anchor="end" fill="#93c5fd" font-size="10.5">${{t}}</text>`;
        }}
        for (let c = 0; c <= maxCtl; c += 20) {{
          const y = padT + plotH - (c / maxCtl) * plotH;
          html += `<text x="${{W - padR + 8}}" y="${{y + 4}}" text-anchor="start" fill="#facc15" font-size="10.5">${{c}}</text>`;
        }}
        let ctlPoints = [];
        WEEKS.forEach((wk, i) => {{
          const cx = padL + i * step + step / 2;
          const x = cx - barW / 2;
          const tVal = wk.hasActual && wk.act_tss ? wk.act_tss : wk.tss;
          const hT = Math.min(plotH, (tVal / maxTss) * plotH);
          const yT = padT + plotH - hT;
          const op = wk.isActual ? "0.85" : (wk.type === "deload" ? "0.35" : "0.55");
          const yCtl = padT + plotH - (Math.min(maxCtl, wk.ctl) / maxCtl) * plotH;
          ctlPoints.push(`${{cx}},${{yCtl}}`);

          html += `<g class="bar-g" data-idx="${{i}}" style="cursor:pointer;">`;
          html += `<rect x="${{x}}" y="${{yT}}" width="${{barW}}" height="${{hT}}" fill="#60a5fa" opacity="${{op}}" rx="2"/>`;
          html += `<text x="${{cx}}" y="${{yT - 4}}" text-anchor="middle" fill="#cbd5e1" font-size="9">${{tVal}}</text>`;
          html += raceMarker(wk, cx, yT - 18);
          html += xAxisLabel(wk, cx, H);
          html += `</g>`;
        }});
        html += `<polyline points="${{ctlPoints.join(" ")}}" fill="none" stroke="#facc15" stroke-width="2.4"/>`;
        WEEKS.forEach((wk, i) => {{
          const cx = padL + i * step + step / 2;
          const yCtl = padT + plotH - (Math.min(maxCtl, wk.ctl) / maxCtl) * plotH;
          html += `<circle cx="${{cx}}" cy="${{yCtl}}" r="3" fill="#facc15"/>`;
        }});
      }}

      svg.innerHTML = html;
      svg.querySelectorAll(".bar-g").forEach(g => {{
        const showTip = () => {{
          const wk = WEEKS[Number(g.dataset.idx)];
          const tot = (wk.swim + wk.bike + wk.run).toFixed(1);
          const tag = wk.isActual ? "實績" : "規劃";
          tooltip.innerHTML = `<strong>[${{tag}}] ${{wk.w}}（${{wk.dates}}｜${{wk.phaseName}}）</strong>：總時 <strong>${{tot}}h</strong>（游 ${{wk.swim}}h・騎 ${{wk.bike}}h・跑 ${{wk.run}}h）｜週 Load <strong>${{wk.tss}}</strong>｜CTL <strong>${{wk.ctl}}</strong> — ${{wk.focus}}`;
        }};
        g.addEventListener("mouseenter", showTip);
        g.addEventListener("click", showTip);
      }});
    }}

    function raceMarker(wk, cx, y) {{
      if (wk.type === "brace") return `<circle cx="${{cx}}" cy="${{y}}" r="4.5" fill="#a855f7"/><text x="${{cx}}" y="${{y - 8}}" text-anchor="middle" fill="#d8b4fe" font-size="9.5" font-weight="700">2/21 12K</text>`;
      if (wk.type === "crace") return `<circle cx="${{cx}}" cy="${{y}}" r="4.5" fill="#eab308"/><text x="${{cx}}" y="${{y - 8}}" text-anchor="middle" fill="#fde047" font-size="9.5" font-weight="700">3/13 12K</text>`;
      if (wk.type === "arace") return `<circle cx="${{cx}}" cy="${{y}}" r="5.5" fill="#ef4444"/><text x="${{cx}}" y="${{y - 9}}" text-anchor="middle" fill="#fca5a5" font-size="10" font-weight="700">3/27 113</text>`;
      return "";
    }}

    function xAxisLabel(wk, cx, H) {{
      const shortDate = wk.dates.split("–")[0];
      return `<text x="${{cx}}" y="${{H - 25}}" text-anchor="middle" fill="${{wk.isActual ? '#94a3b8' : '#e2e8f0'}}" font-size="9.5" font-weight="600">${{wk.w}}</text>
              <text x="${{cx}}" y="${{H - 12}}" text-anchor="middle" fill="#64748b" font-size="8.5">${{shortDate}}</text>`;
    }}

    renderTable("all");
    renderChart();
  </script>
</body>
</html>
"""
    with open(OUT_HTML, "w", encoding="utf-8") as fp:
        fp.write(html)
    print(f"Synced from Intervals.icu -> {OUT_HTML} ({len(html)} bytes) | CTL={meta['ctl']} | latest={meta['latestRide']}")


if __name__ == "__main__":
    combined, meta = fetch_intervals_data()
    generate_html(combined, meta)
