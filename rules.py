"""
Product Title Checker - Rule Definitions
규칙 기반(non-AI) 상품명 검증 로직. Amazon / eBay 두 플랫폼 지원.

출처 (2026-07-09 웹 검색으로 확인):
- Amazon: 2025-01-21 정책 공식 발표(금지 특수문자, 단어 반복 규칙) +
  2026-06-10 Seller Central 공지(75자 신규 상한, 2026-07-27 시행 예정,
  Item Highlights 필드 신설). 시행 전이므로 과도기 상태.
  참고: sellercentral.amazon.com 공식 공지, 다수 셀러 컨설팅 매체 교차 확인.
- eBay: 80자 하드 리밋(입력 시 강제 차단), 전체 대문자/과도한 느낌표/
  이모지/장식 기호 금지. 공식 eBay seller 가이드 + 3rd party 셀러 툴 매체 교차 확인.
"""
import re
from dataclasses import dataclass, field


# 공통 금지/과장 표현 (마케팅 클레임) - 두 플랫폼 모두에서 권장되지 않는 표현
BANNED_PHRASES = [
    "best", "#1", "number one", "guaranteed", "guarantee", "100% authentic",
    "free shipping", "sale", "hot", "new arrival", "top rated",
    "cheapest", "lowest price", "look", "wow", "amazing",
]

# 욕설/비속어 (마켓플레이스 정책상 리스팅 거부/정지 사유 - error 처리)
# 데모용 최소 세트. 실제 배포 시 우회 표기(f*ck 등) 대응 가능한 포괄적 사전으로 교체 필요.
PROFANITY_WORDS = [
    "fuck", "fucking", "shit", "bitch", "asshole", "bastard", "damn",
    "cunt", "dick", "piss", "slut", "whore",
]


def _build_word_pattern(phrases):
    escaped = [re.escape(p) for p in phrases]
    return re.compile(r"\b(" + "|".join(escaped) + r")\b", re.IGNORECASE)


BANNED_PATTERN = _build_word_pattern(BANNED_PHRASES)
PROFANITY_PATTERN = _build_word_pattern(PROFANITY_WORDS)

EMOJI_PATTERN = re.compile(
    "[\U0001F300-\U0001FAFF\U00002700-\U000027BF\U0001F000-\U0001F0FF\U00002600-\U000026FF]"
)


@dataclass
class Issue:
    code: str
    detail: str
    severity: str  # "error" | "warning"


@dataclass
class PlatformRule:
    name: str
    max_length: int
    disallowed_symbols: list
    max_repeat_count: int = 2  # 이 횟수를 "초과"하면 위반 (Amazon 공식: 2회까지 허용)


PLATFORM_RULES = {
    # 2026-07-27부터 75자로 축소 시행 예정(과도기). 신규 구축 시점 기준 75자를 기본값으로 적용.
    "amazon": PlatformRule(
        name="amazon",
        max_length=75,
        disallowed_symbols=["!", "$", "?", "_", "{", "}", "^", "¬", "¦"],
    ),
    "ebay": PlatformRule(
        name="ebay",
        max_length=80,
        disallowed_symbols=["*", "?"],
    ),
}


def _check_length(title, rule):
    issues = []
    length = len(title)
    if length > rule.max_length:
        issues.append(Issue("TITLE_TOO_LONG", f"{length}자 (최대 {rule.max_length}자, {length - rule.max_length}자 초과)", "error"))
    elif length == 0:
        issues.append(Issue("TITLE_EMPTY", "상품명이 비어 있습니다.", "error"))
    return issues


def _check_banned_phrases(title):
    issues = []
    matches = sorted(set(m.group(0).lower() for m in BANNED_PATTERN.finditer(title)))
    if matches:
        issues.append(Issue("BANNED_PHRASE", f"과장/금지 표현 감지: {', '.join(matches)}", "warning"))
    return issues


def _check_profanity(title):
    issues = []
    matches = sorted(set(m.group(0).lower() for m in PROFANITY_PATTERN.finditer(title)))
    if matches:
        issues.append(Issue("PROFANITY", f"욕설/비속어 감지: {', '.join(matches)}", "error"))
    return issues


def _check_all_caps_title(title, platform):
    """eBay는 '전체 대문자 제목' 자체를 정책 위반으로 명시. Amazon은 단어 단위 남용을 체크."""
    issues = []
    letters = [c for c in title if c.isalpha()]
    if platform == "ebay" and len(letters) >= 6 and title == title.upper() and any(c.islower() for c in title.lower()):
        issues.append(Issue("ALL_CAPS_TITLE", "제목 전체가 대문자입니다. eBay 정책 위반으로 리스팅 삭제 사유가 될 수 있습니다.", "error"))
        return issues

    words = re.findall(r"[A-Za-z]+", title)
    caps_words = [w for w in words if len(w) >= 3 and w.isupper()]
    if caps_words:
        issues.append(Issue("EXCESSIVE_CAPS", f"전체 대문자 단어 {len(caps_words)}개 감지: {', '.join(caps_words[:5])}", "warning"))
    return issues


def _check_keyword_stuffing(title, rule):
    """Amazon 공식 규정: 동일 단어는 2회까지만 허용(전치사/관사/접속사 제외).
    eBay는 명문화된 횟수 규정은 없으나 스터핑은 검색 저하 요인이라 동일 기준 적용."""
    issues = []
    STOPWORDS = {"the", "a", "an", "and", "or", "for", "of", "with", "in", "on", "to"}
    words = [w.lower() for w in re.findall(r"[A-Za-z가-힣]+", title) if len(w) >= 2 and w.lower() not in STOPWORDS]
    if not words:
        return issues
    counts = {}
    for w in words:
        counts[w] = counts.get(w, 0) + 1
    repeated = {w: c for w, c in counts.items() if c > rule.max_repeat_count}
    if repeated:
        detail = ", ".join(f"'{w}' {c}회" for w, c in repeated.items())
        issues.append(Issue("KEYWORD_STUFFING", f"단어 반복 한도 초과 (최대 {rule.max_repeat_count}회, {detail})", "error"))
    return issues


def _check_disallowed_symbols(title, rule):
    issues = []
    found = sorted(set(c for c in title if c in rule.disallowed_symbols))
    if found:
        issues.append(Issue("DISALLOWED_SYMBOL", f"허용되지 않는 특수문자 감지: {' '.join(found)}", "error"))
    return issues


def _check_emoji(title):
    issues = []
    if EMOJI_PATTERN.search(title):
        issues.append(Issue("EMOJI_DETECTED", "이모지/특수 유니코드 문자가 감지되었습니다.", "error"))
    return issues


def _check_whitespace(title):
    issues = []
    if re.search(r"\s{2,}", title):
        issues.append(Issue("MULTIPLE_SPACES", "연속된 공백이 감지되었습니다.", "warning"))
    if title != title.strip():
        issues.append(Issue("LEADING_TRAILING_SPACE", "상품명 앞/뒤에 불필요한 공백이 있습니다.", "warning"))
    return issues


def _suggest_title(title, issues, rule):
    suggested = title.strip()
    suggested = re.sub(r"\s{2,}", " ", suggested)
    for sym in rule.disallowed_symbols:
        suggested = suggested.replace(sym, "")
    suggested = EMOJI_PATTERN.sub("", suggested)
    suggested = BANNED_PATTERN.sub("", suggested)
    suggested = PROFANITY_PATTERN.sub("", suggested)
    suggested = re.sub(r"\s{2,}", " ", suggested).strip()
    if len(suggested) > rule.max_length:
        suggested = suggested[: rule.max_length].rstrip()
    return suggested


def validate_title(title: str, platform: str) -> dict:
    platform = platform.lower()
    if platform not in PLATFORM_RULES:
        raise ValueError(f"지원하지 않는 플랫폼입니다: {platform} (amazon, ebay만 지원)")

    rule = PLATFORM_RULES[platform]
    issues = []
    issues += _check_length(title, rule)
    issues += _check_banned_phrases(title)
    issues += _check_profanity(title)
    issues += _check_all_caps_title(title, platform)
    issues += _check_keyword_stuffing(title, rule)
    issues += _check_disallowed_symbols(title, rule)
    issues += _check_emoji(title)
    issues += _check_whitespace(title)

    has_error = any(i.severity == "error" for i in issues)

    return {
        "platform": platform,
        "title": title,
        "valid": not has_error,
        "issues": [{"code": i.code, "detail": i.detail, "severity": i.severity} for i in issues],
        "suggested_title": _suggest_title(title, issues, rule) if issues else title,
    }
