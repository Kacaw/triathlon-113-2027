#!/usr/bin/env python3
"""
將 scripts/workouts_to_push.json 內的課表推送到 Intervals.icu 行事曆（自動同步至 MyWhoosh）。
使用 external_id + upsert=true，重複執行只會更新不會重複建立。
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WORKOUTS_FILE = os.path.join(SCRIPT_DIR, "workouts_to_push.json")


def main():
    api_key = os.environ.get("INTERVALS_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("缺少環境變數 INTERVALS_API_KEY")
    athlete_id = os.environ.get("INTERVALS_ATHLETE_ID", "0").strip() or "0"

    with open(WORKOUTS_FILE, "r", encoding="utf-8") as fp:
        events = json.load(fp)

    url = f"https://intervals.icu/api/v1/athlete/{athlete_id}/events/bulk?upsert=true"
    token = base64.b64encode(f"API_KEY:{api_key}".encode("utf-8")).decode("ascii")
    payload = json.dumps(events, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    }
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:400]
        print(f"HTTP {e.code} pushing workouts: {body}", file=sys.stderr)
        raise

    print(f"Pushed {len(result)} workout(s) to Intervals.icu:")
    for ev in result:
        wdoc = ev.get("workout_doc") or {}
        dur = wdoc.get("duration") or ev.get("moving_time") or 0
        print(f"  - {ev.get('start_date_local', '')[:10]} | {ev.get('name')} | duration={dur/60:.0f}m | load={ev.get('icu_training_load')}")


if __name__ == "__main__":
    main()
