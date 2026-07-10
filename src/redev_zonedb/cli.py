"""redev-db 통합 CLI.

  redev-db init                              DB·테이블 생성
  redev-db upsert --json zones.json          구역 일괄 입력/갱신
  redev-db list [--gu 성북구] [--stage 관리처분] [--buyable 가능] [--csv out.csv]
  redev-db show --name 전농8구역               구역 상세 + 변경이력
  redev-db stats                             자치구·단계별 집계
  redev-db refresh [--dry-run] [--report r.md]  정보몽땅 재수집 → 단계 갱신
  redev-db dashboard [-o dashboard.html]     DB → HTML 대시보드
  redev-db watch-add --json 물건.json / watch-list

공통 옵션: --db 경로 (기본 redev_zones.db)
"""
import argparse
import json
import sys

from . import db, refresh, dashboard


def _eok(v):
    return f"{v/1e8:.2f}억" if isinstance(v, (int, float)) and v and v > 1e6 else v


def cmd_list(con, a):
    if a.csv:
        n = db.export_csv(con, a.csv, gu=a.gu, stage=a.stage, buyable=a.buyable)
        print(f"{n}건 → {a.csv}")
        return
    rows = db.query(con, gu=a.gu, stage=a.stage, buyable=a.buyable)
    print(f"{'자치구':<6}{'구역명':<24}{'유형':<12}{'단계':<12}{'세대':>6}{'비례율':>7}")
    for r in rows:
        pr = f"{r['proportion_rate']}%" if r["proportion_rate"] else ""
        print(f"{(r['gu'] or ''):<6}{r['name'][:23]:<24}{(r['type'] or ''):<12}"
              f"{(r['stage'] or ''):<12}{(r['total_units'] or ''):>6}{pr:>7}")
    print(f"\n총 {len(rows)}건")


def cmd_show(con, a):
    row = db.get_zone(con, a.name or "")
    if not row:
        print("해당 구역 없음")
        return
    for k in db.COLUMNS:
        if row[k] is not None:
            print(f"  {k:<16}: {_eok(row[k]) if k in db.NUMERIC else row[k]}")
    hist = db.history(con, row["id"])
    if hist:
        print("  ── 최근 변경 이력 ──")
        for h in hist:
            print(f"  {h['changed_at']} {h['field']}: {h['old_value']} → {h['new_value']}")


def cmd_stats(con, a):
    st = db.stats(con)
    print("── 자치구별 ──")
    for g, c in st["by_gu"].items():
        print(f"  {g:<8}{c:>4}건")
    print("── 단계별 ──")
    for s, c in st["by_stage"].items():
        print(f"  {s:<14}{c:>4}건")
    print(f"── 비례율 보유: {st['filled']}/{st['total']}건 ──")


def cmd_bootstrap(con, a):
    print("■ 정보몽땅 전량 수집 → DB 최초 구축", file=sys.stderr)
    ins, upd = refresh.bootstrap(con, progress=lambda gu, n: print(f"  {gu}: {n}건", file=sys.stderr))
    print(f"\n구축 완료: 신규 {ins}건, 갱신 {upd}건 (총 {db.stats(con)['total']:,}구역)")


def cmd_refresh(con, a):
    print(f"■ 정보몽땅 재수집 ({'DRY-RUN' if a.dry_run else '반영 모드'})", file=sys.stderr)
    res = refresh.run(con, dry_run=a.dry_run, progress=lambda gu, n: print(f"  {gu}: {n}건", file=sys.stderr))
    md = refresh.report_md(res, dry_run=a.dry_run)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"\n리포트 → {a.report}", file=sys.stderr)
    print("\n" + md.split("\n\n")[0])  # 요약 몇 줄
    print(f"\n단계변경 {len(res['changes'])} · 자동반영 {len(res['applied'])} · "
          f"신규 {len(res['additions'])} · 사라짐 {len(res['missing'])}")


def cmd_dashboard(con, a):
    n = dashboard.generate(con, a.out, title=a.title, fin_top=a.fin_top)
    print(f"대시보드 생성: {a.out} ({n:,}구역)")


def main(argv=None):
    p = argparse.ArgumentParser(prog="redev-db", description="서울 재개발구역 DB 도구")
    p.add_argument("--db", default="redev_zones.db", help="DB 경로 (기본 redev_zones.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="DB·테이블 생성")
    sp = sub.add_parser("upsert", help="구역 입력/갱신"); sp.add_argument("--json", required=True)
    sp = sub.add_parser("list", help="구역 조회")
    sp.add_argument("--gu"); sp.add_argument("--stage"); sp.add_argument("--buyable"); sp.add_argument("--csv")
    sp = sub.add_parser("show", help="구역 상세"); sp.add_argument("--name", required=True)
    sub.add_parser("stats", help="집계")
    sub.add_parser("bootstrap", help="정보몽땅 전량 수집→DB 최초 구축")
    sp = sub.add_parser("refresh", help="정보몽땅 재수집→단계 갱신")
    sp.add_argument("--dry-run", action="store_true", help="DB 미변경, 리포트만")
    sp.add_argument("--report", help="변경 리포트 저장 경로(.md)")
    sp = sub.add_parser("dashboard", help="HTML 대시보드 생성")
    sp.add_argument("-o", "--out", default="dashboard.html"); sp.add_argument("--title", default="서울 재개발구역 데이터베이스")
    sp.add_argument("--fin-top", type=int, default=15)
    sp = sub.add_parser("watch-add", help="관심물건 등록"); sp.add_argument("--json", required=True)
    sub.add_parser("watch-list", help="관심물건 목록")

    a = p.parse_args(argv)
    con = db.connect(a.db)
    db.init(con)

    if a.cmd == "init":
        print(f"DB 준비 완료: {a.db}")
    elif a.cmd == "upsert":
        ins, upd = db.upsert(con, json.load(open(a.json, encoding="utf-8")))
        print(f"입력 {ins}건, 갱신 {upd}건")
    elif a.cmd == "list":
        cmd_list(con, a)
    elif a.cmd == "show":
        cmd_show(con, a)
    elif a.cmd == "stats":
        cmd_stats(con, a)
    elif a.cmd == "bootstrap":
        cmd_bootstrap(con, a)
    elif a.cmd == "refresh":
        cmd_refresh(con, a)
    elif a.cmd == "dashboard":
        cmd_dashboard(con, a)
    elif a.cmd == "watch-add":
        db.watch_add(con, json.load(open(a.json, encoding="utf-8")))
        print("관심물건 저장 완료")
    elif a.cmd == "watch-list":
        for r in db.watch_list(con):
            mp = f"{r['min_price']/1e8:.2f}억" if r["min_price"] else ""
            print(f"{r['case_no'] or '':<16}{(r['property'] or '')[:24]:<26}{r['auction_date'] or '':<12}{mp:>9} {r['status'] or ''}")


if __name__ == "__main__":
    main()
