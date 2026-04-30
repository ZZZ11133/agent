from __future__ import annotations

from app.models import ComplianceReport, ListingCopy, ProductFacts, QACheck, QAReport, RiskLevel
from app.policies import get_policy
from app.utils import contains_term, dedupe_keep_order


class QualityControlAgent:
    def run(
        self,
        facts: ProductFacts,
        compliance: ComplianceReport,
        listings: list[ListingCopy],
    ) -> QAReport:
        policy = get_policy(compliance.platform)
        checks: list[QACheck] = []
        suggestions: list[str] = []
        title_limit = int(policy.get("title_max_chars", 160))
        bullet_limit = int(policy.get("bullet_max_chars", 500))
        prohibited = list(policy.get("prohibited_terms", []))

        checks.append(
            QACheck(
                name="source_completeness",
                passed=facts.source_confidence >= 0.65 and not compliance.missing_required_fields,
                detail=(
                    "Source data is usable."
                    if facts.source_confidence >= 0.65 and not compliance.missing_required_fields
                    else f"Missing: {', '.join(compliance.missing_required_fields or facts.missing_fields)}"
                ),
            )
        )
        if compliance.missing_required_fields:
            suggestions.append("补齐平台必填字段后再发布，尤其是材质、尺寸、包装清单和认证文件。")

        high_issues = [issue for issue in compliance.issues if issue.level == RiskLevel.high]
        checks.append(
            QACheck(
                name="critical_policy_risk",
                passed=not high_issues,
                detail="No high-risk issue found." if not high_issues else f"{len(high_issues)} high-risk issue(s) need review.",
            )
        )
        suggestions.extend(issue.suggestion for issue in high_issues)

        for listing in listings:
            copy_text = " ".join([listing.title, *listing.bullets, listing.description_html])
            title_ok = 0 < len(listing.title) <= title_limit
            checks.append(
                QACheck(
                    name=f"title_length_{listing.locale}",
                    passed=title_ok,
                    detail=f"{len(listing.title)}/{title_limit} characters",
                )
            )
            if not title_ok:
                suggestions.append(f"{listing.locale} 标题需要控制在 {title_limit} 个字符以内，并保留核心关键词。")

            bullet_ok = len(listing.bullets) == 5 and all(0 < len(bullet) <= bullet_limit for bullet in listing.bullets)
            checks.append(
                QACheck(
                    name=f"five_bullets_{listing.locale}",
                    passed=bullet_ok,
                    detail="Five bullets are present." if bullet_ok else "Bullet count or length is not platform-ready.",
                )
            )
            if not bullet_ok:
                suggestions.append(f"{listing.locale} 五点描述需要正好 5 条，并避免超出平台长度限制。")

            found_terms = dedupe_keep_order(term for term in prohibited if contains_term(copy_text, term))
            checks.append(
                QACheck(
                    name=f"prohibited_terms_{listing.locale}",
                    passed=not found_terms,
                    detail="No prohibited terms found." if not found_terms else f"Found: {', '.join(found_terms)}",
                )
            )
            if found_terms:
                suggestions.append(f"{listing.locale} 文案仍包含敏感词：{', '.join(found_terms)}。")

            keyword_ok = len(set(term.casefold() for term in listing.search_terms)) == len(listing.search_terms)
            checks.append(
                QACheck(
                    name=f"keyword_uniqueness_{listing.locale}",
                    passed=keyword_ok,
                    detail="Search terms are deduplicated." if keyword_ok else "Search terms contain duplicates.",
                )
            )

        penalty = 0
        for check in checks:
            if not check.passed:
                penalty += 12
        penalty += compliance.risk_score // 4
        score = max(0, 100 - penalty)
        status = "pass"
        if high_issues or score < 70:
            status = "blocked"
        elif score < 86 or any(not check.passed for check in checks):
            status = "needs_review"

        return QAReport(
            status=status,
            score=score,
            checks=checks,
            revision_suggestions=dedupe_keep_order(suggestions)[:10],
        )

