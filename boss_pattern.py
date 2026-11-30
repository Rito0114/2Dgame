"""보스 1페이즈 패턴 상태 머신.

기존 구조를 최대한 재사용한다.
- 보스 애니메이션: BOSS_SPRITES / Boss.play_attack()
- 총알: cat.Bullet (vx/vy 확장)
- 경고/낙하/폭발: bomb.Bomb + BombField
- 피격: Girl.take_hit() (무적 시간 유지)
- 이펙트: Game.burst / shake / sfx

상태:
idle / melee / ranged / downtime / gimmick_start / grenade
/ aimed_grenade / rock_stun / rock_stun_down / phase2
"""

import itertools
import math
import os
import random

import pico2d

from boss import FINAL_PHASE, RISING_TIME
from boss_sprites import BOSS_SPRITES
from bomb import Bomb, ELLIPSE_W
from cat import Bullet

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STONE_FILE = os.path.join(BASE_DIR, "sprites", "object", "stone.png")
LASER_SPRITE_FILE = os.path.join(BASE_DIR, "sprites", "object",
                                 "raser_sprite.png")
_stone_image = None
_laser_sheet = None
_energy_sheet = None

# ---------------------------------------------------------------------------
# 1페이즈 기본 공격
# ---------------------------------------------------------------------------
MELEE_COOLDOWN = 1.2
MELEE_STRIKE_TIME = 0.16
MELEE_ANIM_TIME = 0.8
RANGED_COOLDOWN = 5.0
RANGED_SHOTS = (2, 1, 3)
RANGED_GAP = (1.0, 0.5)
RANGED_BULLET_GAP = 0.5  # 한 발씩 쏘고 다음 발까지의 간격
FIRE_ANIM_TIME = 0.8
BULLET_SPEED = 460.0
MUZZLE_DX = 88.0
MUZZLE_DY_RATIO = 0.62
DOWNTIME_INTERVAL = 20.0
DOWNTIME_DURATION = 10.0

# ---------------------------------------------------------------------------
# 1페이즈 기믹
# ---------------------------------------------------------------------------
GIMMICK_HP = 66  # 1페이즈 체력 하한에서 기믹 진입
GIMMICK_START_TIME = 0.8
VOLLEY_COUNT = 3
VOLLEY_BOMBS = 5
THROW_ANIM_TIME = 0.8
VOLLEY_GAP = 1.6
AIM_TRACK_TIME = 2.0
AIM_LOCK_BEFORE = 1.0
GRENADE_SHAKE = 18.0  # 수류탄 폭발 시 화면 흔들림 진폭
GIMMICK_STATES = ("gimmick_start", "grenade", "aimed_grenade",
                  "rock_stun", "rock_stun_down")
ROCK_FALL_TIME = 0.6
ROCK_STUN_TIME = 5.0
PHASE2_STORY_DELAY = 1.0  # 낙석으로 쓰러진 뒤 대사가 나오기까지의 시간
HP60_STORY_HP = 60  # 최종 결전에서 대사가 발동되는 체력
HP60_STORY_DELAY = 1.0  # HP 60 도달 후 대사까지 기다리는 시간
HP30_STORY_HP = 30  # 최종 결전에서 마지막 발악 대사가 발동되는 체력
HP30_STORY_DELAY = 0.0  # HP 30 도달 직후 대사를 시작한다
PHASE2_FINAL_STORY_DELAY = 1.0  # 최종 기믹 후 쓰러진 뒤 대사까지의 시간
PHASE2_FLOAT_HEIGHT = 190.0  # Skill1 로 떠오를 높이
PHASE2_ANIM_TIME = RISING_TIME  # 일어나는 애니메이션이 끝날 때까지 유지
PHASE2_MOVE_SPEED = 260.0  # 2페이즈 시작 시 오른쪽 끝까지 걷는 속도
SCREEN_WIDTH = 1280.0  # Skill2 중 캐릭터를 가둘 화면 폭
SCREEN_HEIGHT = 720.0
SCREEN_MARGIN = 24.0
SKILL1_DURATION = BOSS_SPRITES["skill1"].duration
SKILL2_DURATION = BOSS_SPRITES["skill2"].duration
DEADSHOT_SPEED = 1400.0

# Skill2 중 레이저 패턴
LASER_COUNT = 3  # 먼저 단독으로 발사하는 레이저 수
LASER_DOUBLE_ROUNDS = 5  # 두 높이 동시 발사를 반복하는 횟수
LASER_FAST_DOUBLE_ROUNDS = 7  # 마지막에 빠르게 발사하는 동시 발사 횟수
LASER_INTERVAL = 3.0  # 단독/동시 발사 간격
LASER_FIRST_FAST_INTERVAL = 3.0  # 마지막 동시 발사 → 첫 빠른 동시 발사 간격
LASER_FAST_INTERVAL = 1.5  # 그 이후 빠른 동시 발사 간격
LASER_FAST_WARN_TIME = 1.0  # 빠른 동시 발사는 경고 1초
LASER_FAST_ACTIVE_TIME = 0.5  # 빠른 동시 발사는 발사 0.5초
PHASE2_COLLAPSE_TIME = 1.2  # 빠른 동시 발사 후 바닥으로 내려오는 시간
PHASE2_DOWN_TIME = 6.0  # 쓰러져 있는 동안 무적이 풀리는 시간

# 레이저 소리는 경고가 시작될 때가 아니라 실제로 발사되는 시점에 한 번만 재생한다.
LASER_SOUND_VOLUME = 0.8

# HP 34 미만 QTE: 상자 1층 이동 → 세 높이 경고 → 키 입력 → 점프 회피 → 전면 레이저
QTE_HP_THRESHOLD = 33  # 2페이즈 체력 하한에서 QTE 진입
QTE_RUN_SPEED = 400.0  # 상자까지 달려가는 속도 (천천히 뛰어가도록)
QTE_PLACE_TIMEOUT = 4.0  # 배치 연출 전체 제한 시간 (천천히 달려도 잘 도착하도록)
QTE_WARN_TIME = 2.0  # 세 높이 경고 표시 시간
QTE_INPUT_TIME = 3.0  # Q/W/E/R 순서 입력 제한 시간
QTE_LASER_TIME = 1.5  # QTE 레이저 발사 유지 시간
QTE_KEY_POOL = ("Q", "W", "E", "R")
QTE_SAFE_MARGIN = 70.0  # 가장 높은 레이저 위에 유지할 여유 높이
QTE_JUMP_MARGIN = 90.0  # 안전 높이보다 더 올라가는 점프 여유 높이
# QTE 성공 시 캐릭터가 화면 위로 완전히 사라질 높이 (발밑 기준)
QTE_OFFSCREEN_Y = SCREEN_HEIGHT + 60.0
QTE_STATES = ("qte_stand", "qte_float", "qte_place", "qte_warn",
              "qte_input", "qte_jump", "qte_fire", "qte_land")

# ---------------------------------------------------------------------------
# 3페이즈 탄막: 최종 대사 후 중앙으로 올라가고, 40초 탄막 → 6초 쓰러짐 → 재기 반복.
# ---------------------------------------------------------------------------
PHASE3_FLOAT_HEIGHT = 240.0  # 탄막 중 부유 높이
FINAL_FLOAT_HEIGHT = PHASE3_FLOAT_HEIGHT + 90.0  # 최종 결전에서는 더 높이 띄운다
PHASE3_RISE_TIME = RISING_TIME  # 먼저 제자리에서 공중으로 떠오르는 시간
PHASE3_MOVE_TIME = 1.0  # 떠오른 뒤 맵 중앙까지 가로로 이동하는 시간
PHASE3_BARRAGE_TIME = 40.0  # 탄막 지속 시간
PHASE3_COLLAPSE_TIME = 1.4  # 탄막 종료 후 바닥으로 내려오는 시간
PHASE3_DOWN_TIME = 6.0  # 쓰러진 뒤 다시 일어나기까지의 시간
PHASE3_GIMMICK_HP = 1  # 3페이즈 체력 하한에서 최종 기믹 대사 발동
PHASE3_GIMMICK_REVIVE_DELAY = 1.0  # 대사 종료 후 다시 일어나기까지의 시간
PHASE3_MISSILE_INTERVAL = 5.0  # 대사 후 탄막 중 미사일 낙하 간격
PHASE3_CENTER_X = 800.0  # 스테이지 3 맵 중앙 (world_w 1600 / 2)

# 최종 대사 이후: HP 100 회복 → 중앙으로 상승 → 캐릭터 추적 레이저 결전.
FINAL_LASER_SELF_DAMAGE = 5  # 레이저를 한 번 발사할 때마다 보스 HP 감소
FINAL_LASER_INTERVAL = 2.5  # 추적 레이저 발사 간격
FINAL_LASER_WARN_TIME = 1.2  # 캐릭터 위치를 따라가는 경고 시간
FINAL_LASER_ACTIVE_TIME = 0.8  # 발사 유지 시간
FINAL_LASER_LOCK_BEFORE = 1.0  # 발사 1초 전부터 위치 고정
FINAL_LASER_HIT_RADIUS = 38.0  # 대각선 레이저 피격 반경
FINAL_LASER_WARN_THICKNESS = 18.0  # 경고선 두께
FINAL_MISSILE_INTERVAL = 4.0  # 최종 결전 미사일 낙하 간격
FINAL_GRENADE_INTERVAL = 10.0  # 최종 결전 수류탄 5발 간격
FINAL_ENERGY_INTERVAL = 3.0  # 최종 결전 조준 에너지 볼 간격
FINAL_ENERGY_COUNT = 3  # 한 번에 발사하는 조준 에너지 볼 수
FINAL_ENERGY_SPREAD = math.radians(9.0)  # 조준 에너지 볼 부채꼴 간격
FINAL_ENERGY_SPEED = 260.0  # 조준 에너지 볼 속도
FINAL_VERTICAL_LASER_INTERVAL = 5.0  # HP 30 이후 수직 레이저 발사 간격
FINAL_VERTICAL_LASER_WARN_TIME = 2.0  # 수직 레이저 경고 시간
FINAL_VERTICAL_LASER_ACTIVE_TIME = 0.8  # 수직 레이저 발사 유지 시간
FINAL_VERTICAL_LASER_LOCK_BEFORE = 1.0  # 발사 1초 전부터 조준 고정
FINAL_VERTICAL_LASER_HIT_RADIUS = 34.0  # 수직 레이저 피격 반경
FINAL_HORIZONTAL_LASER_INTERVAL = 2.5  # 수직 레이저 이후 수평 레이저 간격
FINAL_HORIZONTAL_LASER_WARN_TIME = 2.0  # 수평 레이저 경고 시간
FINAL_HORIZONTAL_LASER_ACTIVE_TIME = 0.8  # 수평 레이저 발사 유지 시간
FINAL_HORIZONTAL_LASER_LOCK_BEFORE = 1.0  # 발사 1초 전부터 조준 고정
FINAL_STATES = ("final_rise", "final_move", "final_lasers")

# energy_ball.png: 1536x1024, 5열 x 2행(총 10프레임). 각 프레임의 알파 덩어리를
# 정사각형으로 잘라 중심을 고정하면 프레임 흔들림 없이 그릴 수 있다.
ENERGY_BALL_FILE = os.path.join(BASE_DIR, "sprites", "object",
                                "energy_ball.png")
ENERGY_COLS = 5
ENERGY_ROWS = 2
ENERGY_FRAMES = ENERGY_COLS * ENERGY_ROWS
ENERGY_FRAME_TIME = 0.08
ENERGY_SRC_X = (8, 314, 616, 928, 1236)
ENERGY_SRC_Y = (150, 590)
ENERGY_CROP = 300
ENERGY_BALL_SIZE = 48.0  # 화면에 그릴 지름
ENERGY_BALL_LIFE = 4.0
ENERGY_BALL_HIT_RADIUS = 9.0  # 그림보다 훨씬 작은 피격 판정 (회피하기 쉽게)
# 느리게 회전하는 3방 나선 + 4.5초마다 6방 링.
# 갑자기 튀어나오는 조준탄은 없애고, 일정한 간격의 나선만 사용한다.
ENERGY_SPIRAL_INTERVAL = 0.8
ENERGY_SPIRAL_COUNT = 3
ENERGY_SPIRAL_SPEED = 220.0
ENERGY_SPIRAL_TURN = 10.0  # 한 번 발사할 때 회전하는 각도(도)
ENERGY_RING_INTERVAL = 4.5
ENERGY_RING_COUNT = 6
ENERGY_RING_SPEED = 150.0
# 보스 주위를 도는 궤도 볼: 가까운 6개(작은 원) + 먼 3개(큰 원).
ENERGY_ORBIT_LIFE = 60.0  # 탄막 40초 동안 유지
ENERGY_ORBIT_NEAR_COUNT = 6
ENERGY_ORBIT_NEAR_RX = 130.0
ENERGY_ORBIT_NEAR_RY = 110.0
ENERGY_ORBIT_NEAR_SPEED = 1.1  # 라디안/초
ENERGY_ORBIT_FAR_COUNT = 3
ENERGY_ORBIT_FAR_RX = 600.0  # 화면 x 40~1240 에 해당
ENERGY_ORBIT_FAR_RY = 600.0  # RX와 같아서 완전한 원 (좌우 끝에서 화면 위아래로 나감)
ENERGY_ORBIT_FAR_SPEED = -0.55  # 가까운 궤도와 반대 방향으로 천천히
PHASE3_STATES = ("phase3_rise", "phase3_move", "phase3_barrage",
                 "phase3_collapse", "phase3_down",
                 "phase3_revive_stand", "phase3_revive_float")

LASER_WARN_TIME = 2.0  # 미리 경고를 띄우는 시간
LASER_ACTIVE_TIME = 1.0  # 레이저 유지 시간
LASER_HIT_HEIGHT = 40.0  # 피격 판정 높이
LASER_WARN_COLOR = (235, 40, 40)

# raser_sprite.png: 5열 x 2행 시트 (칸 500x362px). 10칸이 1~10프레임이다.
# 칸을 그냥 화면 중앙에 그리면 프레임마다 빔의 오른쪽 끝이 달라 시작점이 흔들린다.
# 각 프레임의 가장 오른쪽 알파 픽셀을 화면 오른쪽 끝에 고정해서 그린다.
# 1~3은 빠르게, 4~8은 느리게, 9~10은 다시 느리게 흐른다.
# 전체 합이 LASER_ACTIVE_TIME(1초)과 같다.
LASER_COLS = 5
LASER_ROWS = 2
LASER_FRAME_TIMES = (
    0.04, 0.04, 0.04,                    # 1~3프레임: 빠르게 (0.12초)
    0.11, 0.11, 0.11, 0.11, 0.11,        # 4~8프레임: 느리게 (0.55초)
    0.165, 0.165,                        # 9~10프레임: 다시 느리게 (0.33초)
)
# 각 프레임에서 칸 왼쪽 기준 가장 오른쪽 보이는 픽셀(알파 > 128)의 위치.
LASER_FRAME_RIGHT_OFFSETS = (477, 476, 476, 476, 476,
                             477, 476, 475, 476, 476)
# 각 프레임의 알파 가중 중심(원본 px, 칸 아래쪽 기준).
LASER_FRAME_CENTERS = (138, 141, 136, 135, 134,
                       168, 168, 169, 172, 170)
# 레이저 셀의 화면 세로 길이. 세 높이가 겹치지 않는 범위에서 1.2배 키웠다.
LASER_CELL_DRAW_HEIGHT = 300.0
# 가로는 오른쪽 끝을 고정한 채 왼쪽으로만 1.5배 늘린다.
LASER_WIDTH_SCALE = 1.5
# 레이저 그림만 고정으로 위로 올려 그린다. 피격 판정 높이는 그대로 유지.
LASER_DRAW_Y_OFFSET = 64.0

BOMB_MARGIN = ELLIPSE_W * 0.5
AIM_STATES = ("gimmick_start", "grenade", "aimed_grenade",
              "rock_stun", "rock_stun_down", "phase2",
              "phase2_move_right", "phase2_skill1", "phase2_skill2",
              "phase2_collapse", "phase2_down", "phase2_rise_again") \
             + QTE_STATES + PHASE3_STATES + FINAL_STATES

# 개발자 메뉴에서 이동할 수 있는 보스 페이즈 → 실제 상태 이름.
DEV_PHASE_STATES = {
    "phase1": "idle",
    "gimmick": "gimmick_start",
    "phase2": "phase2",
    "move_right": "phase2_move_right",
    "skill1": "phase2_skill1",
    "skill2": "phase2_skill2",
    "collapse": "phase2_collapse",
    "down": "phase2_down",
    "rise": "phase2_rise_again",
    "hp33": "phase2_skill2",  # HP 33: 다음 프레임에 QTE가 발동된다.
    "phase3_story": "phase2_down",  # 최종 대사 직전(쓰러져 있는 상태)
    "phase3": "phase3_barrage",
    "phase3_hp1": "phase3_down",  # HP 1 기믹 대사 직전
    "missile": "phase3_barrage",  # 대사 후 미사일 탄막
    "last_story": "phase3_down",  # 최종 대사 직전
    "final": "final_lasers",  # 최종 대사 후 추적 레이저 결전
}


class EnergyBall:
    """3페이즈 탄막용 에너지 볼 (energy_ball.png 애니메이션)."""

    def __init__(self, x, y, vx, vy, phase=0.0, orbit=None, life=None):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.t = phase
        self.life = ENERGY_BALL_LIFE if life is None else float(life)
        self.alive = True
        # orbit: 보스 주위를 도는 볼용 좌표 설정. 주면 vx/vy 대신 궤도를 따른다.
        self.orbit = orbit

    def __getstate__(self):
        return {name: getattr(self, name)
                for name in ("x", "y", "vx", "vy", "t", "life",
                             "alive", "orbit")}

    def __setstate__(self, state):
        for name, value in state.items():
            setattr(self, name, value)

    def update(self, dt):
        self.t += dt
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False
        if self.orbit is not None:
            angle = self.orbit["phase"] + self.orbit["omega"] * self.t
            self.x = self.orbit["cx"] + math.cos(angle) * self.orbit["rx"]
            self.y = self.orbit["cy"] + math.sin(angle) * self.orbit["ry"]
            return
        self.x += self.vx * dt
        self.y += self.vy * dt

    def draw(self, camera_x, shake_x=0.0):
        global _energy_sheet
        if _energy_sheet is None:
            _energy_sheet = pico2d.load_image(ENERGY_BALL_FILE)
        frame = int(self.t / ENERGY_FRAME_TIME) % ENERGY_FRAMES
        col, row = frame % ENERGY_COLS, frame // ENERGY_COLS
        left = ENERGY_SRC_X[col]
        # pico2d 시트는 아래쪽 원점이므로 위쪽 좌표를 뒤집는다.
        bottom = _energy_sheet.h - (ENERGY_SRC_Y[row] + ENERGY_CROP)
        _energy_sheet.clip_draw(
            left, bottom, ENERGY_CROP, ENERGY_CROP,
            self.x - camera_x + shake_x, self.y,
            ENERGY_BALL_SIZE, ENERGY_BALL_SIZE)


class BossPattern:
    def __init__(self, boss, game, ground_y, sky_y):
        self.boss = boss
        self.game = game
        self.ground_y = ground_y
        self.sky_y = sky_y
        self.state = "idle"
        self.time = 0.0
        self.melee_cooldown = 2.0
        self.ranged_cooldown = RANGED_COOLDOWN
        self.downtime_timer = DOWNTIME_INTERVAL

        self.ranged_volley = 0
        self.ranged_queue = 0
        self.next_bullet_t = 0.0
        self.last_shot_t = 0.0
        self._melee_hit_done = False
        self.volley = 0
        self.volley_shaken = False  # 한 차례(5발) 폭발당 한 번만 흔들린다
        self.aim_pos = None
        self.aim_x = 0.0
        self.last_bomb = None
        self.last_hit_handled = False
        self.handled_bombs = set()
        self.rock = None
        self.deadshot = None
        self.move_target_x = 0.0  # 2페이즈 오른쪽 끝 이동 목표
        self.lasers = []  # Skill2 레이저 {"t", "y", "hit"}
        self.last_laser_combo = None  # 직전 발사의 위치 조합 (frozenset)
        self.laser_count = 0  # 단독 발사로 생성한 레이저 수
        self.laser_double_rounds = 0  # 동시 발사 라운드 수
        self.laser_fast_rounds = 0  # 빠른 동시 발사 라운드 수
        self.laser_spawn_timer = 0.0
        self.gimmick_done = False  # 기믹 완료 후 HP 67이어도 재시작하지 않는다
        self.phase2_story_shown = False  # 낙석 후 2페이즈 대사 재생 여부
        self.final_hp60_story_shown = False  # 최종 결전 HP 60 대사 재생 여부
        self.final_hp60_story_pending = False  # HP 60 도달 후 1초 대기 중인지
        self.final_hp60_story_delay = 0.0  # HP 60 대사까지 남은 시간
        self.final_double_lasers = False  # HP 60 대사 이후 2발 동시 발사
        self.final_missile_timer = FINAL_MISSILE_INTERVAL  # 최종 결전 미사일 타이머
        self.final_grenade_timer = FINAL_GRENADE_INTERVAL  # 최종 결전 수류탄 타이머
        self.final_energy_timer = FINAL_ENERGY_INTERVAL  # 최종 결전 에너지 볼 타이머
        self.final_hp30_story_shown = False  # 최종 결전 HP 30 대사 재생 여부
        self.final_hp30_story_pending = False  # HP 30 도달 후 대사 대기 중인지
        self.final_hp30_story_delay = 0.0  # HP 30 대사까지 남은 시간
        self.final_vertical_lasers = False  # HP 30 이후 수직 추적 레이저 사용 여부
        self.final_vertical_laser_timer = FINAL_VERTICAL_LASER_INTERVAL
        self.final_horizontal_lasers = False  # 수직 레이저 이후 수평 추적 레이저
        self.final_horizontal_laser_timer = FINAL_HORIZONTAL_LASER_INTERVAL
        self.final_story_pending = False  # 최종 기믹 QTE 성공 후 쓰러졌는지
        self.final_story_shown = False  # 최종 대사 재생 여부
        self.qte_done = False  # HP 34 미만 QTE 를 한 번만 실행한다
        self.phase3_gimmick_started = False  # HP 1 도달 최종 기믹 대사 재생 여부
        self.phase3_gimmick_revive_delay = 0.0  # 대사 후 1초 뒤 재기 타이머
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL  # 미사일 낙하 타이머
        # 최종 대사 후 결전: 중앙 상승 → 추적 레이저.
        self.final_from_x = 0.0
        self.final_laser_timer = FINAL_LASER_INTERVAL
        self.final_laser_shots = 0
        self.qte_place_from = None  # 상자 1층으로 옮기기 전 캐릭터 위치
        self.qte_place_phase = "run"  # run → jump: 달려간 뒤 점프해 올라간다
        self.qte_keys = []  # 이번 QTE 에서 입력할 Q/W/E/R 세 글자
        self.qte_typed = 0  # 순서대로 입력한 글자 수
        self.qte_feedback = None  # good / bad / success 키 입력 피드백
        self.qte_feedback_time = 0.0
        self.qte_success = False
        self.qte_lethal = False  # QTE 실패 발사는 맞으면 즉사
        self.qte_kill_delay = 0.0  # 피격 모션을 보여준 뒤 사망 처리까지의 시간
        self.qte_hold_girl = False  # 레이저가 끝날 때까지 캐릭터를 공중에 둔다
        self.qte_safe_y = 0.0
        self.qte_offscreen_y = QTE_OFFSCREEN_Y  # 성공 점프 도착 높이
        # 3페이즈 탄막
        self.energy_balls = []
        self.energy_timers = {"spiral": 0.0, "ring": 0.0}
        self.energy_angle = 0.0
        self.orbit_spawned = False
        self.phase3_from_x = 0.0
        self._boss_bounds = (boss.left, boss.right)  # 3페이즈에서 넓힌 경계 복원용

    # ------------------------------------------------------------------
    # 세이브: 보스전 진행에 필요한 상태만 저장한다.
    # 게임/보스 참조와 투사체 참조는 다시 만들므로 담지 않는다.
    # ------------------------------------------------------------------
    def __getstate__(self):
        names = (
            "state", "time", "melee_cooldown", "ranged_cooldown",
            "downtime_timer", "ranged_volley", "ranged_queue",
            "next_bullet_t", "last_shot_t", "_melee_hit_done",
            "volley", "volley_shaken", "aim_pos", "aim_x",
            "last_hit_handled", "rock", "move_target_x", "lasers",
            "last_laser_combo", "laser_count", "laser_double_rounds",
            "laser_fast_rounds", "laser_spawn_timer", "gimmick_done",
            "phase2_story_shown", "final_hp60_story_shown",
            "final_hp60_story_pending", "final_hp60_story_delay",
            "final_double_lasers", "final_missile_timer",
            "final_grenade_timer", "final_energy_timer",
            "final_hp30_story_shown", "final_hp30_story_pending",
            "final_hp30_story_delay", "final_vertical_lasers",
            "final_vertical_laser_timer", "final_horizontal_lasers",
            "final_horizontal_laser_timer", "final_story_pending",
            "final_story_shown", "qte_done", "phase3_gimmick_started",
            "phase3_gimmick_revive_delay", "phase3_missile_timer",
            "final_from_x", "final_laser_timer", "final_laser_shots",
            "qte_place_from", "qte_place_phase", "qte_keys", "qte_typed",
            "qte_feedback", "qte_feedback_time", "qte_success",
            "qte_lethal", "qte_kill_delay", "qte_hold_girl",
            "qte_safe_y", "qte_offscreen_y", "energy_timers",
            "energy_angle", "orbit_spawned", "phase3_from_x",
        )
        data = {name: getattr(self, name) for name in names}
        data["energy_balls"] = [ball.__getstate__()
                                for ball in self.energy_balls]
        return data

    def __setstate__(self, state):
        state = dict(state)
        balls = state.pop("energy_balls", ())
        for name, value in state.items():
            setattr(self, name, value)
        self.energy_balls = []
        for ball_state in balls:
            ball = EnergyBall(ball_state["x"], ball_state["y"],
                              ball_state["vx"], ball_state["vy"],
                              ball_state["t"], ball_state["orbit"],
                              ball_state["life"])
            ball.__setstate__(ball_state)
            self.energy_balls.append(ball)
        # 살아 있는 투사체 참조는 세이브에 담지 않는다.
        self.handled_bombs = set()
        self.last_bomb = None
        self.deadshot = None
        if hasattr(self, "boss"):
            self._boss_bounds = (self.boss.left, self.boss.right)
        # 조준 수류탄은 투사체를 다시 만들 수 없으므로 기본 전투로 되돌린다.
        if self.state == "aimed_grenade" and self.last_bomb is None:
            self.gimmick_done = True
            if hasattr(self, "boss"):
                self.boss.hp_locked = False
            self.aim_pos = None
            self.state = "idle"
            self.time = 0.0

    # ------------------------------------------------------------------
    # 공통 유틸
    # ------------------------------------------------------------------
    def _enter(self, state):
        self.state = state
        self.time = 0.0

    def is_gimmick_active(self):
        """HP 66 기믹(수류탄~낙석) 진행 중인지."""
        return self.state in GIMMICK_STATES

    def _clear_attack(self):
        self.boss.attack_t = None
        self.boss.current_attack = None

    def _touching_girl(self):
        gx, gy, gw, gh = self.game.girl.rect()
        bx, by, bw, bh = self.boss.rect()
        return (gx < bx + bw and gx + gw > bx
                and gy < by + bh and gy + gh > by)

    def _face_girl(self):
        self.boss.facing = 1 if self.game.girl.x >= self.boss.x else -1

    def _muzzle(self):
        return (self.boss.x + self.boss.facing * MUZZLE_DX,
                self.boss.y + self.boss.height * MUZZLE_DY_RATIO)

    def _fire_one(self):
        """지금 이 순간의 캐릭터 위치를 향해 총알 한 발을 발사한다."""
        girl = self.game.girl
        sx, sy = self._muzzle()
        tx = girl.focus_x()
        ty = girl.y + girl.HITBOX_H * 0.55
        self.game.bullets.append(self._aimed_bullet(sx, sy, tx, ty))
        self.last_shot_t = self.time
        self.game.sfx.play("gunfire_sound.mp3", 0.5)

    def _start_volley(self, index):
        """Boss_Fire 한 번 재생 후 첫 발을 쏘고, 나머지는 0.5초 간격으로 예약한다."""
        self.ranged_volley = index
        self.ranged_queue = RANGED_SHOTS[index] - 1
        self.next_bullet_t = self.time + RANGED_BULLET_GAP
        self._clear_attack()  # 이전 차례 애니메이션이 남아 있어도 새 모션을 재생
        self._face_girl()
        self.boss.play_attack("fire")
        self._fire_one()

    def _aimed_bullet(self, sx, sy, tx, ty, speed=BULLET_SPEED):
        dx, dy = tx - sx, ty - sy
        length = max(1.0, math.hypot(dx, dy))
        return Bullet(sx, sy, 1 if dx >= 0.0 else -1,
                      vx=dx / length * speed, vy=dy / length * speed)

    def _clamp_x(self, x):
        # 경고 타원이 화면 안에 들어오도록 한다.
        camera = self.game.camera
        return max(camera + BOMB_MARGIN,
                   min(camera + 1280 - BOMB_MARGIN, x))

    def _throw_origin(self):
        """수류탄이 손을 떠나는 위치. 보스가 떠 있으면 그 높이를 따라간다."""
        boss = self.boss
        return (boss.x + boss.facing * MUZZLE_DX,
                boss.y + boss.float_offset
                + boss.height * MUZZLE_DY_RATIO + 40.0)

    def _throw(self, count):
        girl = self.game.girl
        origin = self._throw_origin()
        for i in range(count):
            x = girl.focus_x() + (i - (count - 1) * 0.5) * 120.0
            bomb = Bomb(self._clamp_x(x), self.ground_y, self.sky_y,
                        image_kind="grenade", throw_from=origin)
            bomb.boss_pattern = True  # 기본 폭탄 피격 처리를 건너뛴다.
            self.game.bombs.bombs.append(bomb)
        self.game.sfx.play("bomb_sound.mp3", 0.35)

    def _throw_at(self, x):
        bomb = Bomb(x, self.ground_y, self.sky_y,
                    image_kind="grenade", throw_from=self._throw_origin())
        bomb.boss_pattern = True
        self.game.bombs.bombs.append(bomb)
        self.last_bomb = bomb
        self.last_hit_handled = False
        self.game.sfx.play("bomb_sound.mp3", 0.35)

    def _grenade_hit(self, bomb):
        """바닥 타원 범위만 검사한다. 공중 여부와 무관하게 피격."""
        if self.game.girl.take_hit(bomb.x):
            self.game.sfx.play("female_deathsound.mp3")
            self.game.shake = max(self.game.shake, 11.0)

    def _deadshot(self):
        # 기둥이 없으면 피할 수 없는 총알 1발. 맞으면 즉사.
        girl = self.game.girl
        sx, sy = self._muzzle()
        bullet = self._aimed_bullet(
            sx, sy, girl.focus_x(), girl.y + girl.HITBOX_H * 0.5,
            DEADSHOT_SPEED)
        bullet.kill_player = True
        self.deadshot = bullet
        self.game.bullets.append(bullet)
        self.game.sfx.play("gunfire_sound.mp3", 0.7)

    def _update_deadshot(self, dt):
        if self.deadshot is None:
            return
        if not self.deadshot.alive:
            self.deadshot = None
            if self.game.girl.state != "retire" and self.state == "aimed_grenade":
                # 혹시 빗나가면 잠금을 풀고 기본 전투로 되돌린다.
                self.gimmick_done = True
                self.boss.hp_locked = False
                self.aim_pos = None
                self._enter("idle")
            return
        girl = self.game.girl
        dx = girl.focus_x() - self.deadshot.x
        dy = girl.y + girl.HITBOX_H * 0.5 - self.deadshot.y
        length = max(1.0, math.hypot(dx, dy))
        self.deadshot.vx = dx / length * DEADSHOT_SPEED
        self.deadshot.vy = dy / length * DEADSHOT_SPEED

    def _begin_downtime(self):
        self.boss.stunned = True
        self.boss.stun_sheet = "hurt"
        self._clear_attack()
        self._enter("downtime")

    def _end_downtime(self):
        self.boss.stunned = False
        self.boss.stun_sheet = None
        self.boss.anim_time = 0.0
        self.boss.rise_time = 0.0  # Boss_Rising 으로 일어난다
        self.downtime_timer = DOWNTIME_INTERVAL
        self._enter("idle")

    def _begin_gimmick(self):
        self.boss.hp_locked = True
        self.boss.stunned = False
        self.boss.stun_sheet = None
        self._clear_attack()
        self.downtime_timer = DOWNTIME_INTERVAL
        self.volley = 0
        self.volley_shaken = False
        self.aim_pos = None
        self.last_bomb = None
        self.last_hit_handled = False
        self.rock = None
        self.deadshot = None
        self.handled_bombs = set()
        self.phase2_story_shown = False
        self._enter("gimmick_start")

    def _next_volley(self):
        self.volley += 1
        self.volley_shaken = False
        self._face_girl()
        self.boss.play_attack("throw")
        self._throw(VOLLEY_BOMBS)
        self._enter("grenade")

    def on_bombs_landed(self, bombs):
        """일반 수류탄 착탄: 바닥 타원 안이면 공중 여부와 무관하게 피격."""
        landed_any = False
        for bomb in bombs:
            if not getattr(bomb, "boss_pattern", False):
                continue
            if bomb is self.last_bomb or bomb in self.handled_bombs:
                continue
            self.handled_bombs.add(bomb)
            landed_any = True
            if abs(self.game.girl.focus_x() - bomb.x) <= ELLIPSE_W * 0.5:
                self._grenade_hit(bomb)
        if landed_any and not self.volley_shaken:
            # 한 차례에 5발이 동시에 터져도 화면 흔들림은 한 번만 준다.
            self.volley_shaken = True
            self.game.shake = max(self.game.shake, GRENADE_SHAKE)

    def schedule_final_hp60_story(self):
        """최종 결전 HP 60 도달을 기록하고 1초 뒤 대사를 예약한다."""
        if (self.state not in FINAL_STATES or self.final_hp60_story_shown
                or self.final_hp60_story_pending
                or self.boss.hp > HP60_STORY_HP):
            return
        self.final_hp60_story_pending = True
        self.final_hp60_story_delay = HP60_STORY_DELAY

    def update_final_hp60_story_delay(self, dt):
        """HP 60 도달 1초 뒤 대사를 시작한다. 시작했으면 True."""
        if (not self.final_hp60_story_pending or self.final_hp60_story_shown
                or self.state not in FINAL_STATES
                or self.game.state != "play"):
            return False
        self.final_hp60_story_delay = max(
            0.0, self.final_hp60_story_delay - dt)
        if self.final_hp60_story_delay > 0.0:
            return False
        self.final_hp60_story_pending = False
        self.final_hp60_story_shown = True
        # 이 대사 이후에는 추적 레이저를 한 번에 두 발씩 발사한다.
        self.final_double_lasers = True
        notify = getattr(self.game, "begin_hp60_story", None)
        if notify is not None:
            notify()
        return self.game.state != "play"

    def schedule_final_hp30_story(self):
        """최종 결전 HP 30 도달을 기록한다. 대사는 즉시 시작한다."""
        if (self.state not in FINAL_STATES or self.final_hp30_story_shown
                or self.final_hp30_story_pending
                or self.boss.hp > HP30_STORY_HP):
            return
        self.final_hp30_story_pending = True
        self.final_hp30_story_delay = HP30_STORY_DELAY

    def update_final_hp30_story_delay(self, dt):
        """HP 30 대사를 시작하면 True. 이후 수직 추적 레이저가 활성화된다."""
        if (not self.final_hp30_story_pending or self.final_hp30_story_shown
                or self.state not in FINAL_STATES
                or self.game.state != "play"):
            return False
        self.final_hp30_story_delay = max(
            0.0, self.final_hp30_story_delay - dt)
        if self.final_hp30_story_delay > 0.0:
            return False
        self.final_hp30_story_pending = False
        self.final_hp30_story_shown = True
        # 대사가 끝난 뒤부터 5초 간격으로 수직 레이저를 쏜다.
        self.final_vertical_lasers = True
        notify = getattr(self.game, "begin_hp30_story", None)
        if notify is not None:
            notify()
        return self.game.state != "play"

    # ------------------------------------------------------------------
    # 상태 업데이트
    # ------------------------------------------------------------------
    def update(self, dt):
        boss = self.boss
        if not boss.alive:
            return
        self.time += dt
        if self.qte_feedback_time > 0.0:
            self.qte_feedback_time = max(0.0, self.qte_feedback_time - dt)
            if self.qte_feedback_time == 0.0:
                self.qte_feedback = None
        # 즉사기 맞음: 피격 애니메이션이 끝난 뒤에 사망 애니메이션으로 전환한다.
        if self.qte_kill_delay > 0.0:
            self.qte_kill_delay = max(0.0, self.qte_kill_delay - dt)
            if self.qte_kill_delay == 0.0 and self.state in QTE_STATES:
                self.game.girl.die()
        self._update_deadshot(dt)

        # 최종 결전 HP 60 대사는 1초 뒤에 시작한다.
        if self.update_final_hp60_story_delay(dt):
            return
        # HP 30 대사는 즉시 시작하고, 이후 수직 추적 레이저가 추가된다.
        if self.update_final_hp30_story_delay(dt):
            return

        # 최종 결전 내내 미사일/수류탄/조준 에너지 볼을 계속 쏟아붓는다.
        self._update_final_gimmicks(dt)

        # HP 67 이하 감지는 한 번만 진입한다.
        if not self.gimmick_done and self.state not in AIM_STATES \
                and boss.hp <= GIMMICK_HP:
            self._begin_gimmick()

        # 일반 보스전 2페이즈에서만 QTE를 시작한다. 최종 결전에서는 재생하지 않는다.
        if (boss.phase_state == 2 and not self.qte_done
                and boss.hp <= QTE_HP_THRESHOLD
                and self.state not in QTE_STATES
                and self.state not in FINAL_STATES):
            self._begin_qte()

        # 3페이즈 HP 하한(1)에 닿으면 전부 쏟아부어 대사를 재생한다.
        if (boss.phase_state >= 3 and not self.phase3_gimmick_started
                and boss.hp <= PHASE3_GIMMICK_HP):
            notify = getattr(self.game, "begin_phase3_gimmick_story", None)
            if notify is not None and self.game.state == "play":
                self.phase3_gimmick_started = True
                notify()
                if self.game.state != "play":
                    return

        getattr(self, "_state_" + self.state)(dt)

    def _state_idle(self, dt):
        boss = self.boss
        self.melee_cooldown = max(0.0, self.melee_cooldown - dt)
        self.ranged_cooldown = max(0.0, self.ranged_cooldown - dt)
        self.downtime_timer = max(0.0, self.downtime_timer - dt)

        if self.downtime_timer <= 0.0:
            self._begin_downtime()
            return
        if self._touching_girl():
            if self.melee_cooldown <= 0.0:
                self._face_girl()
                self.boss.play_attack("knife")
                self._melee_hit_done = False
                self._enter("melee")
            return
        if self.ranged_cooldown <= 0.0:
            self.ranged_cooldown = RANGED_COOLDOWN
            self._enter("ranged")
            self._start_volley(0)

    def _state_melee(self, dt):
        if not self._melee_hit_done and self.time >= MELEE_STRIKE_TIME \
                and self._touching_girl():
            if self.game.girl.take_hit(self.boss.x):
                self._melee_hit_done = True
                self.game.sfx.play("female_deathsound.mp3")
                self.game.shake = max(self.game.shake, 11.0)
                self.game.burst(self.game.girl.x, self.game.girl.y + 100,
                                (255, 120, 140), 16, 320, 0.6, 4)
                if self.game.girl.hp <= 0:
                    self.game.best_score = max(self.game.best_score,
                                               self.game.score)
        if self.time >= MELEE_ANIM_TIME:
            self.melee_cooldown = MELEE_COOLDOWN
            self._clear_attack()
            self._enter("idle")

    def _state_ranged(self, dt):
        # 남은 발을 0.5초 간격으로 한 발씩 발사한다.
        if self.ranged_queue > 0 and self.time >= self.next_bullet_t:
            self._fire_one()
            self.ranged_queue -= 1
            self.next_bullet_t += RANGED_BULLET_GAP
        if self.ranged_queue > 0:
            return
        # 현재 차례가 끝나면 정해진 대기 후 다음 차례로 넘어간다.
        gap = RANGED_GAP[self.ranged_volley] \
            if self.ranged_volley < len(RANGED_GAP) else FIRE_ANIM_TIME
        if self.time < self.last_shot_t + gap:
            return
        if self.ranged_volley < len(RANGED_SHOTS) - 1:
            self._start_volley(self.ranged_volley + 1)
        else:
            self._clear_attack()
            self._enter("idle")

    def _state_downtime(self, dt):
        if self.time >= DOWNTIME_DURATION:
            self._end_downtime()

    def _state_gimmick_start(self, dt):
        if self.time >= GIMMICK_START_TIME:
            self._next_volley()

    def _state_grenade(self, dt):
        if self.time < THROW_ANIM_TIME + VOLLEY_GAP:
            return
        self._clear_attack()
        if self.volley < VOLLEY_COUNT:
            self._next_volley()
            return
        # 마지막 조준 수류탄.
        self.volley_shaken = False  # 세 번째 차례 폭발과 별도로 한 번 흔들린다
        self._face_girl()
        self.boss.play_attack("throw")
        x = self._clamp_x(self.game.girl.focus_x())
        self._throw_at(x)
        self.aim_pos = (x, self.ground_y)
        self._enter("aimed_grenade")

    def _state_aimed_grenade(self, dt):
        if self.time < AIM_TRACK_TIME - AIM_LOCK_BEFORE:
            self.aim_x = self._clamp_x(self.game.girl.focus_x())
            self.aim_pos = (self.aim_x, self.ground_y)
            if self.last_bomb is not None:
                # 투척 중에도 조준 위치를 실시간으로 갱신한다.
                self.last_bomb.x = self.aim_x
            return
        if self.last_hit_handled or self.last_bomb is None:
            return
        if not self.last_bomb.exploded:
            return
        self.last_hit_handled = True
        self.game.shake = max(self.game.shake, GRENADE_SHAKE)
        # 마지막 수류탄도 착탄 타원 안에 있을 때만 체력이 깎인다.
        if abs(self.game.girl.focus_x() - self.last_bomb.x) <= ELLIPSE_W * 0.5:
            self._grenade_hit(self.last_bomb)

        scenery = self.game.world.scenery
        if scenery is None or scenery.pillar_at(self.aim_x) is None:
            self._deadshot()
        else:
            self.rock = {
                "x": self.boss.x,
                "target": self.boss.y + self.boss.height * 0.8,
                "t": 0.0,
            }
            self.game.shake = max(self.game.shake, 24.0)
            self.game.sfx.play("bomb_sound.mp3", 0.5)
            self.game.burst(self.boss.x, self.rock["target"],
                            (150, 150, 165), 24, 340, 0.7, 5)
            self._clear_attack()
            self._enter("rock_stun")

    def _state_rock_stun(self, dt):
        if self.rock is None:
            return
        self.rock["t"] += dt
        if self.rock["t"] >= ROCK_FALL_TIME:
            self.rock = None
            self.boss.stunned = True
            self.boss.stun_sheet = "retire2"
            self.boss.anim_time = 0.0
            self.game.shake = max(self.game.shake, 12.0)
            self.phase2_story_shown = False
            self._enter("rock_stun_down")

    def _state_rock_stun_down(self, dt):
        # 보스가 쓰러진 지 1초 뒤에 2페이즈 대사를 시작한다.
        if (not self.phase2_story_shown
                and self.time >= PHASE2_STORY_DELAY):
            self.phase2_story_shown = True
            notify = getattr(self.game, "begin_phase2_story", None)
            if notify is not None:
                notify()
        if self.time >= ROCK_STUN_TIME:
            self._finish_rock_stun()

    def on_phase2_story_finished(self):
        """대사가 끝나면 바로 다음 페이즈로 넘어간다."""
        if self.state == "rock_stun_down":
            self._finish_rock_stun()
        elif self.state == "phase2_down" and self.final_story_pending:
            # 최종 대사가 끝나면 다시 일어나지 않고 3페이즈 탄막을 시작한다.
            self._begin_phase3()

    def on_phase3_gimmick_story_finished(self):
        """HP 1 대사가 끝나면 1초 뒤 재기하고 미사일 탄막을 시작한다."""
        self.phase3_gimmick_started = True
        self.phase3_gimmick_revive_delay = PHASE3_GIMMICK_REVIVE_DELAY
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL
        self._reset_phase3_barrage()

    def sync_final_boss_pose(self):
        """최종 결전 대사 중에도 전투와 같은 보스 위치를 유지한다."""
        boss = self.boss
        boss.x = PHASE3_CENTER_X
        boss.float_offset = FINAL_FLOAT_HEIGHT
        boss.walking = False

    def on_phase3_last_story_finished(self):
        """최종 대사가 끝나면 HP 100으로 되살아나 추적 레이저 결전을 시작한다."""
        boss = self.boss
        self.final_from_x = boss.x
        self.final_laser_timer = FINAL_LASER_INTERVAL
        self.final_laser_shots = 0
        self.final_hp60_story_shown = False
        self.final_hp60_story_pending = False
        self.final_hp60_story_delay = 0.0
        self.final_double_lasers = False
        self.final_missile_timer = FINAL_MISSILE_INTERVAL
        self.final_grenade_timer = FINAL_GRENADE_INTERVAL
        self.final_energy_timer = FINAL_ENERGY_INTERVAL
        self.final_hp30_story_shown = False
        self.final_hp30_story_pending = False
        self.final_hp30_story_delay = 0.0
        self.final_vertical_lasers = False
        self.final_vertical_laser_timer = FINAL_VERTICAL_LASER_INTERVAL
        self.final_horizontal_lasers = False
        self.final_horizontal_laser_timer = FINAL_HORIZONTAL_LASER_INTERVAL
        # 최종 결전은 일반 보스전의 기믹/QTE/HP1 대사를 이미 끝낸 상태다.
        self.gimmick_done = True
        self.qte_done = True
        self.phase3_gimmick_started = True
        self.phase3_gimmick_revive_delay = 0.0
        self.final_story_pending = False
        self.final_story_shown = True
        # 최종 결전으로 넘어가면 캐릭터 체력을 전부 회복한다.
        self.game.girl.hp = self.game.girl.MAX_HP
        self.energy_balls = []
        self.lasers = []
        self.game.bullets.clear()
        self.game.bombs.bombs.clear()

        # 플레이어 공격으로는 더 이상 체력이 줄지 않는다. 레이저 발사만 HP를 깎는다.
        boss.hp = boss.max_hp
        boss.alive = True
        boss.hp_locked = True
        boss.finishable = False
        boss.hovering = True
        boss.stunned = False
        boss.stun_sheet = None
        boss.anim_time = 0.0
        boss.hit_time = 0.0
        boss.hit_cooldown = 0.0
        boss.rise_time = 0.0
        boss.float_offset = 0.0
        # 최종 결전은 맵 중앙에서 벌어지므로 행동 경계도 전체로 넓힌다.
        boss.left = 0.0
        boss.right = float(self.game.world.world_w)
        boss.x = self.final_from_x
        boss.walking = False
        boss.phase_state = FINAL_PHASE
        self.game.boss_phase_checkpoint = "final"
        self._clear_attack()
        self.game.camera_follow = "boss"
        self.game.girl.set_input_lock(True)
        self._enter("final_rise")

    def _finish_rock_stun(self):
        """낙석 기절을 끝내고 보스를 일어나게 한 뒤 2페이즈로 진입한다."""
        self.boss.stunned = False
        self.boss.stun_sheet = None
        self.boss.anim_time = 0.0
        self.boss.rise_time = 0.0  # Boss_Rising 으로 일어난다
        self.boss.phase_state = 2
        self.boss.hp_locked = False
        self.gimmick_done = True
        # 1페이즈가 끝나면 캐릭터 체력을 전부 회복한다.
        self.game.girl.hp = self.game.girl.MAX_HP
        self.downtime_timer = DOWNTIME_INTERVAL
        self.ranged_cooldown = RANGED_COOLDOWN
        self.melee_cooldown = MELEE_COOLDOWN
        self.aim_pos = None
        self.game.boss_phase_checkpoint = "phase2"
        self._enter("phase2")

    def _begin_phase2_move(self):
        """보스가 오른쪽 끝으로 걸어가고 카메라가 보스를 따라간다."""
        self.boss.hovering = True  # 자동 추적 이동을 막고 무적도 유지한다
        self.boss.float_offset = 0.0
        self.boss.facing = 1
        self.move_target_x = self.boss.right - self.boss.width * 0.5
        self.game.camera_follow = "boss"
        self._clear_attack()
        self._enter("phase2_move_right")

    def _state_phase2(self, dt):
        self.boss.phase_state = 2
        if self.time >= PHASE2_ANIM_TIME:
            self._begin_phase2_move()

    def _state_phase2_move_right(self, dt):
        """오른쪽 끝에 닿으면 곧바로 Skill1 로 떠오른다."""
        boss = self.boss
        if boss.x < self.move_target_x:
            boss.x = min(self.move_target_x,
                         boss.x + PHASE2_MOVE_SPEED * dt)
            boss.walking = True
            boss.facing = 1
            return
        boss.walking = False
        self._begin_phase2_skills()

    def _begin_phase2_skills(self):
        """오른쪽 끝에서 왼쪽을 바라보며 Skill1 로 떠오르기 시작한다."""
        self.boss.hovering = True
        self.boss.facing = -1
        self.boss.float_offset = 0.0
        self._clear_attack()
        self.boss.play_attack("skill1")
        self._enter("phase2_skill1")

    def _state_phase2_skill1(self, dt):
        """Skill1 모션과 함께 공중으로 떠오른다."""
        t = min(1.0, self.time / SKILL1_DURATION)
        self.boss.float_offset = PHASE2_FLOAT_HEIGHT * t
        if self.time >= SKILL1_DURATION:
            # 곧바로 Skill2 를 무한 반복한다.
            self.boss.float_offset = PHASE2_FLOAT_HEIGHT
            self.lasers = []
            self.laser_count = 0
            self.laser_double_rounds = 0
            self.laser_fast_rounds = 0
            self.laser_spawn_timer = 0.0
            self._clear_attack()
            self.boss.play_attack("skill2")
            self._enter("phase2_skill2")

    def _dev_begin_phase3_down(self, hp, finishable):
        """개발자 이동: 3페이즈 쓰러짐 상태에서 대사를 기다린다."""
        boss = self.boss
        self._begin_phase3(hp=hp)
        self.phase3_gimmick_started = finishable  # True면 기믹 대사 생략
        self.phase3_gimmick_revive_delay = 0.0
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL
        boss.x = PHASE3_CENTER_X
        boss.hovering = False
        boss.float_offset = 0.0
        boss.rise_time = RISING_TIME
        boss.stunned = True
        boss.stun_sheet = "retire2"
        boss.anim_time = 0.0
        boss.finishable = finishable
        self.game.girl.set_input_lock(False)
        self._enter("phase3_down")

    def dev_set_phase(self, phase):
        """개발자 메뉴: 보스를 원하는 페이즈로 즉시 이동시킨다."""
        state = DEV_PHASE_STATES.get(phase, "idle")
        # 개발자 이동도 사망 재시작 체크포인트로 반영한다.
        if phase in ("phase1", "gimmick"):
            self.game.boss_phase_checkpoint = "phase1"
        elif phase in ("phase3", "phase3_story", "phase3_hp1", "missile",
                       "last_story", "final"):
            self.game.boss_phase_checkpoint = "phase3"
        else:
            self.game.boss_phase_checkpoint = "phase2"
        boss = self.boss
        boss.left, boss.right = self._boss_bounds

        # 이전 페이즈의 총알/수류탄/레이저를 정리한다.
        self.lasers = []
        self.last_laser_combo = None
        self.laser_count = 0
        self.laser_double_rounds = 0
        self.laser_fast_rounds = 0
        self.laser_spawn_timer = 0.0
        self.deadshot = None
        self.rock = None
        self.aim_pos = None
        self.handled_bombs = set()
        self.game.bullets.clear()
        self.energy_balls = []
        self.final_story_pending = False
        self.final_story_shown = False
        self.final_hp60_story_shown = False
        self.final_hp60_story_pending = False
        self.final_hp60_story_delay = 0.0
        self.final_double_lasers = False
        self.final_missile_timer = FINAL_MISSILE_INTERVAL
        self.final_grenade_timer = FINAL_GRENADE_INTERVAL
        self.final_energy_timer = FINAL_ENERGY_INTERVAL
        self.final_hp30_story_shown = False
        self.final_hp30_story_pending = False
        self.final_hp30_story_delay = 0.0
        self.final_vertical_lasers = False
        self.final_vertical_laser_timer = FINAL_VERTICAL_LASER_INTERVAL
        self.final_horizontal_lasers = False
        self.final_horizontal_laser_timer = FINAL_HORIZONTAL_LASER_INTERVAL
        self.qte_done = False
        self.phase3_gimmick_started = False
        self.phase3_gimmick_revive_delay = 0.0
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL
        self.final_from_x = 0.0
        self.final_laser_timer = FINAL_LASER_INTERVAL
        self.final_laser_shots = 0
        self.game.phase3_last_story_started = False
        self.qte_place_from = None
        self.qte_place_phase = "run"
        self.qte_keys = []
        self.qte_typed = 0
        self.qte_feedback = None
        self.qte_feedback_time = 0.0
        self.qte_success = False
        self.qte_lethal = False
        self.qte_kill_delay = 0.0
        self.qte_hold_girl = False
        self.qte_safe_y = 0.0
        self.qte_offscreen_y = QTE_OFFSCREEN_Y

        boss.alive = True
        boss.death_time = 0.0
        boss.hp_locked = False
        boss.finishable = False
        boss.stunned = False
        boss.stun_sheet = None
        boss.hovering = False
        boss.float_offset = 0.0
        boss.walking = False
        boss.anim_time = 0.0
        boss.hit_time = 0.0
        boss.idle_time = 0.0
        boss.entry_walking = False
        boss.entry_idle = 0.0
        # 기본은 완전히 일어선 자세. '다시 일어남' 페이즈에서만 rising 을 재생한다.
        boss.rise_time = RISING_TIME
        boss.hit_cooldown = 0.0
        boss.facing = -1
        self._clear_attack()
        self.game.camera_follow = "girl"
        self.game.girl.set_input_lock(False)
        self.game.girl.hp = self.game.girl.MAX_HP

        if state == "idle":
            boss.hp = boss.max_hp
            boss.phase_state = 1
            self.gimmick_done = False
            self._enter("idle")
            return

        if state == "gimmick_start":
            boss.hp = GIMMICK_HP
            boss.phase_state = 1
            self.gimmick_done = False
            self._begin_gimmick()
            return

        # 2페이즈 이후는 HP 66(기믹 종료 직후 체력)으로 맞춘다.
        boss.hp = 66
        boss.phase_state = 2
        self.gimmick_done = True
        if phase in ("hp33", "phase3_story", "phase3", "phase3_hp1",
                     "missile", "last_story"):
            self.final_hp60_story_shown = True  # 결전 전이므로 대사 대상이 아니다.
            self.final_hp30_story_shown = True

        if phase == "hp33":
            # HP 33 = 2→3페이즈 경계이자 최종 QTE 발동 지점.
            # 아래 phase2_skill2 설정을 그대로 통과하면 다음 프레임에 QTE가 시작된다.
            boss.hp = 33
            self.final_hp60_story_shown = True
            self.final_hp30_story_shown = True
            self.qte_done = False
        elif phase == "phase3_story":
            # QTE 성공 직후 쓰러진 상태. 1초 뒤 '3_final' 대사가 재생되고,
            # 대사가 끝나면 3페이즈 탄막으로 진입한다.
            boss.hp = 33
            self.final_hp60_story_shown = True
            self.final_hp30_story_shown = True
            self.qte_done = True
            self.final_story_pending = True
            self.final_story_shown = False
            boss.x = boss.right - boss.width * 0.5
            boss.hovering = False
            boss.float_offset = 0.0
            boss.stunned = True
            boss.stun_sheet = "retire2"
            boss.anim_time = 0.0
            self.game.camera_follow = "boss"
            self._enter("phase2_down")
            return
        elif phase == "phase3_hp1":
            # HP 1 쓰러짐: 다음 프레임에 '3_gimmick' 대사가 재생된다.
            self._dev_begin_phase3_down(PHASE3_GIMMICK_HP, finishable=False)
            return
        elif phase == "missile":
            # 대사 직후부터 미사일이 떨어지는 3페이즈 탄막.
            self._begin_phase3(hp=PHASE3_GIMMICK_HP)
            self.phase3_gimmick_started = True
            self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL
            boss.x = PHASE3_CENTER_X
            boss.float_offset = PHASE3_FLOAT_HEIGHT
            boss.rise_time = RISING_TIME
            self.game.girl.set_input_lock(False)
            self._enter("phase3_barrage")
            return
        elif phase == "last_story":
            # 미사일 탄막 후 쓰러진 상태. 한 대 때리면 최종 대사가 시작된다.
            self._dev_begin_phase3_down(PHASE3_GIMMICK_HP, finishable=True)
            return
        elif phase == "final":
            # 최종 대사 직후의 추적 레이저 결전.
            boss.x = PHASE3_CENTER_X
            boss.hp = 0
            self.on_phase3_last_story_finished()
            self.game.phase3_last_story_started = True
            boss.float_offset = FINAL_FLOAT_HEIGHT
            self.final_from_x = PHASE3_CENTER_X
            self.game.girl.set_input_lock(False)
            self._enter("final_lasers")
            return

        if state == "phase2":
            self._enter("phase2")
            return

        target_x = boss.right - boss.width * 0.5
        if state == "phase2_move_right":
            boss.x = max(boss.left + boss.width * 0.5, target_x - 400.0)
            self._begin_phase2_move()
            return

        boss.x = target_x
        boss.facing = -1
        self.game.camera_follow = "boss"
        if state == "phase2_skill1":
            boss.hovering = True
            boss.float_offset = 0.0
            self._begin_phase2_skills()
        elif state == "phase2_skill2":
            boss.hovering = True
            boss.float_offset = PHASE2_FLOAT_HEIGHT
            self._clear_attack()
            boss.play_attack("skill2")
            self._enter("phase2_skill2")
        elif state == "phase2_collapse":
            boss.hovering = True
            boss.float_offset = PHASE2_FLOAT_HEIGHT
            self._begin_collapse()
        elif state == "phase2_down":
            boss.hovering = False
            boss.float_offset = 0.0
            boss.stunned = True
            boss.stun_sheet = "retire2"
            self._enter("phase2_down")
        elif state == "phase2_rise_again":
            boss.hovering = False
            boss.float_offset = 0.0
            boss.rise_time = 0.0
            self._enter("phase2_rise_again")
        elif state == "phase3_barrage":
            boss.hp = 33  # 3페이즈 시작 체력
            # 개발자 이동도 같은 연출을 타도록 바로 탄막으로 가지 않는다.
            self._begin_phase3()

    def _laser_heights(self):
        """캐릭터가 밟을 수 있는 세 높이: 지면, 상자 1층, 상자 2층."""
        heights = [self.ground_y]
        for kind, prop, cx in self.game.world.furniture:
            if kind == "high":
                heights.append(prop.level_surface(1)[2])
                heights.append(prop.level_surface(2)[2])
                break
        return heights

    @staticmethod
    def _laser_frame(t, speed=1.0):
        """발사 경과 시간을 0~9 프레임 번호로 바꾼다.

        speed=2 는 발사 시간이 절반(0.5초)인 빠른 동시 발사용이다.
        """
        elapsed = 0.0
        for index, duration in enumerate(LASER_FRAME_TIMES):
            elapsed += duration
            if t * speed < elapsed:
                return index
        return len(LASER_FRAME_TIMES) - 1

    def _choose_laser_heights(self, count):
        """직전 발사와 같은 위치 조합은 피해서 높이를 고른다.

        조합은 순서 없이 비교한다. 선택지가 하나뿐이면 어쩔 수 없이 쓴다.
        """
        heights = self._laser_heights()
        combos = [frozenset(c) for c in itertools.combinations(heights, count)]
        if not combos:
            return [random.choice(heights) for _ in range(count)]
        candidates = [c for c in combos if c != self.last_laser_combo]
        chosen = random.choice(candidates or combos)
        self.last_laser_combo = chosen
        return list(chosen)

    def _spawn_laser(self):
        self.lasers.append({
            "t": 0.0,
            "y": self._choose_laser_heights(1)[0],
            "hit": False,
            "warn": LASER_WARN_TIME,
            "active": LASER_ACTIVE_TIME,
            "sound_volume": LASER_SOUND_VOLUME,
        })
        self.laser_count += 1

    def _spawn_double_laser(self, fast=False):
        """세 높이 중 서로 다른 두 곳에 레이저를 동시에 발사한다."""
        chosen = self._choose_laser_heights(2)
        warn = LASER_FAST_WARN_TIME if fast else LASER_WARN_TIME
        active = LASER_FAST_ACTIVE_TIME if fast else LASER_ACTIVE_TIME
        for index, y in enumerate(chosen):
            self.lasers.append({
                "t": 0.0, "y": y, "hit": False,
                "warn": warn, "active": active,
                # 동시 발사도 소리는 한 번만 낸다.
                "sound_volume": LASER_SOUND_VOLUME if index == 0 else 0.0,
            })
        if fast:
            self.laser_fast_rounds += 1
        else:
            self.laser_double_rounds += 1

    def _laser_spawn_phase(self):
        """지금 발사할 단계와 그 간격을 돌려준다."""
        if self.laser_count < LASER_COUNT:
            return "single", LASER_INTERVAL
        if self.laser_double_rounds < LASER_DOUBLE_ROUNDS:
            return "double", LASER_INTERVAL
        if self.laser_fast_rounds < LASER_FAST_DOUBLE_ROUNDS:
            # 첫 빠른 발사만 마지막 일반 동시 발사 후 3초 뒤에 나오고,
            # 그다음부터는 1.5초 간격으로 연달아 발사한다.
            interval = (LASER_FIRST_FAST_INTERVAL
                        if self.laser_fast_rounds == 0
                        else LASER_FAST_INTERVAL)
            return "fast", interval
        return "idle", LASER_FAST_INTERVAL

    def _update_lasers(self, dt, spawn=True):
        """기존 레이저를 갱신하고, spawn=True 이면 새 발사도 예약한다.

        QTE에서는 이미 세 높이 레이저를 만들어 두었으므로 spawn=False 로 부른다.
        """
        if spawn:
            phase, interval = self._laser_spawn_phase()
            self.laser_spawn_timer += dt
            if self.laser_spawn_timer >= interval:
                self.laser_spawn_timer -= interval
                if phase == "single":
                    self._spawn_laser()
                elif phase == "double":
                    self._spawn_double_laser()
                elif phase == "fast":
                    self._spawn_double_laser(fast=True)

        girl = self.game.girl
        alive = []
        for laser in self.lasers:
            warn = laser.get("warn", LASER_WARN_TIME)
            active = laser.get("active", LASER_ACTIVE_TIME)

            # 최종 결전 레이저는 발사 1초 전까지 캐릭터를 실시간으로 추적하고,
            # 그 뒤에는 상단 시작점과 도착점을 모두 고정한다.
            if laser.get("tracking"):
                lock_before = laser.get("lock_before",
                                        FINAL_LASER_LOCK_BEFORE)
                if not laser.get("locked") \
                        and laser["t"] < warn - lock_before:
                    x = girl.focus_x()
                    if laser.get("vertical"):
                        # 수직 레이저는 시작점과 끝점의 x를 함께 추적한다.
                        laser["origin"] = (x, float(SCREEN_HEIGHT))
                        laser["target"] = (x, 0.0)
                        laser["y"] = girl.y
                    elif laser.get("horizontal_tracking"):
                        # 수평 레이저는 화면을 가로지르는 높이만 추적한다.
                        laser["y"] = girl.y
                    else:
                        laser["target"] = (
                            x, girl.y + girl.HITBOX_H * 0.5)
                        laser["y"] = girl.y
                else:
                    laser["locked"] = True

            laser["t"] += dt
            # 경고가 끝나고 실제로 발사되는 순간에만 소리를 낸다.
            if (laser["t"] >= warn
                    and not laser.get("sound_played", False)):
                laser["sound_played"] = True
                volume = laser.get("sound_volume", LASER_SOUND_VOLUME)
                if volume > 0.0:
                    self.game.sfx.play("laser_sound.mp3", volume)
            if laser["t"] >= warn and laser.get("self_damage") \
                    and not laser.get("damage_done", False):
                laser["damage_done"] = True
                self.boss.hp = max(0, self.boss.hp - laser["self_damage"])
                self.game.shake = max(self.game.shake, 8.0)
                if self.boss.hp <= 0 and self.state in FINAL_STATES:
                    # 쓰러질 때 피격음은 begin_final_fall() 에서 한 번만 낸다.
                    self._finish_final_duel()
                    return
                self.game.sfx.play("boss_hurt.mp3", 1.0)
                # 최종 결전 중 HP 60/30 도달: 대사를 예약한다.
                self.schedule_final_hp60_story()
                self.schedule_final_hp30_story()

            end = warn + active
            if laser["t"] >= end:
                continue
            alive.append(laser)
            if laser["t"] < warn or laser["hit"]:
                continue
            # 대각선 추적 레이저는 선분과의 거리로, 수평 레이저는 높이로 판정한다.
            if laser.get("horizontal_tracking"):
                hits = abs(girl.y - laser["y"]) <= LASER_HIT_HEIGHT
            elif laser.get("tracking"):
                hits = self._laser_hits_girl(laser)
            else:
                hits = abs(girl.y - laser["y"]) <= LASER_HIT_HEIGHT
            if hits:
                if girl.take_hit(laser["y"]):
                    # QTE 실패(시간 초과) 발사는 피격 모션 후 즉사한다.
                    if self.qte_lethal and self.state == "qte_fire":
                        self.qte_kill_delay = girl.HIT_TIME
                    laser["hit"] = True
                    self.game.shake = max(self.game.shake, 6.0)
        self.lasers = alive

    def _state_phase2_skill2(self, dt):
        """Skill2 애니메이션을 계속 반복한다. 카메라는 보스에 고정된다."""
        self.boss.float_offset = PHASE2_FLOAT_HEIGHT
        self.game.camera_follow = "boss"
        self._update_lasers(dt)
        # 캐릭터가 보스가 비친 화면 밖으로 나가지 못하게 가둔다.
        girl = self.game.girl
        left = self.game.camera + SCREEN_MARGIN
        right = self.game.camera + SCREEN_WIDTH - SCREEN_MARGIN
        girl.x = max(left, min(right, girl.x))
        if self.boss.attack_t is None:
            self._clear_attack()
            self.boss.play_attack("skill2")

        # 빠른 동시 발사 5회가 모두 끝나면 쓰러짐 연출로 넘어간다.
        if (self.laser_count >= LASER_COUNT
                and self.laser_double_rounds >= LASER_DOUBLE_ROUNDS
                and self.laser_fast_rounds >= LASER_FAST_DOUBLE_ROUNDS
                and not self.lasers):
            self._begin_collapse()

    def _begin_collapse(self):
        """바닥으로 내려와 쓰러지는 연출을 시작한다."""
        self._clear_attack()
        self.boss.walking = False
        self.lasers = []
        self.qte_lethal = False
        self.qte_kill_delay = 0.0
        self._enter("phase2_collapse")

    def _state_phase2_collapse(self, dt):
        """공중에서 땅으로 내려온 뒤 쓰러진다. 클리어는 되지 않는다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        t = min(1.0, self.time / PHASE2_COLLAPSE_TIME)
        boss.float_offset = PHASE2_FLOAT_HEIGHT * (1.0 - t)
        boss.walking = False
        if t < 1.0:
            return
        boss.float_offset = 0.0
        # 쓰러진 동안에는 부유 무적을 해제해 공격할 수 있게 한다.
        boss.hovering = False
        boss.stunned = True
        boss.stun_sheet = "retire2"
        boss.anim_time = 0.0
        self.game.shake = max(self.game.shake, 14.0)
        self.game.sfx.play("boss_hurt.mp3", 1.0)
        self._enter("phase2_down")

    def _state_phase2_down(self, dt):
        """PHASE2_DOWN_TIME 동안 쓰러져 있다가 다시 일어선다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        if (self.final_story_pending and not self.final_story_shown
                and self.time >= PHASE2_FINAL_STORY_DELAY):
            self.final_story_shown = True
            notify = getattr(self.game, "begin_final_story", None)
            if notify is not None:
                notify()
        if self.time < PHASE2_DOWN_TIME:
            return
        self._finish_phase2_down()

    def _finish_phase2_down(self):
        """쓰러진 상태를 끝내고 Boss_Rising 으로 다시 일어난다."""
        boss = self.boss
        boss.stunned = False
        boss.stun_sheet = None
        boss.anim_time = 0.0
        boss.rise_time = 0.0
        self._enter("phase2_rise_again")

    def _state_phase2_rise_again(self, dt):
        """일어나는 모션이 끝나면 Skill1으로 다시 떠오른다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        boss.phase_state = 2
        if self.time >= PHASE2_ANIM_TIME:
            self._begin_phase2_skills()

    # ------------------------------------------------------------------
    # 3페이즈 탄막: 최종 대사 종료 → 중앙으로 부상 → 40초 탄막 → 붕괴
    # ------------------------------------------------------------------
    def _begin_phase3(self, hp=None):
        """보스를 맵 중앙으로 띄우고 탄막을 준비한다."""
        boss = self.boss
        self._clear_attack()
        self.lasers = []
        self.deadshot = None
        self.rock = None
        # 3페이즈로 넘어가면 캐릭터 체력을 전부 회복한다.
        self.game.girl.hp = self.game.girl.MAX_HP
        self._reset_phase3_barrage()
        self.phase3_from_x = boss.x
        self.game.boss_phase_checkpoint = "phase3"
        self.gimmick_done = True
        self.qte_done = True
        self.phase3_gimmick_started = False
        self.phase3_gimmick_revive_delay = 0.0
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL
        self.final_story_pending = False

        boss.alive = True
        boss.hp = 33 if hp is None else int(hp)
        boss.stunned = False
        boss.stun_sheet = None
        boss.hp_locked = False
        boss.finishable = False
        boss.hovering = True  # 부유 중에는 무적
        boss.walking = False
        boss.phase_state = 3
        boss.anim_time = 0.0
        boss.rise_time = 0.0  # Boss_Rising 으로 떠오른다
        boss.float_offset = 0.0
        boss.facing = -1
        # 기존 보스 행동 경계는 오른쪽 구역이라 중앙 이동을 막는다.
        boss.left = 0.0
        boss.right = float(self.game.world.world_w)

        # 무적 판정은 보스에게만 적용된다(hovering). 캐릭터는 에너지 볼을 피해야 한다.
        self.game.bullets.clear()
        self.game.camera_follow = "boss"
        # 쓰러졌던 보스가 일어나 공중으로 올라가는 동안에는 조작을 막는다.
        self.game.girl.set_input_lock(True)
        self._enter("phase3_rise")

    def _clamp_girl_to_screen(self):
        """탄막 중 캐릭터가 보스가 비친 화면 밖으로 나가지 못하게 한다."""
        girl = self.game.girl
        left = self.game.camera + SCREEN_MARGIN
        right = self.game.camera + SCREEN_WIDTH - SCREEN_MARGIN
        girl.x = max(left, min(right, girl.x))

    def _spawn_energy(self, angle, speed, phase=0.0, origin=None):
        boss = self.boss
        sx, sy = origin if origin is not None else (
            boss.x, boss.y + boss.float_offset + 100.0)
        self.energy_balls.append(EnergyBall(
            sx + math.cos(angle) * 24.0,
            sy + math.sin(angle) * 24.0,
            math.cos(angle) * speed,
            math.sin(angle) * speed,
            phase))

    def _spawn_phase3_orbits(self):
        """보스 근처 6개와 화면 끝을 도는 3개의 궤도 볼을 생성한다."""
        boss = self.boss
        cx = boss.x
        cy = boss.y + boss.float_offset + 90.0  # 보스 몸중앙 근처
        groups = (
            (ENERGY_ORBIT_NEAR_COUNT, ENERGY_ORBIT_NEAR_RX,
             ENERGY_ORBIT_NEAR_RY, ENERGY_ORBIT_NEAR_SPEED),
            (ENERGY_ORBIT_FAR_COUNT, ENERGY_ORBIT_FAR_RX,
             ENERGY_ORBIT_FAR_RY, ENERGY_ORBIT_FAR_SPEED),
        )
        for count, rx, ry, omega in groups:
            for i in range(count):
                phase = math.tau * i / count
                self.energy_balls.append(EnergyBall(
                    cx + math.cos(phase) * rx,
                    cy + math.sin(phase) * ry,
                    0.0, 0.0, phase=0.0, life=ENERGY_ORBIT_LIFE,
                    orbit={"cx": cx, "cy": cy, "rx": rx, "ry": ry,
                           "omega": omega, "phase": phase}))

    def _spawn_phase3_missile(self):
        """대사 후 탄막에서 화면 안의 무작위 지점으로 미사일을 떨어뜨린다."""
        field = self.game.bombs
        x = field._random_x(self.game.camera)
        if x is None:
            x = random.uniform(self.game.camera + SCREEN_MARGIN,
                               self.game.camera + SCREEN_WIDTH - SCREEN_MARGIN)
        missile = Bomb(x, field.ground_y, field.sky_y, image_kind="missile")
        missile.boss_pattern = True  # 일반 폭탄 피격 처리를 건너뛴다.
        missile.missile = True
        field.bombs.append(missile)
        self.game.sfx.play("bomb_sound.mp3", 0.35)

    def _update_energy_balls(self, dt):
        """에너지 볼을 이동시키고 캐릭터와 피격 판정을 한다."""
        girl = self.game.girl
        gx, gy, gw, gh = girl.rect()
        r = ENERGY_BALL_HIT_RADIUS
        for ball in self.energy_balls:
            ball.update(dt)
            if not ball.alive:
                continue
            if (ball.x + r > gx and ball.x - r < gx + gw
                    and ball.y + r > gy and ball.y - r < gy + gh):
                # 궤도 볼은 맞아도 사라지지 않고 계속 돈다(무적 시간으로 재피격 방지).
                if ball.orbit is None:
                    ball.alive = False
                # 기존 피격 게이트(take_hit)를 그대로 사용해 무적/대쉬 판정을 유지한다.
                if girl.take_hit(ball.x):
                    self.game.sfx.play("female_deathsound.mp3")
                    self.game.shake = max(self.game.shake, 9.0)
        cam = self.game.camera
        self.energy_balls = [
            ball for ball in self.energy_balls
            if ball.alive
            and (ball.orbit is not None
                 or (cam - 160.0 <= ball.x <= cam + SCREEN_WIDTH + 160.0
                     and -160.0 <= ball.y <= SCREEN_HEIGHT + 160.0))
        ]

    def _reset_phase3_barrage(self):
        """다음 탄막 라운드를 위해 발사 상태를 처음으로 되돌린다."""
        self.energy_balls = []
        self.energy_timers = {"spiral": 0.0, "ring": 0.0}
        self.energy_angle = 0.0
        self.orbit_spawned = False
        self.phase3_missile_timer = PHASE3_MISSILE_INTERVAL

    def _state_phase3_rise(self, dt):
        """먼저 제자리에서 Rising 애니메이션으로 공중까지 떠오른다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        t = min(1.0, boss.rise_time / PHASE3_RISE_TIME)
        eased = t * t * (3.0 - 2.0 * t)
        boss.x = self.phase3_from_x  # 상승하는 동안에는 가로로 움직이지 않는다.
        boss.float_offset = PHASE3_FLOAT_HEIGHT * eased
        boss.walking = False
        if t < 1.0:
            return
        boss.float_offset = PHASE3_FLOAT_HEIGHT
        self._enter("phase3_move")

    def _state_phase3_move(self, dt):
        """떠오른 뒤 맵 중앙까지 가로로 이동한다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        t = min(1.0, self.time / PHASE3_MOVE_TIME)
        eased = t * t * (3.0 - 2.0 * t)
        boss.x = self.phase3_from_x + (PHASE3_CENTER_X - self.phase3_from_x) * eased
        boss.float_offset = PHASE3_FLOAT_HEIGHT
        boss.walking = False
        if t < 1.0:
            return
        boss.x = PHASE3_CENTER_X
        self._clear_attack()
        self.game.sfx.play("skill_sound.mp3", 0.7)
        self.game.girl.set_input_lock(False)
        self._enter("phase3_barrage")

    def _state_phase3_barrage(self, dt):
        """40초 동안 근접/원거리 궤도 볼과 회전 나선, 링을 섞어 쏜다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        boss.float_offset = PHASE3_FLOAT_HEIGHT
        boss.x = PHASE3_CENTER_X
        boss.walking = False
        if boss.attack_t is None:
            self._clear_attack()
            boss.play_attack("skill2")

        if not self.orbit_spawned:
            self._spawn_phase3_orbits()
            self.orbit_spawned = True
        self._update_energy_balls(dt)
        timers = self.energy_timers

        # 대사를 끝낸 뒤에만 5초 간격으로 미사일이 무작위 지점에 떨어진다.
        if self.phase3_gimmick_started:
            self.phase3_missile_timer -= dt
            if self.phase3_missile_timer <= 0.0:
                self.phase3_missile_timer += PHASE3_MISSILE_INTERVAL
                self._spawn_phase3_missile()

        # 천천히 회전하는 3방 나선. 발사 간격이 넓어 틈으로 피할 수 있다.
        timers["spiral"] += dt
        while timers["spiral"] >= ENERGY_SPIRAL_INTERVAL:
            timers["spiral"] -= ENERGY_SPIRAL_INTERVAL
            self.energy_angle += math.radians(ENERGY_SPIRAL_TURN)
            for i in range(ENERGY_SPIRAL_COUNT):
                angle = self.energy_angle + math.tau * i / ENERGY_SPIRAL_COUNT
                self._spawn_energy(angle, ENERGY_SPIRAL_SPEED)

        # 4.5초마다 6방 링
        timers["ring"] += dt
        while timers["ring"] >= ENERGY_RING_INTERVAL:
            timers["ring"] -= ENERGY_RING_INTERVAL
            offset = self.energy_angle * 0.5
            for i in range(ENERGY_RING_COUNT):
                angle = offset + math.tau * i / ENERGY_RING_COUNT
                self._spawn_energy(angle, ENERGY_RING_SPEED, phase=0.08 * i)

        if self.time >= PHASE3_BARRAGE_TIME:
            self._begin_phase3_collapse()

    def _begin_phase3_collapse(self):
        """탄막을 멈추고 바닥으로 내려와 쓰러진다."""
        self._clear_attack()
        self.boss.walking = False
        self.energy_balls = []
        # 대사 후 미사일 탄막이 끝났으면, 이 쓰러짐에서 한 대로 마무리된다.
        self.boss.finishable = self.phase3_gimmick_started
        self._enter("phase3_collapse")

    def _state_phase3_collapse(self, dt):
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        t = min(1.0, self.time / PHASE3_COLLAPSE_TIME)
        boss.float_offset = PHASE3_FLOAT_HEIGHT * (1.0 - t)
        boss.walking = False
        if t < 1.0:
            return
        boss.float_offset = 0.0
        boss.hovering = False  # 쓰러지면서 무적 해제
        boss.stunned = True
        boss.stun_sheet = "retire2"
        boss.anim_time = 0.0
        self.game.shake = max(self.game.shake, 16.0)
        self.game.sfx.play("boss_hurt.mp3", 1.0)
        self._enter("phase3_down")

    def _state_phase3_down(self, dt):
        """6초 동안 쓰러져 있다. 이 틈에 플레이어가 공격해 마무리할 수 있다."""
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        self.boss.walking = False
        if self.phase3_gimmick_revive_delay > 0.0:
            # 최종 대사가 끝나면 남은 쓰러짐 시간 대신 1초 뒤에 일어난다.
            self.phase3_gimmick_revive_delay = max(
                0.0, self.phase3_gimmick_revive_delay - dt)
            if self.phase3_gimmick_revive_delay == 0.0:
                self._begin_phase3_revive()
            return
        if self.time >= PHASE3_DOWN_TIME:
            self._begin_phase3_revive()

    def _begin_phase3_revive(self):
        """쓰러진 보스가 다시 일어나 탄막을 반복할 준비를 한다."""
        boss = self.boss
        boss.alive = True
        boss.stunned = False
        boss.stun_sheet = None
        boss.hp_locked = False
        boss.finishable = False
        boss.hovering = True
        boss.anim_time = 0.0
        boss.rise_time = 0.0
        boss.hit_time = 0.0
        boss.float_offset = 0.0
        boss.x = PHASE3_CENTER_X
        boss.walking = False
        boss.phase_state = 3
        self._clear_attack()
        self.game.camera_follow = "boss"
        self.game.girl.set_input_lock(True)
        self._enter("phase3_revive_stand")

    def _state_phase3_revive_stand(self, dt):
        """먼저 제자리에서 Rising 모션으로 일어선다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        boss.x = PHASE3_CENTER_X
        boss.float_offset = 0.0
        boss.walking = False
        if boss.rise_time < RISING_TIME:
            return
        boss.play_attack("skill1")
        self._enter("phase3_revive_float")

    def _state_phase3_revive_float(self, dt):
        """일어난 뒤 Skill1로 다시 떠오르고 탄막을 반복한다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        boss.x = PHASE3_CENTER_X
        t = min(1.0, self.time / SKILL1_DURATION)
        eased = t * t * (3.0 - 2.0 * t)
        boss.float_offset = PHASE3_FLOAT_HEIGHT * eased
        boss.walking = False
        if t < 1.0:
            return
        boss.float_offset = PHASE3_FLOAT_HEIGHT
        self._clear_attack()
        self._reset_phase3_barrage()
        self.game.sfx.play("skill_sound.mp3", 0.7)
        self.game.girl.set_input_lock(False)
        self._enter("phase3_barrage")

    # ------------------------------------------------------------------
    # 최종 대사 후 결전: HP 100 → 중앙 상승 → 캐릭터 추적 레이저
    # ------------------------------------------------------------------
    def _state_final_rise(self, dt):
        """쓰러졌던 보스가 제자리에서 떠오른다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        t = min(1.0, boss.rise_time / PHASE3_RISE_TIME)
        eased = t * t * (3.0 - 2.0 * t)
        boss.x = self.final_from_x
        boss.float_offset = FINAL_FLOAT_HEIGHT * eased
        boss.walking = False
        if t < 1.0:
            return
        boss.float_offset = FINAL_FLOAT_HEIGHT
        self._clear_attack()
        boss.play_attack("skill1")
        self._enter("final_move")

    def _state_final_move(self, dt):
        """떠오른 뒤 맵 중앙으로 이동한다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        t = min(1.0, self.time / PHASE3_MOVE_TIME)
        eased = t * t * (3.0 - 2.0 * t)
        boss.x = self.final_from_x + (PHASE3_CENTER_X - self.final_from_x) * eased
        boss.float_offset = FINAL_FLOAT_HEIGHT
        boss.walking = False
        if t < 1.0:
            return
        boss.x = PHASE3_CENTER_X
        self._clear_attack()
        boss.play_attack("skill2")
        self.game.sfx.play("skill_sound.mp3", 0.7)
        self.game.girl.set_input_lock(False)
        self._enter("final_lasers")

    def _spawn_tracking_laser(self, play_sound=True, avoid_x=None):
        """상단 가장자리의 무작위 지점에서 캐릭터를 향하는 레이저를 예고한다."""
        girl = self.game.girl
        target = (girl.focus_x(), girl.y + girl.HITBOX_H * 0.5)
        left = self.game.camera + SCREEN_MARGIN
        right = self.game.camera + SCREEN_WIDTH - SCREEN_MARGIN
        origin_x = random.uniform(left, right)
        if avoid_x is not None and abs(origin_x - avoid_x) < SCREEN_WIDTH * 0.3:
            # 두 발이 거의 같은 자리에서 나오지 않도록 반대쪽으로 밀어준다.
            if avoid_x <= (left + right) * 0.5:
                origin_x = min(right, avoid_x + SCREEN_WIDTH * 0.4)
            else:
                origin_x = max(left, avoid_x - SCREEN_WIDTH * 0.4)
        self.lasers.append({
            "t": 0.0,
            "y": girl.y,
            "hit": False,
            "warn": FINAL_LASER_WARN_TIME,
            "active": FINAL_LASER_ACTIVE_TIME,
            "tracking": True,
            "self_damage": FINAL_LASER_SELF_DAMAGE,
            "damage_done": False,
            "origin": (origin_x, float(SCREEN_HEIGHT)),
            "target": target,
            "locked": False,
            # 동시 발사일 때는 한 발만 소리를 낸다.
            "sound_volume": (LASER_SOUND_VOLUME if play_sound else 0.0),
        })
        self.final_laser_shots += 1

    def _tracked_laser_end(self, laser):
        """시작점에서 목표 방향으로 화면 길이만큼 떨어진 끝점을 돌려준다."""
        if laser.get("vertical"):
            return (laser["origin"][0], 0.0)
        ox, oy = laser["origin"]
        tx, ty = laser["target"]
        dx, dy = tx - ox, ty - oy
        length = math.hypot(dx, dy)
        if length <= 0.0:
            return (ox + SCREEN_WIDTH, oy)
        return (ox + dx / length * SCREEN_WIDTH,
                oy + dy / length * SCREEN_WIDTH)

    def _laser_hits_girl(self, laser):
        """고정 길이 대각선 레이저의 선분과 캐릭터 중심 사이 거리로 판정한다."""
        girl = self.game.girl
        px = girl.focus_x()
        py = girl.y + girl.HITBOX_H * 0.5
        ox, oy = laser["origin"]
        ex, ey = self._tracked_laser_end(laser)
        dx, dy = ex - ox, ey - oy
        length_sq = dx * dx + dy * dy
        if length_sq <= 0.0:
            return math.hypot(px - ox, py - oy) <= FINAL_LASER_HIT_RADIUS
        ratio = ((px - ox) * dx + (py - oy) * dy) / length_sq
        ratio = max(0.0, min(1.0, ratio))
        cx = ox + dx * ratio
        cy = oy + dy * ratio
        return math.hypot(px - cx, py - cy) <= FINAL_LASER_HIT_RADIUS

    def _spawn_final_aimed_energy(self):
        """최종 결전에서 캐릭터를 향해 에너지 볼 3개를 부채꼴로 발사한다."""
        boss = self.boss
        girl = self.game.girl
        sx = boss.x
        sy = boss.y + boss.float_offset + boss.height * 0.5
        tx = girl.focus_x()
        ty = girl.y + girl.HITBOX_H * 0.5
        base = math.atan2(ty - sy, tx - sx)
        for i in range(FINAL_ENERGY_COUNT):
            offset = (i - (FINAL_ENERGY_COUNT - 1) * 0.5) * FINAL_ENERGY_SPREAD
            self._spawn_energy(base + offset, FINAL_ENERGY_SPEED,
                               phase=0.08 * i, origin=(sx, sy))

    def _spawn_vertical_laser(self):
        """HP 30 이후 캐릭터 x를 추적하는 수직 레이저를 예고한다."""
        if not self.final_horizontal_lasers:
            # 첫 수직 레이저가 나온 뒤 2.5초마다 수평 레이저를 쏜다.
            self.final_horizontal_lasers = True
            self.final_horizontal_laser_timer = FINAL_HORIZONTAL_LASER_INTERVAL
        girl = self.game.girl
        x = girl.focus_x()
        self.lasers.append({
            "t": 0.0,
            "y": girl.y,
            "hit": False,
            "warn": FINAL_VERTICAL_LASER_WARN_TIME,
            "active": FINAL_VERTICAL_LASER_ACTIVE_TIME,
            "tracking": True,
            "vertical": True,
            "self_damage": 0,  # 보스 HP를 깎지 않고 캐릭터만 위협한다.
            "damage_done": True,
            "origin": (x, float(SCREEN_HEIGHT)),
            "target": (x, 0.0),
            "lock_before": FINAL_VERTICAL_LASER_LOCK_BEFORE,
            "locked": False,
            "sound_volume": LASER_SOUND_VOLUME,
        })

    def _spawn_horizontal_laser(self):
        """첫 수직 레이저 이후 캐릭터 높이를 추적하는 수평 레이저를 예고한다."""
        girl = self.game.girl
        self.lasers.append({
            "t": 0.0,
            "y": girl.y,
            "hit": False,
            "warn": FINAL_HORIZONTAL_LASER_WARN_TIME,
            "active": FINAL_HORIZONTAL_LASER_ACTIVE_TIME,
            "tracking": True,
            "horizontal_tracking": True,
            "self_damage": 0,  # 보스 HP는 기존 대각선 레이저만 깎는다.
            "damage_done": True,
            "lock_before": FINAL_HORIZONTAL_LASER_LOCK_BEFORE,
            "locked": False,
            "sound_volume": LASER_SOUND_VOLUME,
        })

    def _update_final_gimmicks(self, dt):
        """최종 결전 내내 미사일/수류탄/조준 에너지 볼을 주기적으로 생성한다."""
        if self.state not in FINAL_STATES or self.game.state != "play":
            return
        self._update_energy_balls(dt)

        self.final_missile_timer -= dt
        while self.final_missile_timer <= 0.0:
            self.final_missile_timer += FINAL_MISSILE_INTERVAL
            self._spawn_phase3_missile()

        self.final_grenade_timer -= dt
        while self.final_grenade_timer <= 0.0:
            self.final_grenade_timer += FINAL_GRENADE_INTERVAL
            self.volley_shaken = False
            self._throw(VOLLEY_BOMBS)

        self.final_energy_timer -= dt
        while self.final_energy_timer <= 0.0:
            self.final_energy_timer += FINAL_ENERGY_INTERVAL
            self._spawn_final_aimed_energy()

        if self.final_vertical_lasers:
            self.final_vertical_laser_timer -= dt
            while self.final_vertical_laser_timer <= 0.0:
                self.final_vertical_laser_timer += FINAL_VERTICAL_LASER_INTERVAL
                self._spawn_vertical_laser()

        if self.final_horizontal_lasers:
            self.final_horizontal_laser_timer -= dt
            while self.final_horizontal_laser_timer <= 0.0:
                self.final_horizontal_laser_timer += \
                    FINAL_HORIZONTAL_LASER_INTERVAL
                self._spawn_horizontal_laser()

    def _state_final_lasers(self, dt):
        """추적 레이저로 스스로 HP를 소모한다. HP 60 대사 이후에는 두 발씩 쏜다."""
        boss = self.boss
        self.game.camera_follow = "boss"
        self._clamp_girl_to_screen()
        boss.float_offset = FINAL_FLOAT_HEIGHT
        boss.x = PHASE3_CENTER_X
        boss.walking = False
        if boss.attack_t is None:
            self._clear_attack()
            boss.play_attack("skill2")

        self.final_laser_timer -= dt
        if self.final_laser_timer <= 1e-9:
            self.final_laser_timer += FINAL_LASER_INTERVAL
            if self.final_double_lasers:
                # HP 60 대사 이후에는 같은 순간에 두 발을 발사한다.
                self._spawn_tracking_laser()
                first_x = self.lasers[-1]["origin"][0]
                self._spawn_tracking_laser(play_sound=False, avoid_x=first_x)
                # 두 발이 동시에 발사되어도 자해 총량은 5로 유지한다.
                self.lasers[-1]["self_damage"] = 0
            else:
                self._spawn_tracking_laser()

        self._update_lasers(dt, spawn=False)

    def _finish_final_duel(self):
        """추적 레이저가 HP를 0으로 만들면 낙하 클로즈업 연출을 시작한다."""
        boss = self.boss
        boss.hp = 0
        boss.alive = False
        boss.hp_locked = False
        boss.hovering = False
        # 높이를 유지한 채 main.py 의 슬로모션 낙하 연출로 내려간다.
        boss.death_time = 0.0
        boss.stunned = False
        boss.stun_sheet = None
        boss.anim_time = 0.0
        boss.walking = False
        self._clear_attack()
        self._enter("final_fall")
        self.lasers = []
        self.energy_balls = []
        self.game.bullets.clear()
        self.game.girl.set_input_lock(True)
        self.game.camera_follow = "boss"
        notify = getattr(self.game, "begin_final_fall", None)
        if notify is not None:
            notify()

    # ------------------------------------------------------------------
    # HP 34 미만 QTE (상자 1층 이동 → 경고 → 순서 입력 → 점프 → 전면 레이저)
    # ------------------------------------------------------------------
    def _begin_qte(self):
        """보스를 띄우고 캐릭터를 상자 1층으로 옮긴 뒤 QTE를 시작한다."""
        # 2페이즈에서 3페이즈로 넘어가는 QTE도 체력을 전부 회복한 뒤 시작한다.
        self.game.girl.hp = self.game.girl.MAX_HP
        self.qte_done = True
        self.final_story_pending = False
        self.final_story_shown = False
        girl = self.game.girl
        self.qte_place_from = (girl.x, girl.y)
        self.qte_place_phase = "run"
        self.qte_keys = random.sample(QTE_KEY_POOL, 3)
        self.qte_typed = 0
        self.qte_feedback = None
        self.qte_feedback_time = 0.0
        self.qte_success = False
        self.qte_lethal = False
        self.qte_kill_delay = 0.0
        self.qte_hold_girl = False
        heights = self._laser_heights()
        self.qte_safe_y = max(heights) + LASER_HIT_HEIGHT + QTE_SAFE_MARGIN
        self.qte_offscreen_y = QTE_OFFSCREEN_Y
        self.lasers = [
            {"t": 0.0, "y": y, "hit": False,
             "warn": QTE_WARN_TIME, "active": QTE_LASER_TIME,
             # 세 발이 동시에 발사되어도 소리는 한 번만 낸다.
             "sound_volume": LASER_SOUND_VOLUME if index == 0 else 0.0}
            for index, y in enumerate(heights)
        ]
        boss = self.boss
        boss.stunned = False
        boss.stun_sheet = None
        boss.hovering = True  # 떠 있는 동안 무적
        # 먼저 Rising 으로 일어서고, 그 다음 Skill1 으로 떠오른다.
        boss.float_offset = 0.0
        boss.rise_time = 0.0
        boss.hit_time = 0.0  # 피격 모션보다 일어나는 모션을 먼저 보여준다.
        boss.facing = -1
        boss.walking = False
        self.game.camera_follow = "boss"
        self._clear_attack()
        self.game.shake = max(self.game.shake, 10.0)
        self.game.sfx.play("skill_sound.mp3", 0.7)
        # 보스가 일어나고 떠오르는 동안에는 플레이어 조작을 막는다.
        self.game.girl.set_input_lock(True)
        self._enter("qte_stand")

    def _state_qte_stand(self, dt):
        """HP 33 도달: 제자리에서 Rising 애니메이션으로 먼저 일어선다."""
        self.game.camera_follow = "boss"
        boss = self.boss
        boss.walking = False
        boss.float_offset = 0.0  # 일어나는 동안에는 떠오르지 않는다.
        if boss.rise_time < RISING_TIME:
            return
        boss.play_attack("skill1")
        self._enter("qte_float")

    def _state_qte_float(self, dt):
        """일어선 뒤 Skill1 모션으로 공중까지 떠오른다."""
        self.game.camera_follow = "boss"
        boss = self.boss
        boss.walking = False
        t = min(1.0, self.time / SKILL1_DURATION)
        eased = t * t * (3.0 - 2.0 * t)
        boss.float_offset = PHASE2_FLOAT_HEIGHT * eased
        if t < 1.0:
            return
        boss.float_offset = PHASE2_FLOAT_HEIGHT
        self._clear_attack()
        self._enter("qte_place")

    def _qte_box_surface(self):
        """상자 1층 윗면 가운데의 (x, y)를 돌려준다."""
        for kind, prop, cx in self.game.world.furniture:
            if kind == "high":
                left, width, top = prop.level_surface(1)
                return cx + left + width * 0.5, top
        # 상자가 없으면 현재 지면을 사용한다.
        return self.game.girl.x, self.ground_y

    def _state_qte_place(self, dt):
        """확대 전에 상자까지 달려간 뒤 점프해서 1층 위로 올라간다."""
        self.game.camera_follow = "boss"
        girl = self.game.girl
        tx, ty = self._qte_box_surface()

        if self.qte_place_phase == "run":
            # 지면을 달려 상자 아래까지 이동한다. Girl.update()가 먼저 한 번
            # 움직이므로 경과 시간으로 위치를 직접 정해 속도를 정확히 맞춘다.
            fx = self.qte_place_from[0] if self.qte_place_from else girl.x
            run_time = abs(tx - fx) / QTE_RUN_SPEED
            progress = min(1.0, self.time / run_time) if run_time > 0.0 else 1.0
            girl.x = fx + (tx - fx) * progress
            girl.vx = QTE_RUN_SPEED if tx >= fx else -QTE_RUN_SPEED
            girl.facing = 1 if tx >= fx else -1
            girl.y = self.ground_y
            girl.prev_y = girl.y
            girl.vy = 0.0
            girl.on_ground = True
            girl.floor = None
            if progress >= 1.0 or self.time > QTE_PLACE_TIMEOUT * 0.6:
                # 상자 앞에서 멈춰 서서 점프한다.
                girl.x = tx
                girl.vx = 0.0
                girl.bounce(girl.JUMP_V)
                self.game.sfx.play("jump_sound.mp3", 0.7)
                self.qte_place_phase = "jump"
            return

        # 점프 중에는 물리(중력/착지)가 그대로 동작한다.
        girl.vx = 0.0
        girl.x = tx
        if girl.on_ground and abs(girl.y - ty) <= 1.0:
            girl.facing = 1  # 오른쪽
            # 강제 이동이 끝나면 조작을 돌려준다.
            girl.set_input_lock(False)
            self._enter("qte_warn")
        elif self.time > QTE_PLACE_TIMEOUT:
            # 혹시 착지하지 못하면 안전하게 상자 위로 내려놓는다.
            girl.x = tx
            girl.y = ty
            girl.prev_y = ty
            girl.vy = 0.0
            girl.on_ground = True
            girl.floor = None
            girl.facing = 1
            girl.set_input_lock(False)
            self._enter("qte_warn")

    def qte_key(self, key):
        """QTE 중 Q/W/E/R 입력을 받는다. 처리했으면 True 를 돌려준다."""
        if self.state != "qte_input":
            return False
        if key == self.qte_keys[self.qte_typed]:
            self.qte_typed += 1
            self.game.sfx.play("checkpoint_sound.mp3", 0.6)
            if self.qte_typed >= len(self.qte_keys):
                self._qte_success()
            else:
                # 한 글자 맞출 때마다 초록 파티클을 살짝 뿌린다.
                self.qte_feedback = "good"
                self.qte_feedback_time = 0.18
                girl = self.game.girl
                self.game.burst(girl.x, girl.y + 90, (120, 255, 150),
                                count=8, speed=180, life=0.35, radius=3,
                                gravity=300.0)
        else:
            # 틀린 키는 진행을 초기화하지만 제한 시간 안이라면 다시 시도할 수 있다.
            self.qte_typed = 0
            self.qte_feedback = "bad"
            self.qte_feedback_time = 0.35
            self.game.shake = max(self.game.shake, 5.0)
            girl = self.game.girl
            self.game.burst(girl.x, girl.y + 90, (255, 90, 90),
                            count=14, speed=260, life=0.4, radius=4,
                            gravity=800.0)
            self.game.sfx.play("bomb_sound.mp3", 0.35)
        return True

    def _hold_qte_warnings(self, dt):
        """발사 직전까지 경고 사각형만 깜빡인다."""
        cap = QTE_WARN_TIME - 0.02
        for laser in self.lasers:
            laser["t"] = min(cap, laser["t"] + dt)

    def _qte_success(self):
        """순서대로 입력하면 캐릭터가 화면 위로 완전히 사라질 만큼 점프한다."""
        self.qte_success = True
        girl = self.game.girl
        rise = max(1.0, self.qte_offscreen_y - girl.y + QTE_JUMP_MARGIN)
        girl.bounce(math.sqrt(2.0 * girl.GRAVITY * rise))
        girl.vx = 0.0
        girl.floor = None
        self.qte_hold_girl = True
        self.qte_feedback = "success"
        self.qte_feedback_time = 0.7
        self.game.shake = max(self.game.shake, 9.0)
        self.game.burst(girl.x, girl.y + 80, (255, 240, 180),
                        count=28, speed=380, life=0.7, radius=5,
                        gravity=500.0)
        self.game.sfx.play("jump_sound.mp3", 0.9)
        self.game.sfx.play("skill_sound.mp3", 0.5)
        self._enter("qte_jump")

    def _qte_fire(self):
        """세 높이 레이저를 동시에 발사한다. 실패 발사는 즉사기다."""
        self.qte_lethal = not self.qte_success
        for laser in self.lasers:
            laser["t"] = laser.get("warn", QTE_WARN_TIME)
            laser["hit"] = False
        self._enter("qte_fire")

    def _hold_girl_above_lasers(self):
        """레이저가 끝날 때까지 캐릭터를 화면 위(보이지 않는 곳)에 고정한다."""
        if not self.qte_hold_girl:
            return
        girl = self.game.girl
        if girl.y < self.qte_offscreen_y and girl.vy <= 0.0:
            # 내려오기 시작하면 화면 위에서 멈춰 떠 있다.
            girl.y = self.qte_offscreen_y
            girl.prev_y = girl.y
            girl.vy = 0.0
            girl.on_ground = False
            girl.floor = None

    def _state_qte_warn(self, dt):
        """2초 동안 세 높이에 경고를 띄운다."""
        self.game.camera_follow = "boss"
        self._hold_qte_warnings(dt)
        if self.time >= QTE_WARN_TIME:
            self._enter("qte_input")

    def _state_qte_input(self, dt):
        """3초 동안 Q/W/E/R 중 세 글자를 순서대로 입력받는다."""
        self.game.camera_follow = "boss"
        self._hold_qte_warnings(dt)
        if self.time >= QTE_INPUT_TIME:
            self._qte_fire()  # 시간 초과는 점프 없이 발사

    def _state_qte_jump(self, dt):
        """캐릭터가 화면 위로 사라진 뒤에 발사를 시작한다."""
        self.game.camera_follow = "boss"
        self._hold_qte_warnings(dt)
        if self.game.girl.y >= self.qte_offscreen_y or self.time >= 1.2:
            self._qte_fire()

    def _state_qte_fire(self, dt):
        """캐릭터가 공중에 있는 사이 세 높이 레이저를 발사한다."""
        self.game.camera_follow = "boss"
        self._hold_girl_above_lasers()
        self._update_lasers(dt, spawn=False)
        if not self.lasers:
            self.qte_hold_girl = False
            self._enter("qte_land")

    def _state_qte_land(self, dt):
        """레이저가 끝나면 캐릭터를 착지시키고 보스를 다시 내려놓는다."""
        self.game.camera_follow = "girl"
        girl = self.game.girl
        left = self.game.camera + SCREEN_MARGIN
        right = self.game.camera + SCREEN_WIDTH - SCREEN_MARGIN
        girl.x = max(left, min(right, girl.x))
        if girl.on_ground or self.time >= 2.0:
            self.qte_hold_girl = False
            # 최종 기믹 성공 후 쓰러지면 1초 뒤에 엔딩 대사를 재생한다.
            self.final_story_pending = True
            self.final_story_shown = False
            self._begin_collapse()  # 내려와 쓰러진 뒤 다시 공격 기회를 준다

    # ------------------------------------------------------------------
    # 그리기
    # ------------------------------------------------------------------
    def _tracking_laser_screen_points(self, laser, camera_x, shake_x):
        """추적 레이저의 상단 시작점과 고정 길이 끝점을 화면 좌표로 바꾼다."""
        ox, oy = laser["origin"]
        ex, ey = self._tracked_laser_end(laser)
        return (ox - camera_x + shake_x, oy,
                ex - camera_x + shake_x, ey)

    def _draw_tracking_laser(self, laser, camera_x, shake_x):
        """상단 가장자리에서 화면 가로 길이만큼 이어지는 대각선 레이저를 그린다."""
        global _laser_sheet
        ox, oy, tx, ty = self._tracking_laser_screen_points(
            laser, camera_x, shake_x)
        dx, dy = tx - ox, ty - oy
        length = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length  # 선분에 수직인 방향
        t = laser["t"]
        warn = laser.get("warn", LASER_WARN_TIME)
        active = laser.get("active", LASER_ACTIVE_TIME)

        if t < warn:
            # 얇은 선 여러 겹으로 깜빡이는 대각선 경고를 만든다.
            alpha = 110 if int(t * 8) % 2 == 0 else 55
            steps = 6
            for i in range(-steps, steps + 1):
                offset = i * FINAL_LASER_WARN_THICKNESS / (steps * 2)
                pico2d.draw_line(ox + nx * offset, oy + ny * offset,
                                 tx + nx * offset, ty + ny * offset,
                                 *LASER_WARN_COLOR, alpha)
            pico2d.draw_circle(ox, oy, 7, *LASER_WARN_COLOR, alpha,
                               filled=True)
            return

        active_t = t - warn
        if active_t < 0.0 or active_t >= active:
            return
        if _laser_sheet is None:
            _laser_sheet = pico2d.load_image(LASER_SPRITE_FILE)

        frame = self._laser_frame(active_t, LASER_ACTIVE_TIME / active)
        col, row = frame % LASER_COLS, frame // LASER_COLS
        left = int(round(col * _laser_sheet.w / LASER_COLS))
        right = int(round((col + 1) * _laser_sheet.w / LASER_COLS))
        top = int(round(row * _laser_sheet.h / LASER_ROWS))
        bottom = int(round((row + 1) * _laser_sheet.h / LASER_ROWS))
        cell_w, cell_h = right - left, bottom - top
        right_offset = max(1, LASER_FRAME_RIGHT_OFFSETS[frame])
        draw_width = length * cell_w / right_offset
        scale_x = draw_width / cell_w
        scale_y = LASER_CELL_DRAW_HEIGHT / cell_h

        # 시트의 오른쪽 끝이 상단 시작점에 오도록 회전 방향을 맞춘다.
        angle = math.atan2(oy - ty, ox - tx)
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        local_x = (right_offset - cell_w * 0.5) * scale_x
        local_y = (LASER_FRAME_CENTERS[frame] - cell_h * 0.5) * scale_y
        center_x = ox - (local_x * cos_a - local_y * sin_a)
        center_y = oy - (local_x * sin_a + local_y * cos_a)
        _laser_sheet.clip_composite_draw(
            left, _laser_sheet.h - bottom, cell_w, cell_h, angle, "",
            center_x, center_y, draw_width, LASER_CELL_DRAW_HEIGHT)

    def draw_lasers(self, camera_x, shake_x):
        """레이저는 항상 보스보다 아래 레이어에 그린다."""
        global _laser_sheet
        # 일어나기/상승/배치 연출 중에는 경고를 보여주지 않는다.
        if self.state in ("qte_stand", "qte_float", "qte_place"):
            return
        for laser in self.lasers:
            if laser.get("tracking") and not laser.get("horizontal_tracking"):
                self._draw_tracking_laser(laser, camera_x, shake_x)
                continue
            # 경고와 레이저 그림 모두 같은 시각적 높이에 둔다.
            # 피격 판정은 laser["y"] 그대로 사용한다.
            draw_y = laser["y"] + LASER_DRAW_Y_OFFSET
            t = laser["t"]
            warn = laser.get("warn", LASER_WARN_TIME)
            active = laser.get("active", LASER_ACTIVE_TIME)
            if t < warn:
                # 깜빡이는 빨간 사각형으로 미리 경고한다.
                alpha = 110 if int(t * 8) % 2 == 0 else 55
                pico2d.draw_rectangle(
                    shake_x, draw_y - 22,
                    SCREEN_WIDTH + shake_x, draw_y + 22,
                    *LASER_WARN_COLOR, alpha, filled=True)
                continue

            active_t = t - warn
            if active_t < 0.0 or active_t >= active:
                continue
            if _laser_sheet is None:
                _laser_sheet = pico2d.load_image(LASER_SPRITE_FILE)

            frame = self._laser_frame(active_t, LASER_ACTIVE_TIME / active)
            col = frame % LASER_COLS
            row = frame // LASER_COLS
            left = int(round(col * _laser_sheet.w / LASER_COLS))
            right = int(round((col + 1) * _laser_sheet.w / LASER_COLS))
            top = int(round(row * _laser_sheet.h / LASER_ROWS))
            bottom = int(round((row + 1) * _laser_sheet.h / LASER_ROWS))
            cell_w, cell_h = right - left, bottom - top
            draw_width = SCREEN_WIDTH * LASER_WIDTH_SCALE
            scale_x = draw_width / cell_w
            scale_y = LASER_CELL_DRAW_HEIGHT / cell_h
            # 빔의 오른쪽 끝은 화면 오른쪽에 고정하고, 늘어난만큼 왼쪽으로만 확장한다.
            dest_left = (SCREEN_WIDTH + shake_x
                         - LASER_FRAME_RIGHT_OFFSETS[frame] * scale_x)
            dest_center_x = dest_left + draw_width * 0.5
            center_y = (draw_y
                        + (cell_h * 0.5 - LASER_FRAME_CENTERS[frame]) * scale_y)
            _laser_sheet.clip_composite_draw(
                left, _laser_sheet.h - bottom, cell_w, cell_h, 0.0, "",
                dest_center_x, center_y,
                draw_width, LASER_CELL_DRAW_HEIGHT)

    def draw(self, art, camera_x, shake_x):
        global _stone_image
        if self.rock is not None:
            if _stone_image is None:
                _stone_image = pico2d.load_image(STONE_FILE)
            scale = 0.22
            t = min(1.0, self.rock["t"] / ROCK_FALL_TIME)
            y = self.sky_y + (self.rock["target"] - self.sky_y) * t * t
            left = self.rock["x"] - camera_x + shake_x - 1028 * scale
            art.blit_to(_stone_image, left, y - 250 * scale,
                        _stone_image.w * scale, _stone_image.h * scale)
        if self.aim_pos is not None and self.state == "aimed_grenade":
            disc = art.disc((235, 40, 40))
            x = self.aim_pos[0] - camera_x + shake_x
            art.blit(disc, x, self.aim_pos[1], ELLIPSE_W, 92, 200)
        for ball in self.energy_balls:
            ball.draw(camera_x, shake_x)

        # 레이저는 draw_lasers()에서 보스 아래 레이어로 그린다.
