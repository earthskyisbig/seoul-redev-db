# 설치 설명서

이 문서는 **개발 경험이 없어도** 따라 할 수 있도록 한 단계씩 설명합니다. macOS 기준이며, Windows·Linux 차이는 각 단계에 함께 적었습니다.

## 0. 준비물

- **파이썬 3.9 이상**. 설치돼 있는지 확인:
  ```bash
  python3 --version
  ```
  `Python 3.9.x` 이상이 나오면 됩니다. 안 나오면 [python.org](https://www.python.org/downloads/)에서 설치하세요.
  (Windows는 설치 시 **"Add Python to PATH"** 를 꼭 체크하세요.)

- **git** (코드를 내려받는 도구). 확인: `git --version`. 없으면 macOS는 `xcode-select --install`, Windows는 [git-scm.com](https://git-scm.com/).

## 1. 코드 내려받기

```bash
git clone https://github.com/earthskyisbig/seoul-redev-db
cd seoul-redev-db
```
> `cd` 이후 모든 명령은 이 폴더 안에서 실행합니다.

## 2. 가상환경 만들기 (중요)

가상환경(virtual environment)은 이 프로젝트 전용 파이썬 공간입니다. 시스템 파이썬을 건드리지 않아 안전하고, 요즘 macOS는 가상환경 없이는 설치가 막혀 있습니다.

```bash
python3 -m venv .venv          # .venv 폴더에 전용 파이썬 생성 (1회만)
source .venv/bin/activate      # 가상환경 켜기
```
- **Windows(PowerShell)**: `python -m venv .venv` 후 `.venv\Scripts\Activate.ps1`
- 켜지면 프롬프트 앞에 `(.venv)` 가 붙습니다. 터미널을 새로 열면 `source .venv/bin/activate` 로 다시 켜세요.

## 3. 설치

```bash
pip install -e .
```
`-e` 는 "코드를 고치면 바로 반영"되는 개발 설치입니다. 끝나면 `redev-db` 명령이 생깁니다.

확인:
```bash
redev-db --help
```
명령 목록이 나오면 설치 성공입니다.

## 4. 첫 데이터 만들기

```bash
redev-db bootstrap
```
정비사업 정보몽땅에서 서울 전 구역을 수집해 `redev_zones.db`(DB 파일)를 만듭니다. 1분 안팎 걸리고, 자치구별 수집 건수가 화면에 찍힙니다.

```bash
redev-db stats                       # 잘 들어왔는지 집계 확인
redev-db dashboard -o dashboard.html # 대시보드 생성
open dashboard.html                  # 브라우저로 열기
```
- 대시보드 열기: macOS `open`, Windows `start dashboard.html`, Linux `xdg-open dashboard.html`

## 5. (선택) 설치 검증 테스트

네트워크 없이 도는 자체 테스트:
```bash
pip install pytest
pytest -q
```
`5 passed` 가 나오면 정상입니다.

---

## 자주 나오는 문제

| 증상 | 원인·해결 |
|---|---|
| `externally-managed-environment` 오류 | 가상환경을 안 켰습니다. **2단계**를 실행하세요(`source .venv/bin/activate`). |
| `command not found: redev-db` | 가상환경이 꺼졌습니다. `source .venv/bin/activate` 후 다시 시도. |
| `bootstrap` 중 일부 자치구 0건/멈춤 | 정보몽땅 일시 지연. 잠시 후 다시 실행하면 병합되어 채워집니다(중복 걱정 없음). |
| 한글이 깨져 보임 | 대시보드는 UTF-8입니다. 브라우저로 열면 정상입니다(메모장 X). |
| `python3` 대신 `python` 만 됨 | 그 환경에선 `python` 을 쓰세요(Windows가 그렇습니다). |

## 업데이트

```bash
git pull            # 최신 코드 받기
pip install -e .    # 변경 반영 (가상환경 켠 상태에서)
```
