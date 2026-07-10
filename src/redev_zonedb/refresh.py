"""단계 재수집 파이프라인: 정보몽땅 재수집 → DB 대조 → 전진 변경만 자동반영.

반영 정책 (공식 단계를 잘못 덮어쓰는 사고 방지):
  · 전진 단계변경(예: 조합설립→사업시행인가)만 자동 upsert (정보몽땅=공식, history 기록)
  · 후퇴(뒤로 가는) 변경·신규 후보·사라짐 후보는 반영하지 않고 diff 로만 보고 → 사람 검토
  · 안전장치: 자치구별 수집수 < DB 보유수 × safety_ratio 이면 그 구 반영을 통째로 스킵
"""
from collections import Counter
from datetime import date

from . import db, scrape, transform


def bootstrap(con, gu_codes=None, progress=None):
    """최초 전체 구축: 정보몽땅 전량 수집 → 표준화 → 모든 구역 upsert.

    빈 DB를 서울 전 구역으로 채우는 1회성 명령. 기존 DB에 실행하면 병합(누락 채움+단계 갱신)된다.
    반환: (insert수, update수).
    """
    rows = scrape.scrape_all(gu_codes=gu_codes, progress=progress)
    recs = transform.standardize(rows)
    source = f"정비사업 정보몽땅 사업장검색(cleanup.seoul.go.kr) {date.today().isoformat()}"
    payload = [{"name": r["name"], "gu": r["gu"], "dong": r["dong"], "type": r["type"],
                "stage": r["stage"], "source": source, "confidence": "A"}
               for r in recs if r["name"]]
    return db.upsert(con, payload)


def diff(con, records, safety_ratio=0.7):
    """표준 레코드 vs DB → 변경 분류. 반환 dict: changes/additions/missing/suspect."""
    fresh = {(r["gu"], r["name"]): r for r in records}
    fresh_cnt = Counter(g for g, _ in fresh)

    cur = {(row["gu"], row["name"]): (row["stage"] or "")
           for row in con.execute("SELECT gu, name, stage FROM zones")}
    db_cnt = Counter(g for g, _ in cur)
    suspect = {gu for gu, dc in db_cnt.items() if fresh_cnt.get(gu, 0) < dc * safety_ratio}

    changes, additions = [], []
    for key, r in fresh.items():
        gu, name = key
        new = r["stage"]
        if key in cur:
            old = cur[key]
            if new and new != old:
                o, n = db.STAGE_RANK.get(old), db.STAGE_RANK.get(new)
                forward = (o is not None and n is not None and n >= o)
                regress = (o is not None and n is not None and n < o)
                changes.append({"gu": gu, "name": name, "old": old or "(빈값)", "new": new,
                                "forward": forward, "regress": regress, "suspect": gu in suspect})
        else:
            additions.append({"gu": gu, "name": name, "stage": new or "(빈값)"})
    missing = [{"gu": g, "name": n} for (g, n) in set(cur) - set(fresh)]
    return {"changes": changes, "additions": additions, "missing": missing,
            "suspect": sorted(suspect), "scraped": len(records), "db_total": len(cur)}


def apply_forward(con, changes, source):
    """전진 & 비의심구 변경만 DB에 반영. 반환: 반영된 항목 리스트."""
    today = date.today().isoformat()
    applied = []
    for c in changes:
        if c["forward"] and not c["suspect"]:
            db.upsert(con, [{
                "name": c["name"], "gu": c["gu"], "stage": c["new"],
                "source": source, "confidence": "A", "checked_at": today,
                "note": f"정보몽땅 재수집 단계갱신 {c['old']}→{c['new']}",
            }])
            applied.append(c)
    return applied


def run(con, dry_run=False, gu_codes=None, safety_ratio=0.7, progress=None):
    """수집→표준화→대조→(옵션)반영. 반환: diff dict + 'applied' 키."""
    rows = scrape.scrape_all(gu_codes=gu_codes, progress=progress)
    recs = transform.standardize(rows)
    result = diff(con, recs, safety_ratio=safety_ratio)
    source = f"정비사업 정보몽땅 사업장검색(cleanup.seoul.go.kr) {date.today().isoformat()}"
    result["applied"] = [] if dry_run else apply_forward(con, result["changes"], source)
    return result


def report_md(result, dry_run=False):
    """diff 결과 → 사람이 읽는 마크다운 리포트."""
    ch = result["changes"]
    fwd = [c for c in ch if c["forward"] and not c["suspect"]]
    reg = [c for c in ch if c["regress"]]
    L = [f"# 구역 단계 재수집 리포트 — {date.today().isoformat()}", "",
         f"- 수집 {result['scraped']}구역 · DB 보유 {result['db_total']}구역",
         f"- 단계변경 {len(ch)}건 — 전진 {len(fwd)}건(자동반영 {len(result['applied'])}건)"
         f" · 후퇴 {len(reg)}건(보류)" + (" · DRY-RUN(미반영)" if dry_run else ""),
         f"- 신규 후보 {len(result['additions'])}건 · 사라짐 후보 {len(result['missing'])}건 (자동반영 안 함)",
         f"- 수집부실 의심 자치구(반영 스킵): {result['suspect'] or '없음'}", ""]
    if ch:
        L += ["## 단계 변경", "", "| 자치구 | 구역 | 이전 | → | 현재 | 처리 |", "|---|---|---|---|---|---|"]
        for c in ch:
            flag = ("스킵(의심구)" if c["suspect"] else "⚠후퇴-보류" if c["regress"]
                    else ("반영" if not dry_run else "대기(전진)"))
            L.append(f"| {c['gu']} | {c['name']} | {c['old']} | → | {c['new']} | {flag} |")
        L.append("")
    if result["additions"]:
        L += [f"## 신규 후보 {len(result['additions'])}건 (검토 후 수동 upsert)", ""]
        L += [f"- {a['gu']} · {a['name']} · {a['stage']}" for a in result["additions"]]
        L.append("")
    if result["missing"]:
        L += [f"## 사라짐 후보 {len(result['missing'])}건 (삭제 금지 · 표기변경/오매칭 가능)", ""]
        L += [f"- {m['gu']} · {m['name']}" for m in result["missing"]]
    return "\n".join(L)
