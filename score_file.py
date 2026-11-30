"""스테이지별 점수/코인을 JSON 파일(saves/score.json)에 기록한다.

스테이지가 끝날 때마다 그 스테이지의 점수와 코인을 기록하고,
같은 스테이지를 다시 깨면 그 스테이지 값도 계속 더해진다.
"score"/"coins" 에는 모든 스테이지의 합계를 둔다.
"""

import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(BASE_DIR, "saves")
SCORE_FILE = os.path.join(SAVE_DIR, "score.json")


def _empty():
    return {"score": 0, "coins": 0, "stages": {}}


def load():
    """파일을 읽는다. 없거나 손상됐으면 빈 기록을 돌려준다."""
    try:
        with open(SCORE_FILE, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError) as exc:
        if os.path.exists(SCORE_FILE):
            print("[score] 불러오기 실패:", exc)
        return _empty()
    if not isinstance(data, dict) or not isinstance(data.get("stages"), dict):
        return _empty()
    return data


def _write(data):
    """임시 파일에 쓴 뒤 교체해서 저장 도중 손상을 막는다."""
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        tmp = SCORE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp, SCORE_FILE)
        return True
    except (OSError, TypeError, ValueError) as exc:
        print("[score] 저장 실패:", exc)
        return False


def reset():
    """새 게임: 기록을 모두 지운다."""
    return _write(_empty())


def record_stage(stage, score, coins):
    """스테이지 결과를 누적하고 전체 합계를 갱신한다. 다시 깨면 또 더해진다."""
    data = load()
    entry = data["stages"].setdefault(str(stage), {"score": 0, "coins": 0})
    entry["score"] = int(entry.get("score", 0)) + int(score)
    entry["coins"] = int(entry.get("coins", 0)) + int(coins)
    data["score"] = sum(int(v.get("score", 0)) for v in data["stages"].values())
    data["coins"] = sum(int(v.get("coins", 0)) for v in data["stages"].values())
    _write(data)
    return data
