"""redev_zonedb — 서울 재개발·재건축 정비구역 데이터베이스 라이브러리.

외부 의존성 없이(파이썬 표준 라이브러리만) 다음을 제공한다:
  · db        SQLite 구역 DB 관리 (init/upsert/조회/집계, 변경 이력 자동 기록)
  · scrape    정비사업 정보몽땅(cleanup.seoul.go.kr) 사업장검색 수집
  · transform 원자료 → 표준 스키마 변환 (구역명 정제, 단계·유형 표준화)
  · refresh   단계 재수집 → DB 대조 → 전진 변경만 자동반영 파이프라인
  · dashboard DB → 자립형 HTML 대시보드 생성

빠른 시작:
    from redev_zonedb import db
    con = db.connect("redev_zones.db"); db.init(con)
    db.upsert(con, [{"name": "전농8구역", "gu": "동대문구", "stage": "관리처분"}])
    db.stats(con)
"""
from . import db, transform, scrape, refresh, dashboard   # noqa: F401

__version__ = "0.1.0"
__all__ = ["db", "transform", "scrape", "refresh", "dashboard"]
