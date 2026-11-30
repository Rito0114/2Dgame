"""피클 기반 세이브 슬롯.

슬롯마다 별도 파일(saves/slot1.pkl ~ slot3.pkl)을 쓰고, 저장 데이터는
각 객체의 __getstate__()가 돌려준 최소 상태만 담는다.
"""

import datetime
import os
import pickle

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(BASE_DIR, "saves")
SLOT_COUNT = 3
SAVE_VERSION = 1

# 세이브 메뉴는 매 프레임 슬롯 정보를 보여주므로 파일 내용을 잠시 캐시한다.
_cache = {}


def slot_path(index):
    return os.path.join(SAVE_DIR, "slot%d.pkl" % (index + 1))


def save_slot(index, data):
    """임시 파일에 쓴 뒤 교체해서 저장 도중 손상을 막는다."""
    if not 0 <= index < SLOT_COUNT:
        return False
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        path = slot_path(index)
        tmp = path + ".tmp"
        with open(tmp, "wb") as fp:
            pickle.dump(data, fp, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, path)
        _cache.pop(index, None)
        return True
    except (OSError, pickle.PickleError, TypeError, AttributeError) as exc:
        print("[save] 저장 실패:", exc)
        return False


def load_slot(index):
    """슬롯을 읽는다. 없거나 버전이 다르면 None."""
    if not 0 <= index < SLOT_COUNT:
        return None
    try:
        with open(slot_path(index), "rb") as fp:
            data = pickle.load(fp)
    except (OSError, EOFError, pickle.PickleError, ValueError,
            TypeError, AttributeError, ImportError) as exc:
        print("[save] 불러오기 실패:", exc)
        return None
    if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
        return None
    return data


def delete_slot(index):
    if not 0 <= index < SLOT_COUNT:
        return False
    try:
        os.remove(slot_path(index))
        _cache.pop(index, None)
        return True
    except OSError:
        _cache.pop(index, None)
        return False


def peek_slot(index):
    """파일이 바뀐 경우에만 다시 읽어 메뉴 표시에 쓴다."""
    try:
        stat = os.stat(slot_path(index))
    except OSError:
        _cache.pop(index, None)
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    cached = _cache.get(index)
    if cached is None or cached[0] != stamp:
        _cache[index] = (stamp, load_slot(index))
    return _cache[index][1]


def describe(data):
    """세이브 메뉴에 보여줄 한 줄 정보."""
    if not data:
        return "비어 있음"
    try:
        when = datetime.datetime.fromtimestamp(
            float(data.get("saved_at", 0.0))).strftime("%m-%d %H:%M")
    except (ValueError, OSError, OverflowError):
        when = "--"
    minutes = int(float(data.get("play_time", 0.0)) // 60)
    seconds = int(float(data.get("play_time", 0.0)) % 60)
    return "%s · %02d:%02d · 점수 %d · %s" % (
        data.get("stage_name", "%d스테이지" % data.get("stage", 1)),
        minutes, seconds, int(data.get("score", 0)), when)
