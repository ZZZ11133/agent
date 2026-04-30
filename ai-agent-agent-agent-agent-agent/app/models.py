from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class TargetPlatform(str, Enum):
    amazon_us = "amazon_us"
    ebay = "ebay"
    temu = "temu"
    tiktok_shop_us = "tiktok_shop_us"


class RiskLevel(str, Enum):
    info = "info"
    low = "low"
    medium = "medium"
    high = "high"


class AssetKind(str, Enum):
    image = "image"
    spreadsheet = "spreadsheet"
    document = "document"
    text = "text"
    unknown = "unknown"


class UploadedAsset(BaseModel):
    filename: str
    mime_type: str = ""
    kind: AssetKind = AssetKind.unknown
    extracted_text: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProductFacts(BaseModel):
    product_name: str = ""
    brand: str = ""
    category: str = ""
    materials: list[str] = Field(default_factory=list)
    specs: dict[str, str] = Field(default_factory=dict)
    dimensions: str = ""
    weight: str = ""
    colors: list[str] = Field(default_factory=list)
    compatible_with: list[str] = Field(default_factory=list)
    use_cases: list[str] = Field(default_factory=list)
    package_includes: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_confidence: float = 0.0
    missing_fields: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class ComplianceIssue(BaseModel):
    code: str
    level: RiskLevel
    title: str
    detail: str
    suggestion: str
    evidence: str = ""


class ComplianceReport(BaseModel):
    platform: TargetPlatform
    platform_name: str
    category_fit: str = "needs_review"
    risk_score: int = 0
    issues: list[ComplianceIssue] = Field(default_factory=list)
    required_fields: list[str] = Field(default_factory=list)
    missing_required_fields: list[str] = Field(default_factory=list)
    certifications_needed: list[str] = Field(default_factory=list)
    prohibited_terms_found: list[str] = Field(default_factory=list)
    policy_summary: str = ""


class ListingCopy(BaseModel):
    locale: str
    title: str = ""
    bullets: list[str] = Field(default_factory=list)
    description_html: str = ""
    search_terms: list[str] = Field(default_factory=list)
    attributes: dict[str, str] = Field(default_factory=dict)
    backend_keywords: list[str] = Field(default_factory=list)
    tone_notes: str = ""


class QACheck(BaseModel):
    name: str
    passed: bool
    detail: str


class QAReport(BaseModel):
    status: str = "needs_review"
    score: int = 0
    checks: list[QACheck] = Field(default_factory=list)
    revision_suggestions: list[str] = Field(default_factory=list)


class AgentTraceStep(BaseModel):
    agent: str
    summary: str
    duration_ms: int


class AnalyzePayload(BaseModel):
    platform: TargetPlatform = TargetPlatform.amazon_us
    locales: list[str] = Field(default_factory=lambda: ["en-US"])
    target_audience: str = "general ecommerce shopper"
    notes: str = ""
    assets: list[UploadedAsset] = Field(default_factory=list)


class PipelineResult(BaseModel):
    facts: ProductFacts
    compliance: ComplianceReport
    listings: list[ListingCopy]
    qa: QAReport
    agent_trace: list[AgentTraceStep] = Field(default_factory=list)
