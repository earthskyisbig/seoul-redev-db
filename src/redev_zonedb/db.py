"""SQLite 구역 DB 관리 — 스키마, upsert(변경이력 자동), 조회, 집계, 관심물건.

핵심 규칙:
  · upsert 는 name+gu 를 키로 병합한다. JSON에 없는 필드는 보존하고, 실제로 바뀐 값만
    history 테이블에 (필드, 이전값, 새값, 날짜, 출처)로 남긴다 → 되돌리기·감사가 가능.
  · 모르는 값은 비워둔다(키 생략/None). 추정값을 넣을 땐 confidence="C"로 표시.
"""
import csv
import sqlite3
from datetime import date

# 구역(zones) 테이블 컬럼 정의 — 컬럼명이 그대로 upsert JSON 키가 된다.
COLUMNS = {
    "name":            "TEXT NOT NULL",   # 구역명
    "gu":              "TEXT",            # 자치구
    "dong":            "TEXT",            # 법정동
    "type":            "TEXT",            # 재개발/재건축/공공재개발/재정비촉진/가로주택정비 등 (정보몽땅 공식)
    "subtype":         "TEXT",            # 세부유형 태그: 모아타운/신통기획/역세권/도심복합/자율정비
    "stage":           "TEXT",            # 표준 단계(아래 STANDARD_STAGES)
    "stage_date":      "TEXT",            # 단계 근거일(YYYY-MM-DD 또는 YYYY-MM)
    "area_m2":         "REAL",            # 구역면적(㎡)
    "consent_rate":    "REAL",            # 주민 동의율(%) — 신통·후보지 초기단계 지표
    "members":         "INTEGER",         # 조합원수
    "total_units":     "INTEGER",         # 총 건립 세대수
    "general_units":   "INTEGER",         # 일반분양 세대수
    "rental_units":    "INTEGER",         # 임대 세대수
    "contractor":      "TEXT",            # 시공사
    "proportion_rate": "REAL",            # 비례율(%)
    "avg_appraisal":   "INTEGER",         # 감정평가액 대표값(원)
    "rights_value":    "INTEGER",         # 권리가액 대표값(원) = 감정평가액×비례율
    "member_price_84": "INTEGER",         # 84㎡ 조합원분양가(원)
    "contribution_84": "INTEGER",         # 84㎡ 기준 추가분담금(원)
    "entry_price_min": "INTEGER",         # 진입가 하단(원)
    "market_price":    "INTEGER",         # 매물 시세/매매가 대표값(원)
    "premium":         "INTEGER",         # 프리미엄 대표값(원)
    "construction_cost_3p": "INTEGER",    # 3.3㎡당 공사비(원)
    "buyable":         "TEXT",            # 매수 가능성: 가능/조건부/불가/미확인
    "risk_grade":      "TEXT",            # 리스크 등급: 하/중/중~상/상/매수불가
    "note":            "TEXT",            # 특이사항
    "source":          "TEXT",            # 출처
    "confidence":      "TEXT",            # A(공식)/B(언론)/C(추정)
    "checked_at":      "TEXT",            # 확인일
}
NUMERIC = {k for k, v in COLUMNS.items() if v in ("REAL", "INTEGER")}

# 표준 사업 단계(진행 순서). refresh 의 전진/후퇴 판정에 rank 로 쓰인다.
STANDARD_STAGES = ["구역지정전", "구역지정", "추진위", "조합설립", "사업시행인가",
                   "관리처분", "이주철거", "착공", "준공"]
STAGE_RANK = {s: i for i, s in enumerate(STANDARD_STAGES)}


def connect(db_path):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    return con


def init(con):
    """테이블 생성(멱등). zones / history / watchlist."""
    cols = ",\n  ".join(f"{k} {t}" for k, t in COLUMNS.items())
    con.execute(f"CREATE TABLE IF NOT EXISTS zones (\n  id INTEGER PRIMARY KEY,\n  {cols},\n  UNIQUE(name, gu)\n)")
    con.execute("""CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY,
  zone_id INTEGER REFERENCES zones(id),
  field TEXT, old_value TEXT, new_value TEXT,
  changed_at TEXT, source TEXT
)""")
    con.execute("""CREATE TABLE IF NOT EXISTS watchlist (
  id INTEGER PRIMARY KEY,
  case_no TEXT UNIQUE, property TEXT, zone TEXT, auction_date TEXT,
  appraisal INTEGER, min_price INTEGER, bid_cap INTEGER,
  verdict TEXT, status TEXT, checklist TEXT, note TEXT, added_at TEXT
)""")
    con.commit()


def upsert(con, records):
    """구역 일괄 입력/갱신. 반환: (insert수, update수). 바뀐 값만 history 기록."""
    today = date.today().isoformat()
    inserted = updated = 0
    for raw in records:
        r = {k: v for k, v in raw.items() if k in COLUMNS and v not in (None, "")}
        if "name" not in r:
            continue
        r.setdefault("checked_at", today)
        row = con.execute("SELECT * FROM zones WHERE name=? AND IFNULL(gu,'')=IFNULL(?,'')",
                          (r["name"], r.get("gu"))).fetchone()
        if row is None:
            keys = list(r.keys())
            con.execute(f"INSERT INTO zones ({','.join(keys)}) VALUES ({','.join('?'*len(keys))})",
                        [r[k] for k in keys])
            inserted += 1
        else:
            changes = {k: v for k, v in r.items()
                       if k not in ("name", "gu")
                       and str(v) != str(row[k] if row[k] is not None else "")
                       and not (row[k] is None and v in (None, ""))}
            if not changes:
                continue
            for k, v in changes.items():
                if k == "checked_at":
                    continue
                con.execute("INSERT INTO history (zone_id, field, old_value, new_value, changed_at, source)"
                            " VALUES (?,?,?,?,?,?)", (row["id"], k, row[k], v, today, r.get("source", "")))
            sets = ",".join(f"{k}=?" for k in changes)
            con.execute(f"UPDATE zones SET {sets} WHERE id=?", [*changes.values(), row["id"]])
            updated += 1
    con.commit()
    return inserted, updated


def query(con, gu=None, stage=None, buyable=None):
    """필터 조회 → sqlite3.Row 리스트."""
    q, args = "SELECT * FROM zones WHERE 1=1", []
    if gu:      q += " AND gu=?";         args.append(gu)
    if stage:   q += " AND stage LIKE ?"; args.append(f"%{stage}%")
    if buyable: q += " AND buyable=?";    args.append(buyable)
    q += " ORDER BY gu, name"
    return con.execute(q, args).fetchall()


def export_csv(con, csv_path, **filt):
    rows = query(con, **filt)
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS.keys())
        for r in rows:
            w.writerow([r[k] for k in COLUMNS])
    return len(rows)


def get_zone(con, name):
    return con.execute("SELECT * FROM zones WHERE name LIKE ?", (f"%{name}%",)).fetchone()


def history(con, zone_id, limit=10):
    return con.execute("SELECT * FROM history WHERE zone_id=? ORDER BY changed_at DESC LIMIT ?",
                       (zone_id, limit)).fetchall()


def stats(con):
    """집계 dict 반환: {by_gu, by_stage, filled, total}."""
    by_gu = {(r["gu"] or "(미상)"): r["c"]
             for r in con.execute("SELECT gu, COUNT(*) c FROM zones GROUP BY gu ORDER BY c DESC")}
    by_stage = {(r["stage"] or "(미상)"): r["c"]
                for r in con.execute("SELECT stage, COUNT(*) c FROM zones GROUP BY stage ORDER BY c DESC")}
    filled = con.execute("SELECT COUNT(*) c FROM zones WHERE proportion_rate IS NOT NULL").fetchone()["c"]
    total = con.execute("SELECT COUNT(*) c FROM zones").fetchone()["c"]
    return {"by_gu": by_gu, "by_stage": by_stage, "filled": filled, "total": total}


def watch_add(con, rec):
    today = date.today().isoformat()
    rec.setdefault("added_at", today)
    cols = [k for k in ("case_no", "property", "zone", "auction_date", "appraisal", "min_price",
                        "bid_cap", "verdict", "status", "checklist", "note", "added_at") if k in rec]
    ph = ",".join("?" for _ in cols)
    upd = ",".join(f"{c}=excluded.{c}" for c in cols if c != "case_no")
    con.execute(f"INSERT INTO watchlist ({','.join(cols)}) VALUES ({ph}) "
                f"ON CONFLICT(case_no) DO UPDATE SET {upd}", [rec[c] for c in cols])
    con.commit()


def watch_list(con):
    return con.execute("SELECT * FROM watchlist ORDER BY auction_date").fetchall()
