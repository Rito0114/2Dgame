"""영구 진행 데이터: EXP(스코어), COIN, 업그레이드 레벨, 스킬 해금.

saves/progress.json 에 저장한다. 새 게임을 시작해도 지워지지 않는다.
스테이지를 깰 때마다 그 스테이지의 점수와 코인이 EXP/COIN 에 더해진다.
"""

import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(BASE_DIR, "saves")
PROGRESS_FILE = os.path.join(SAVE_DIR, "progress.json")

# 업그레이드 비용은 EXP(스코어). costs[i] 는 레벨 i → i+1 의 비용.
UPGRADES = {
    "damage": {"max_level": 3, "costs": (25000, 50000, 75000)},
    "jump": {"max_level": 5, "costs": (10000, 15000, 20000, 25000, 30000)},
    "speed": {"max_level": 5, "costs": (10000, 15000, 20000, 25000, 30000)},
}
# 스킬 해금 비용은 COIN.
SKILLS = {"air_dash": 500, "combo": 300}


def _default():
    return {
        "exp": 0,
        "coins": 0,
        "upgrades": {name: 0 for name in UPGRADES},
        "skills": {name: False for name in SKILLS},
    }


def load():
    """파일을 읽는다. 없거나 손상됐으면 기본값을 돌려준다."""
    data = _default()
    try:
        with open(PROGRESS_FILE, "r", encoding="utf-8") as fp:
            saved = json.load(fp)
    except (OSError, ValueError) as exc:
        if os.path.exists(PROGRESS_FILE):
            print("[progress] 불러오기 실패:", exc)
        return data
    if not isinstance(saved, dict):
        return data
    data["exp"] = int(saved.get("exp", 0))
    data["coins"] = int(saved.get("coins", 0))
    for name in UPGRADES:
        level = saved.get("upgrades", {}).get(name, 0)
        data["upgrades"][name] = max(0, min(UPGRADES[name]["max_level"], int(level)))
    for name in SKILLS:
        data["skills"][name] = bool(saved.get("skills", {}).get(name, False))
    return data


def save(data):
    """임시 파일에 쓴 뒤 교체해서 저장 도중 손상을 막는다."""
    try:
        os.makedirs(SAVE_DIR, exist_ok=True)
        tmp = PROGRESS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp, PROGRESS_FILE)
        return True
    except (OSError, TypeError, ValueError) as exc:
        print("[progress] 저장 실패:", exc)
        return False


def add_earnings(score, coins):
    """스테이지 결과를 EXP/COIN 에 더한다."""
    data = load()
    data["exp"] += int(score)
    data["coins"] += int(coins)
    save(data)
    return data


def upgrade_cost(name, level):
    """현재 레벨에서 다음 레벨로 올리는 비용. 최대 레벨이면 None."""
    info = UPGRADES[name]
    if level >= info["max_level"]:
        return None
    return info["costs"][level]


def buy_upgrade(name):
    data = load()
    level = data["upgrades"][name]
    cost = upgrade_cost(name, level)
    if cost is None or data["exp"] < cost:
        return data, False
    data["exp"] -= cost
    data["upgrades"][name] = level + 1
    save(data)
    return data, True


def buy_skill(name):
    data = load()
    if data["skills"][name] or data["coins"] < SKILLS[name]:
        return data, False
    data["coins"] -= SKILLS[name]
    data["skills"][name] = True
    save(data)
    return data, True


def speed_scale(level):
    """이동/점프 배율: 레벨 0 은 1배, 레벨 5 는 1.5배."""
    return round(1.0 + 0.1 * level, 2)


def jump_velocity_scale(level):
    """점프 초기 속도 배율. 최고 높이는 v²에 비례하므로 제곱근을 써서 높이가 배율과 같게 한다."""
    return round(speed_scale(level) ** 0.5, 6)


def damage_bonus(level):
    """데미지 증가량: 레벨 N 이면 +N."""
    return int(level)
