"""네트워크 없이 도는 스모크 테스트 — pip install 후 `pytest` 로 설치 검증.

정보몽땅 수집(scrape/refresh.run/bootstrap)은 외부 네트워크가 필요해 여기서 제외한다.
DB·표준화·대시보드 생성 등 오프라인 경로만 검증한다.
"""
from redev_zonedb import db, transform, dashboard


def _mem():
    con = db.connect(":memory:")
    db.init(con)
    return con


def test_db_upsert_and_history():
    con = _mem()
    ins, upd = db.upsert(con, [{"name": "전농8구역", "gu": "동대문구", "stage": "조합설립"}])
    assert (ins, upd) == (1, 0)
    # 단계 갱신 → history 1건
    ins, upd = db.upsert(con, [{"name": "전농8구역", "gu": "동대문구", "stage": "사업시행인가",
                                "source": "테스트"}])
    assert (ins, upd) == (0, 1)
    row = db.get_zone(con, "전농8")
    assert row["stage"] == "사업시행인가"
    hist = db.history(con, row["id"])
    assert any(h["field"] == "stage" and h["new_value"] == "사업시행인가" for h in hist)


def test_upsert_preserves_unlisted_fields():
    con = _mem()
    db.upsert(con, [{"name": "A", "gu": "중구", "stage": "관리처분", "total_units": 500}])
    db.upsert(con, [{"name": "A", "gu": "중구", "proportion_rate": 103.2}])  # total_units 미포함
    row = db.get_zone(con, "A")
    assert row["total_units"] == 500 and row["proportion_rate"] == 103.2


def test_transform_standardize():
    rows = [{"gu": "동대문구", "type": "재개발(주택정비형)",
             "name": "전농8구역주택재개발정비사업 조합", "jibun": "전농동 620", "stage": "조합설립인가"}]
    recs = transform.standardize(rows)
    assert recs[0]["stage"] == "조합설립"
    assert recs[0]["dong"] == "전농동"
    assert "정비사업" not in recs[0]["name"] and "조합" not in recs[0]["name"]


def test_transform_collision_suffix():
    rows = [
        {"gu": "강서구", "type": "재건축", "name": "서울빌라", "jibun": "방화동 584-1", "stage": "조합설립인가"},
        {"gu": "강서구", "type": "재건축", "name": "서울빌라", "jibun": "마곡동 327-53", "stage": "사업시행인가"},
    ]
    names = {r["name"] for r in transform.standardize(rows)}
    assert names == {"서울빌라 (방화동 584-1)", "서울빌라 (마곡동 327-53)"}


def test_dashboard_generate(tmp_path):
    con = _mem()
    db.upsert(con, [
        {"name": "전농8구역", "gu": "동대문구", "type": "재개발", "stage": "관리처분",
         "proportion_rate": 105.0, "total_units": 1200},
        {"name": "성수1지구", "gu": "성동구", "type": "재개발", "stage": "조합설립"},
    ])
    out = tmp_path / "d.html"
    n = dashboard.generate(con, str(out))
    assert n == 2
    html = out.read_text(encoding="utf-8")
    assert "전농8구역" in html and "__REDEV_DASHBOARD_DATA__" not in html
    # 테마 전환 컨트롤이 들어있어야 한다
    assert 'data-theme-set="dark"' in html and "redev-theme" in html


def test_dashboard_empty_db(tmp_path):
    # 빈 DB로도 생성돼야 한다(0-나눗셈 방지)
    con = _mem()
    out = tmp_path / "empty.html"
    assert dashboard.generate(con, str(out)) == 0
    assert out.exists()
