"""라이브러리를 파이썬 코드로 직접 쓰는 예제.

실행: python examples/quickstart.py
(정보몽땅 수집 단계는 네트워크가 필요합니다.)
"""
from redev_zonedb import db, refresh, dashboard

# 1) DB 열기 + 테이블 생성 (파일이 없으면 새로 만듦)
con = db.connect("redev_zones.db")
db.init(con)

# 2) 구역 직접 입력/갱신 (name+gu 기준 병합, 변경분은 history에 기록)
db.upsert(con, [
    {"name": "전농8구역", "gu": "동대문구", "type": "재개발", "stage": "관리처분",
     "proportion_rate": 105.0, "total_units": 1200, "source": "예제"},
])

# 3) 정보몽땅에서 서울 전 구역 최초 구축 (네트워크 필요, 1회)
#    이미 있는 구역은 병합되고 없는 구역만 추가됩니다.
ins, upd = refresh.bootstrap(con, progress=lambda gu, n: print(f"  {gu}: {n}건"))
print(f"구축: 신규 {ins} · 갱신 {upd}")

# 4) 집계 확인
st = db.stats(con)
print("단계별:", st["by_stage"])

# 5) 매월 단계 갱신 — 전진 변경만 자동 반영, 나머지는 리포트로
result = refresh.run(con, dry_run=True)   # dry_run=False 면 실제 반영
print(refresh.report_md(result, dry_run=True).split("\n\n")[0])

# 6) 대시보드 HTML 생성 (브라우저로 바로 열림)
dashboard.generate(con, "dashboard.html")
print("→ dashboard.html 생성 완료")
