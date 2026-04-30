from __future__ import annotations

import re
from typing import Any

from app.file_parser import merge_asset_text
from app.models import ComplianceIssue, ComplianceReport, ProductFacts, RiskLevel, TargetPlatform, UploadedAsset
from app.policies import get_policy
from app.utils import compact_whitespace, contains_term, dedupe_keep_order


SEVERITY_POINTS = {
    RiskLevel.info: 4,
    RiskLevel.low: 10,
    RiskLevel.medium: 24,
    RiskLevel.high: 40,
}


class RuleUnderstandingAgent:
    def run(
        self,
        facts: ProductFacts,
        platform: TargetPlatform,
        assets: list[UploadedAsset],
        notes: str = "",
    ) -> ComplianceReport:
        policy = get_policy(platform)
        issues: list[ComplianceIssue] = []
        source_text = merge_asset_text(assets, notes)
        combined = "\n".join([source_text, _facts_to_text(facts)])

        required = list(policy.get("required_fields", []))
        missing = [field for field in required if _fact_missing(facts, field)]
        for field in missing:
            issues.append(
                ComplianceIssue(
                    code="missing_required_field",
                    level=RiskLevel.medium,
                    title=f"Missing required field: {field}",
                    detail=f"{policy.get('display_name')} usually needs {field} before publishing.",
                    suggestion=f"Ask supplier for {field} and add it to the source data.",
                )
            )

        prohibited_terms = _find_terms(combined, policy.get("prohibited_terms", []))
        for term in prohibited_terms:
            issues.append(
                ComplianceIssue(
                    code="prohibited_term",
                    level=RiskLevel.high,
                    title=f"Potential prohibited claim: {term}",
                    detail=f"The term '{term}' can trigger marketplace review or rejection.",
                    suggestion="Remove or replace the claim with specific, verifiable product facts.",
                    evidence=term,
                )
            )

        certifications_needed = _required_certifications(facts, policy)
        missing_certs = [
            cert
            for cert in certifications_needed
            if not any(_cert_matches(cert, existing) for existing in facts.certifications)
        ]
        for cert in missing_certs:
            issues.append(
                ComplianceIssue(
                    code="missing_certification",
                    level=RiskLevel.high if facts.category in {"electronics", "battery", "toy"} else RiskLevel.medium,
                    title=f"Certification may be required: {cert}",
                    detail=f"Category '{facts.category}' may require {cert} documentation on {policy.get('display_name')}.",
                    suggestion="Upload the certificate or confirm whether the product is exempt before publishing.",
                    evidence=facts.category,
                )
            )

        brand_issues = _brand_risk_issues(facts, policy)
        issues.extend(brand_issues)
        issues.extend(_category_mismatch_issues(facts, combined))

        risk_score = min(100, sum(SEVERITY_POINTS[issue.level] for issue in issues))
        category_fit = "pass"
        if any(issue.level == RiskLevel.high for issue in issues):
            category_fit = "blocked_until_review"
        elif issues:
            category_fit = "needs_review"

        return ComplianceReport(
            platform=platform,
            platform_name=str(policy.get("display_name", platform.value)),
            category_fit=category_fit,
            risk_score=risk_score,
            issues=issues,
            required_fields=required,
            missing_required_fields=missing,
            certifications_needed=certifications_needed,
            prohibited_terms_found=prohibited_terms,
            policy_summary=str(policy.get("policy_notes", "")),
        )


def _fact_missing(facts: ProductFacts, field: str) -> bool:
    if field == "condition":
        return "condition" not in {key.casefold() for key in facts.specs}
    value = getattr(facts, field, None)
    return value in (None, "", [], {})


def _facts_to_text(facts: ProductFacts) -> str:
    values: list[str] = [
        facts.product_name,
        facts.brand,
        facts.category,
        facts.dimensions,
        facts.weight,
        " ".join(facts.materials),
        " ".join(facts.compatible_with),
        " ".join(facts.package_includes),
        " ".join(facts.certifications),
    ]
    values.extend(f"{key}: {value}" for key, value in facts.specs.items())
    return "\n".join(value for value in values if value)


def _find_terms(text: str, terms: list[str]) -> list[str]:
    return dedupe_keep_order(term for term in terms if contains_term(text, term))


def _required_certifications(facts: ProductFacts, policy: dict[str, Any]) -> list[str]:
    requirements = policy.get("category_requirements", {})
    needed: list[str] = []
    candidates = {facts.category}
    haystack = " ".join(
        [
            facts.product_name,
            facts.category,
            " ".join(facts.materials),
            " ".join(facts.use_cases),
            " ".join(facts.warnings),
        ]
    ).casefold()
    if "battery" in haystack or "lithium" in haystack or "电池" in haystack:
        candidates.add("battery")
    if "kids" in haystack or "children" in haystack or "toy" in haystack:
        candidates.add("toy")
    if "food" in haystack or "cup" in haystack or "bottle" in haystack:
        candidates.add("food_contact")
    for category in candidates:
        needed.extend(requirements.get(category, []))
    return dedupe_keep_order(needed)


def _cert_matches(required: str, existing: str) -> bool:
    required_norm = re.sub(r"[^a-z0-9]", "", required.casefold())
    existing_norm = re.sub(r"[^a-z0-9]", "", existing.casefold())
    return required_norm in existing_norm or existing_norm in required_norm


def _brand_risk_issues(facts: ProductFacts, policy: dict[str, Any]) -> list[ComplianceIssue]:
    issues: list[ComplianceIssue] = []
    restricted = policy.get("restricted_brand_terms", [])
    mentioned = dedupe_keep_order(
        brand
        for brand in restricted
        if contains_term(" ".join([facts.product_name, facts.brand, " ".join(facts.compatible_with)]), brand)
    )
    own_brand = facts.brand.casefold()
    for brand in mentioned:
        if own_brand and brand.casefold() == own_brand:
            continue
        level = RiskLevel.medium if facts.compatible_with else RiskLevel.high
        issues.append(
            ComplianceIssue(
                code="brand_or_ip_risk",
                level=level,
                title=f"Brand/IP wording needs review: {brand}",
                detail=f"'{brand}' is a protected brand term. Unsupported affiliation or logo use may cause rejection.",
                suggestion="Use 'compatible with' wording only when true, avoid logos, and keep authorization proof if using the brand as the product brand.",
                evidence=brand,
            )
        )
    return issues


def _category_mismatch_issues(facts: ProductFacts, combined: str) -> list[ComplianceIssue]:
    if not facts.category or facts.category == "general":
        return [
            ComplianceIssue(
                code="category_unclear",
                level=RiskLevel.low,
                title="Category is unclear",
                detail="The source material does not clearly indicate a marketplace category.",
                suggestion="Choose the most specific platform category and add category-specific attributes.",
            )
        ]
    if facts.category == "medical" and not re.search(r"medical|therapy|诊断|医疗", combined, flags=re.IGNORECASE):
        return [
            ComplianceIssue(
                code="category_mismatch",
                level=RiskLevel.medium,
                title="Medical category signal is weak",
                detail="The item appears to use medical wording but supporting product evidence is limited.",
                suggestion="Confirm category and remove medical claims unless documentation supports them.",
            )
        ]
    return []

