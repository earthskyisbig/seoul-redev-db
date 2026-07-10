# seoul-redev-db — 서울 재개발구역 데이터베이스 라이브러리

서울 25개 자치구의 **재개발·재건축 정비구역 전체(약 1,130개)** 를 사업 단계와 함께 수집·관리하고, 한눈에 보는 HTML 대시보드로 만드는 파이썬 라이브러리입니다.

> **외부 의존성 0** — 파이썬 표준 라이브러리만 사용합니다. (`pip install` 시 추가로 받는 패키지가 없습니다.)

## 무엇을 하나

| 기능 | 명령 | 설명 |
|---|---|---|
| 🗄️ DB 관리 | `redev-db init / upsert / list / show / stats` | SQLite 구역 DB. 모든 변경은 이력(history)에 자동 기록 |
| 🌐 최초 구축 | `redev-db bootstrap` | 정비사업 정보몽땅에서 서울 전 구역을 한 번에 수집 |
| 🔄 단계 갱신 | `redev-db refresh` | 정보몽땅 재수집 → **전진 단계변경만 자동 반영**, 나머지는 리포트 |
| 📊 대시보드 | `redev-db dashboard` | DB → 자립형 HTML (단계·자치구 분포, 비례율 Top, 전체 디렉토리) |

## 30초 맛보기

```bash
git clone https://github.com/earthskyisbig/seoul-redev-db
cd seoul-redev-db
python3 -m venv .venv && source .venv/bin/activate
pip install -e .

redev-db bootstrap                 # 정보몽땅에서 서울 전 구역 수집 (~1분)
redev-db stats                     # 자치구·단계별 집계
redev-db dashboard -o dashboard.html
open dashboard.html                # 브라우저로 확인 (Windows: start / Linux: xdg-open)
```

자세한 설치는 [docs/INSTALL.md](docs/INSTALL.md), 명령별 사용법은 [docs/USAGE.md](docs/USAGE.md)를 보세요.

## 데이터 원칙 (왜 이렇게 만들었나)

- **모르는 값은 비워둔다.** 비례율·분담금·감정평가액은 관리처분 단계에나 공식화됩니다. 초기 구역에서 비는 건 정상입니다.
- **단계(stage)의 공식 출처는 정보몽땅.** 낮은 신뢰도 정보로 공식 단계를 덮어쓰지 않습니다.
- **`refresh`는 전진 변경만 자동 반영.** 단계가 뒤로 가는(후퇴) 변경, 신규·사라짐 구역은 오분류·오매칭일 수 있어 자동 반영하지 않고 리포트로만 남겨 사람이 검토합니다.
- **모든 변경은 되돌릴 수 있게 이력에 남긴다.** `upsert`는 바뀐 값만 `history` 테이블에 (필드·이전값·새값·날짜·출처)로 기록합니다.

## 프로젝트 구조

```
seoul-redev-db/
├── src/redev_zonedb/
│   ├── db.py          SQLite 스키마·upsert·조회·집계
│   ├── scrape.py      정보몽땅 사업장검색 수집 (urllib)
│   ├── transform.py   원자료 → 표준 스키마 (이름 정제, 단계·유형 표준화)
│   ├── refresh.py     bootstrap / 단계 재수집 diff·반영 파이프라인
│   ├── dashboard.py   DB → HTML 대시보드 생성
│   ├── cli.py         redev-db 명령
│   └── templates/, data/
├── examples/quickstart.py
├── tests/test_smoke.py
└── docs/INSTALL.md, docs/USAGE.md
```

## 면책

공개 데이터(정비사업 정보몽땅) 기반의 학습·분석용 도구입니다. 투자 판단의 참고 자료이며, 실제 매수 전 등기부·건축물대장·구청 확인(권리산정기준일·분양자격 등)이 필요합니다.

MIT License.
