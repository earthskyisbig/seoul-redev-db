"""정비사업 정보몽땅(cleanup.seoul.go.kr) 사업장검색 수집 — 표준 라이브러리만.

lscrMainIndx.do 는 서버가 HTML 테이블을 그려 주므로 urllib 로 수집된다(브라우저 자동화 불필요).
pageSize 를 크게 주면 자치구 전체가 1회 응답에 담긴다.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from importlib import resources

URL = "https://cleanup.seoul.go.kr/cleanup/bsnssttus/lscrMainIndx.do"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

_ROW_RE = re.compile(
    r"<tr>\s*<td>(\d+)</td>\s*"      # 번호
    r"<td>([^<]+)</td>\s*"          # 자치구
    r"<td>([^<]*)</td>\s*"         # 사업구분
    r"<td[^>]*>([^<]+)</td>\s*"    # 사업장명
    r"<td>([^<]*)</td>\s*"         # 대표지번
    r"<td>([^<]*)</td>",           # 진행단계
    re.S)
_MAPID_RE = re.compile(r"mapOpenPopup\('([^']+)'\)")


def seoul_gu_codes():
    """{signguCode: 자치구명} — 패키지에 동봉된 서울 25개구 코드."""
    # data/ 는 코드 패키지가 아니라 데이터 폴더 → 부모 패키지 기준으로 참조
    with resources.files("redev_zonedb").joinpath("data", "seoul_gu_codes.json").open(encoding="utf-8") as f:
        return json.load(f)


def fetch(gu_code, page_size=500, retries=3, timeout=30):
    data = urllib.parse.urlencode({
        "scupBsnsSttus.asscNm": "",
        "scupBsnsSttus.signguCode": gu_code,
        "pageSize": str(page_size),
    }).encode()
    for attempt in range(retries):
        try:
            req = urllib.request.Request(URL, data=data, headers={
                "User-Agent": UA, "Referer": URL,
                "Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if attempt == retries - 1:
                return None
            time.sleep(3)


def parse(html):
    """응답 HTML → 행 리스트 [{no,gu,type,name,jibun,stage,mapid}]."""
    out = []
    for tr in re.findall(r"<tr>\s*<td>\d+</td>.*?</tr>", html or "", re.S):
        m = _ROW_RE.search(tr)
        if not m:
            continue
        mid = _MAPID_RE.search(tr)
        out.append({
            "no": m.group(1), "gu": m.group(2).strip(), "type": m.group(3).strip(),
            "name": m.group(4).strip(), "jibun": m.group(5).strip(),
            "stage": m.group(6).strip(), "mapid": mid.group(1) if mid else None,
        })
    return out


def scrape_all(gu_codes=None, sleep=0.8, progress=None):
    """서울 전체(또는 지정 자치구) 수집 → 원 행 리스트.

    progress: callable(gu명, 건수) — 진행 콜백(선택).
    """
    codes = gu_codes or seoul_gu_codes()
    rows = []
    for code, gu in codes.items():
        page = parse(fetch(code))
        seen, uniq = set(), []
        for r in page:
            if r["no"] in seen:
                continue
            seen.add(r["no"])
            uniq.append(r)
        rows.extend(uniq)
        if progress:
            progress(gu, len(uniq))
        time.sleep(sleep)
    return rows
