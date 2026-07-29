"""
Product Title Checker API
규칙 기반 상품명 검증 API (Amazon / eBay). AI/LLM 미사용 — 100% 결정적 응답.
"""
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from typing import Literal

from rules import validate_title, PLATFORM_RULES

app = FastAPI(
    title="Product Title Checker API",
    description="이커머스/드랍쉬핑 셀러를 위한 규칙 기반 상품명 검증 API. Amazon, eBay 정책 기준으로 글자수, 금지어, 키워드 스터핑, 특수문자 등을 검사합니다.",
    version="0.1.0",
)


class TitleCheckRequest(BaseModel):
    title: str = Field(..., description="검증할 상품명", examples=["Wireless Bluetooth Headphones Best Quality!!!"])
    platform: Literal["amazon", "ebay"] = Field(..., description="검증 기준 플랫폼")


class BatchTitleCheckRequest(BaseModel):
    platform: Literal["amazon", "ebay"]
    titles: list[str] = Field(..., max_length=100, description="한 번에 검증할 상품명 목록 (최대 100개)")


@app.get("/")
def root():
    return {
        "service": "Product Title Checker API",
        "supported_platforms": list(PLATFORM_RULES.keys()),
        "endpoints": ["/check", "/check/batch"],
    }


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    return """User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: anthropic-ai
Allow: /

Sitemap: https://product-title-checker.onrender.com/openapi.json
"""


@app.post("/check")
def check_title(req: TitleCheckRequest):
    try:
        return validate_title(req.title, req.platform)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/check/batch")
def check_titles_batch(req: BatchTitleCheckRequest):
    if not req.titles:
        raise HTTPException(status_code=400, detail="titles 목록이 비어 있습니다.")
    results = [validate_title(t, req.platform) for t in req.titles]
    return {
        "platform": req.platform,
        "count": len(results),
        "valid_count": sum(1 for r in results if r["valid"]),
        "results": results,
    }

