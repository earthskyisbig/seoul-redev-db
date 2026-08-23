"""DB → 자립형 HTML 대시보드 생성.

DB에서 모든 집계(단계·자치구·유형 분포, 비례율 Top, 관심물건, 전체 디렉토리)를 계산해
templates/dashboard.html 의 단일 데이터 placeholder(__REDEV_DASHBOARD_DATA__)에 주입한다.
결과 파일은 외부 자원 없이 브라우저로 바로 열리는 self-contained HTML.
"""
import json
from datetime import date
from importlib import resources

from . import db

# 디렉토리 색상 국면 순서에 맞춘 표준 단계 + 미상
_STAGE_ORDER = db.STANDARD_STAGES + ["미상"]


def _template():
    # templates/ 는 코드 패키지가 아니라 데이터 폴더 → 부모 패키지 기준으로 참조
    return resources.files("redev_zonedb").joinpath("templates", "dashboard.html").read_text(encoding="utf-8")


def build_data(con, fin_top=15, title="서울 재개발구역 데이터베이스", source="정비사업 정보몽땅"):
    """DB → 대시보드 DATA dict."""
    st = db.stats(con)
    total = st["total"]
    pct = (lambda n: n / total * 100) if total else (lambda n: 0)   # 빈 DB 0-나눗셈 방지

    # 단계별 (표준 순서)
    stages = [[s, st["by_stage"].get(s, 0)] for s in _STAGE_ORDER if st["by_stage"].get(s, 0)]

    # 자치구별 + 관리처분수
    mgmt = {r["gu"]: r["c"] for r in
            con.execute("SELECT gu, COUNT(*) c FROM zones WHERE stage='관리처분' GROUP BY gu")}
    gu = [[g, c, mgmt.get(g, 0)] for g, c in st["by_gu"].items() if g != "(미상)"]
    gu.sort(key=lambda x: -x[1])

    # 유형 (상위 8 + 기타)
    trows = [(r["type"] or "미상", r["c"]) for r in
             con.execute("SELECT type, COUNT(*) c FROM zones GROUP BY type ORDER BY c DESC")]
    top = trows[:8]
    etc = sum(c for _, c in trows[8:])
    types = [[t, c] for t, c in top] + ([["기타", etc]] if etc else [])
    redev = sum(c for t, c in trows if any(k in (t or "") for k in ("재개발", "재정비")))

    # 비례율 Top N (있는 것만)
    fin = [[r["name"], r["gu"], r["proportion_rate"], r["total_units"], r["members"],
            (r["note"] or "").split(". ")[0][:70]]
           for r in con.execute(
               "SELECT name,gu,proportion_rate,total_units,members,note FROM zones "
               "WHERE proportion_rate IS NOT NULL ORDER BY proportion_rate DESC LIMIT ?", (fin_top,))]

    # 신통기획 대상지 (subtype='신통기획')
    _srank = {"구역지정전": 0, "구역지정": 1, "추진위": 2, "조합설립": 3, "사업시행인가": 4,
              "관리처분": 5, "이주철거": 6, "착공": 7, "준공": 8, "미상": 9}
    sintong = [[r["name"], r["gu"], r["stage"] or "미상", r["area_m2"], r["total_units"],
                r["consent_rate"], r["subtype"]]
               for r in con.execute("SELECT name,gu,stage,area_m2,total_units,consent_rate,subtype "
                                     "FROM zones WHERE subtype='신통기획' ORDER BY gu,name")]
    # 진행 앞선 순
    sintong.sort(key=lambda s: (-_srank.get(s[2], 9), -(s[3] or 0)))

    # 관심물건
    watch = [dict(r) for r in db.watch_list(con)]

    # 전체 디렉토리 (세부유형 포함)
    zones = [[r["gu"], r["name"], r["type"] or "", r["stage"] or "미상", r["subtype"] or ""]
             for r in con.execute("SELECT gu,name,type,stage,subtype FROM zones ORDER BY gu,name")]

    # 후기단계 상세 뷰 (투자 검토용) — 사업시행인가~착공
    LATE = ("사업시행인가", "관리처분", "이주철거", "착공")
    _stage_rank = {"사업시행인가": 0, "관리처분": 1, "이주철거": 2, "착공": 3}
    detail = []
    for r in con.execute(
            "SELECT gu,name,stage,subtype,type,total_units,contractor,proportion_rate,"
            "member_price_84,buyable,risk_grade,confidence FROM zones "
            f"WHERE stage IN ({','.join('?'*len(LATE))}) ORDER BY gu,name", LATE):
        detail.append([
            r["name"], r["gu"], r["stage"], r["subtype"] or r["type"] or "",
            r["total_units"], r["contractor"] or "", r["proportion_rate"],
            r["member_price_84"], r["buyable"] or "미확인", r["risk_grade"] or "",
            r["confidence"] or "",
        ])
    detail.sort(key=lambda d: (_stage_rank.get(d[2], 9), -(d[6] or 0)))
    late_total = len(detail)

    # 타일
    prog = sum(c for s, c in st["by_stage"].items() if s != "준공")
    buyable_ok = sum(1 for d in detail if d[8] == "가능")
    tiles = [
        {"k": "전체 구역", "v": f"{total:,}", "s": f"{len(gu)}개 자치구"},
        {"k": "관리처분 단계", "v": f"{st['by_stage'].get('관리처분', 0):,}", "s": "재무 집중보강 대상", "accent": True},
        {"k": "후기단계 상세", "v": f"{late_total:,}", "s": "사업시행인가~착공 보강"},
        {"k": "매수 가능", "v": f"{buyable_ok:,}", "s": "후기단계 중 승계 가능"},
    ]
    if watch:
        tiles.append({"k": "관심 경매물건", "v": f"{len(watch):,}", "s": "watchlist"})

    return {
        "meta": {
            "eyebrow": "Redev Zones DB · Seoul", "title": title,
            "lede": "서울 25개 자치구 정비사업 구역 전체를 사업 단계와 함께 추적하는 데이터베이스의 현재 상태.",
            "pills": [f"데이터 기준 {date.today().isoformat()}", f"출처 · {source}"],
            "type_sub": f"재개발 계열(재개발·재정비촉진·공공재개발 등)을 합치면 {redev:,}건으로 전체의 {pct(redev):.0f}%.",
            "footer": ("생성: <code>redev-db dashboard</code> · 데이터: <code>redev_zones.db</code>. "
                       "본 대시보드는 투자 참고 자료이며 매수 전 등기부·건축물대장·구청 확인이 필요합니다."),
            "total": total, "late_total": late_total, "sintong_total": len(sintong),
        },
        "tiles": tiles, "stages": stages, "gu": gu, "types": types,
        "fin": fin, "watchlist": watch, "zones": zones, "detail": detail, "sintong": sintong,
    }


def generate(con, out_path, title="서울 재개발구역 데이터베이스", fin_top=15, source="정비사업 정보몽땅"):
    """대시보드 HTML 파일 생성. 반환: 구역 수."""
    data = build_data(con, fin_top=fin_top, title=title, source=source)
    html = (_template()
            .replace("__TITLE__", title)
            .replace("__REDEV_DASHBOARD_DATA__", json.dumps(data, ensure_ascii=False)))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return data["meta"]["total"]
