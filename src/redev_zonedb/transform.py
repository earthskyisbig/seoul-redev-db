"""원자료(정보몽땅 사업장검색 행) → 표준 스키마 변환.

정보몽땅의 진행단계·사업구분 표기는 세분화돼 있어 그대로 쓰면 집계가 흩어진다.
여기서 표준 단계 9종/표준 유형으로 접고, 사업장명을 정제해 DB 키(name)로 쓸 수 있게 만든다.
"""
import re

# 정보몽땅 원 단계표기 → 표준 단계 (db.STANDARD_STAGES)
STAGE_MAP = {
    "정비계획 수립": "구역지정전", "재정비촉진지구수립": "구역지정전", "안전진단": "구역지정전",
    "안전진단(1차)": "구역지정전", "지구단위계획수립/건축심의/교통심의": "구역지정전", "도시계획심의": "구역지정전",
    "조합규약작성": "추진위", "조합원 모집신고": "추진위", "추진위구성": "추진위", "추진위원회승인": "추진위",
    "정비구역지정": "구역지정",
    "사업시행자지정": "조합설립", "조합창립총회": "조합설립", "조합설립인가": "조합설립",
    "주민대표회의구성통지": "조합설립",
    "사업시행인가": "사업시행인가", "사업계획승인": "사업시행인가",
    "관리처분인가": "관리처분",
    "철거": "이주철거",
    "철거 및 착공": "착공", "착공": "착공", "분양": "착공",
    "준공인가": "준공", "이전고시": "준공", "조합해산": "준공", "조합청산": "준공",
    "청산 및 조합해산": "준공",
}

# 정보몽땅 원 사업구분 → 표준 유형 (사업장명 키워드로 재정의될 수 있음)
TYPE_MAP = {
    "재개발(주택정비형)": "재개발", "재개발(도시정비형)": "재개발(도시정비형)",
    "재건축": "재건축", "소규모재건축": "소규모재건축", "소규모재개발": "소규모재개발",
    "가로주택정비": "가로주택정비", "지역주택": "지역주택조합", "리모델링": "리모델링",
}

# 사업장명에서 제거할 상용구(구역명만 남기기 위해)
_CLEAN_PHRASES = [
    "주택정비형 재개발사업", "도시정비형 재개발사업", "주택재개발정비사업", "주택재건축정비사업",
    "도시환경정비사업", "재개발정비사업", "재건축정비사업", "가로주택정비사업",
    "민간재개발정비사업", "공공재개발정비사업", "공공재건축정비사업",
    "주택정비형", "도시정비형", "재개발사업", "재건축사업", "정비사업",
    "(신탁방식)", "신탁방식",
]
_TRAIL = ["조합설립추진위원회", "조합설립 추진위원회", "추진위원회", "주민대표회의", "조합", "사업"]


def dong_of(jibun):
    """대표지번에서 법정동 추출 (예: '개포동 138' → '개포동')."""
    if not jibun:
        return None
    tok = jibun.strip().split()
    for t in tok:
        if re.search(r"(동|가|리)$", re.sub(r"\d.*", "", t)):
            return re.sub(r"\d.*", "", t)
    return tok[0] if tok else None


def clean_name(n):
    """사업장 정식명칭 → 구역 키 이름 (상용구·꼬리표 제거)."""
    n = (n or "").strip()
    for pre in ["(가칭)", "(임시)", "(주)"]:
        n = n.replace(pre, " ")
    for p in _CLEAN_PHRASES:
        n = n.replace(p, " ")
    n = re.sub(r"\s+", " ", n).strip()
    changed = True
    while changed:
        changed = False
        for t in _TRAIL:
            if n.endswith(t):
                n = n[:-len(t)].strip()
                changed = True
    return re.sub(r"\s+", " ", n).strip(" -·") or None


def std_stage(orig):
    return STAGE_MAP.get(orig, "") if orig else ""


def std_type(orig, name):
    if "공공재개발" in name:
        return "공공재개발"
    if "공공재건축" in name:
        return "공공재건축"
    base = TYPE_MAP.get(orig, orig)
    if ("신속통합" in name or "신통" in name) and base == "재개발":
        return "재개발(신통기획)"
    if "재정비촉진" in name and base == "재개발":
        return "재정비촉진(재개발)"
    return base


def standardize(rows):
    """원 행 리스트 → 표준 레코드 리스트. (gu,name) 중복은 대표지번을 접미로 유일화.

    입력 행 키: gu, type, name, jibun, stage, (mapid). 출력 레코드 키:
    name, gu, dong, type, stage, jibun, mapid.
    """
    seen, uniq = set(), []
    for r in rows:
        k = (r.get("gu"), r.get("name"), r.get("jibun"), r.get("stage"))
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    recs = []
    for r in uniq:
        name = clean_name(r.get("name")) or (r.get("name") or "").strip()
        recs.append({
            "name": name, "gu": r.get("gu"), "dong": dong_of(r.get("jibun")),
            "type": std_type(r.get("type", ""), r.get("name", "")),
            "stage": std_stage(r.get("stage")),
            "jibun": r.get("jibun"), "mapid": r.get("mapid"),
        })

    # (gu,name) 충돌 → 대표지번 접미로 유일화
    from collections import defaultdict
    idx = defaultdict(list)
    for i, r in enumerate(recs):
        idx[(r["gu"], r["name"])].append(i)
    for (_gu, nm), ids in idx.items():
        if len(ids) > 1:
            for i in ids:
                suffix = recs[i]["jibun"] or recs[i]["mapid"] or str(i)
                recs[i]["name"] = f"{nm} ({suffix})"
    return recs
