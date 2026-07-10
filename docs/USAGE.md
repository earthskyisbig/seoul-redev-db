# 사용 설명서

모든 명령은 가상환경을 켠 상태(`source .venv/bin/activate`, 프롬프트에 `(.venv)`)에서 실행합니다.
공통 옵션 `--db 경로` 로 DB 파일을 바꿀 수 있습니다(기본 `redev_zones.db`).

## 전체 흐름 한눈에

```
redev-db init          # (자동) DB·테이블 생성 — 다른 명령 실행 시 알아서 됨
   │
redev-db bootstrap     # ① 최초 1회: 정보몽땅에서 서울 전 구역 수집
   │
redev-db stats / list  # ② 조회·집계
redev-db dashboard     # ③ 대시보드 생성
   │
redev-db refresh       # ④ (매월) 단계 변경분만 갱신
```

---

## 1. `bootstrap` — 최초 전체 구축

```bash
redev-db bootstrap
```
정보몽땅 사업장검색을 25개 자치구 훑어 구역명·자치구·유형·대표지번·진행단계를 DB에 넣습니다.
이미 있는 DB에 실행하면 **없는 구역만 추가되고 기존 구역은 단계가 갱신**됩니다(안전).

> 비례율·분담금·감정평가액 같은 재무 필드는 bootstrap이 채우지 않습니다. 이 값들은 구역별 개별 조사 영역이라, 관심 구역만 `upsert`로 점진 보강합니다(아래 4번).

## 2. 조회 — `list` / `show` / `stats`

```bash
redev-db stats                          # 자치구별·단계별 집계 + 비례율 보유율
redev-db list --gu 성북구                 # 성북구 구역 목록
redev-db list --stage 관리처분            # 관리처분 단계만
redev-db list --gu 강남구 --csv gangnam.csv   # CSV로 내보내기
redev-db show --name 전농8구역             # 한 구역 상세 + 변경 이력
```
필터는 조합할 수 있습니다: `--gu`(자치구) · `--stage`(단계, 부분일치) · `--buyable`(가능/조건부/불가/미확인).

## 3. `dashboard` — HTML 대시보드

```bash
redev-db dashboard -o dashboard.html
redev-db dashboard -o out.html --title "우리 스터디 구역판" --fin-top 20
```
DB의 모든 집계를 담은 **자립형 HTML 한 파일**을 만듭니다(인터넷 없이 열림). 포함 내용:
- 핵심 지표 타일, 사업 단계별/자치구별 분포 막대, 사업 유형 구성
- 비례율 확보 구역 Top N 표 (값이 있을 때만)
- 관심 경매물건 카드 (watchlist에 있을 때만)
- **전체 구역 디렉토리** — 자치구 아코디언 + 단계 색상 배지 + 검색/국면 필터

재무·관심물건 데이터가 없으면 해당 섹션은 자동으로 숨겨집니다.

## 4. `upsert` — 구역 입력/갱신 (재무 보강)

JSON 파일로 여러 구역을 한 번에 넣거나 고칩니다. **name+gu**가 같은 구역은 병합됩니다.

`zones.json` 예시:
```json
[
  {"name": "전농8구역", "gu": "동대문구", "stage": "관리처분",
   "proportion_rate": 105.5, "member_price_84": 744000000, "source": "조합 공고"},
  {"name": "성수1지구", "gu": "성동구", "buyable": "조건부", "confidence": "B"}
]
```
```bash
redev-db upsert --json zones.json
```
- 금액 필드는 **원 단위 정수**(7.44억 → `744000000`).
- JSON에 없는 필드는 **보존**됩니다(기존 값을 지우지 않음).
- 추정값을 넣을 땐 `"confidence": "C"` 로 표시하세요.
- 실제로 바뀐 필드만 `history`에 기록됩니다. 이력은 `show`로 확인.

주요 컬럼: `name, gu, dong, type, stage, stage_date, area_m2, members, total_units,
general_units, rental_units, contractor, proportion_rate, avg_appraisal, rights_value,
member_price_84, contribution_84, entry_price_min, buyable, risk_grade, note, source, confidence`.

## 5. `refresh` — 단계 재수집·갱신 (매월)

```bash
redev-db refresh --dry-run --report change.md   # 미리보기 (DB 안 바꿈)
redev-db refresh --report change.md             # 실제 반영
```
정보몽땅을 다시 수집해 DB와 대조하고, 리포트(`change.md`)를 남깁니다. 반영 규칙:

| 변경 유형 | 처리 |
|---|---|
| **전진** 단계변경 (예: 조합설립→사업시행인가) | ✅ 자동 반영 |
| **후퇴** 단계변경 (뒤로 감) | ⚠️ 보류 (리포트만) — 오분류 의심 |
| **신규/사라짐** 구역 | 📋 리포트만 — 이름 오매칭 방어, 사람이 판단 |
| 자치구 수집수 < DB의 70% | ⏭️ 그 구 통째 스킵 — 일시적 수집 실패 방어 |

리포트의 신규·사라짐·후퇴 항목은 확인 후 `upsert`로 직접 반영하면 됩니다.

## 6. `watch-add` / `watch-list` — 관심 경매물건

구역과 별도로, 지켜보는 개별 경매물건을 추적합니다.
```bash
redev-db watch-add --json item.json
redev-db watch-list
```
`item.json` 예시:
```json
{"case_no": "2025타경9958", "property": "금천구 독산동 서래하우스 301호",
 "zone": "독산시흥구역", "auction_date": "2026-07-08",
 "appraisal": 279000000, "min_price": 143000000, "verdict": "조건부추천", "status": "검토중"}
```
watchlist에 물건이 있으면 대시보드에도 카드로 표시됩니다.

---

## 매월 자동화 (선택) — cron

매월 8일 10:20에 `refresh`를 자동 실행하려면(macOS/Linux):
```bash
crontab -e
```
아래 한 줄 추가 (경로는 본인 환경에 맞게):
```
20 10 8 * * cd /path/to/seoul-redev-db && .venv/bin/redev-db refresh --report _reports/$(date +\%Y\%m\%d).md >> _reports/cron.log 2>&1
```
- `20 10 8 * *` = 매월 8일 10시 20분. 분기로 하려면 `8 1,4,7,10 *`.
- 전진 단계변경만 자동 반영되고, 검토가 필요한 항목은 리포트에 쌓입니다.

## 파이썬 코드로 쓰기

CLI 대신 코드에서 직접 부를 수도 있습니다 (`examples/quickstart.py` 참고):
```python
from redev_zonedb import db, refresh, dashboard
con = db.connect("redev_zones.db"); db.init(con)
refresh.bootstrap(con)                 # 최초 구축
dashboard.generate(con, "dashboard.html")
```
