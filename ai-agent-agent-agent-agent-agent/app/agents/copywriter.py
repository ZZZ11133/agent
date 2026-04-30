from __future__ import annotations

import html
import re

from app.llm import LLMClient
from app.models import ComplianceReport, ListingCopy, ProductFacts
from app.policies import get_policy
from app.utils import compact_whitespace, dedupe_keep_order, normalize_locale, schema_for, truncate


LOCALE_LABELS = {
    "en-US": {
        "durable": "Durable",
        "design": "Practical design",
        "fit": "Ready for everyday use",
        "package": "Complete package",
        "care": "Easy to maintain",
        "description": "Product details",
    },
    "zh-CN": {
        "durable": "耐用材质",
        "design": "实用设计",
        "fit": "适合日常使用",
        "package": "包装清单完整",
        "care": "易于维护",
        "description": "商品详情",
    },
    "es-ES": {
        "durable": "Material duradero",
        "design": "Diseño práctico",
        "fit": "Listo para el uso diario",
        "package": "Paquete completo",
        "care": "Fácil de mantener",
        "description": "Detalles del producto",
    },
    "de-DE": {
        "durable": "Robustes Material",
        "design": "Praktisches Design",
        "fit": "Bereit für den Alltag",
        "package": "Vollständiger Lieferumfang",
        "care": "Einfach zu pflegen",
        "description": "Produktdetails",
    },
    "fr-FR": {
        "durable": "Matériau durable",
        "design": "Conception pratique",
        "fit": "Prêt pour un usage quotidien",
        "package": "Contenu complet",
        "care": "Facile à entretenir",
        "description": "Détails du produit",
    },
}


class CopyGenerationAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient()

    async def run(
        self,
        facts: ProductFacts,
        compliance: ComplianceReport,
        locale: str,
        target_audience: str = "general ecommerce shopper",
    ) -> ListingCopy:
        locale = normalize_locale(locale)
        policy = get_policy(compliance.platform)
        blocked_terms = compliance.prohibited_terms_found + list(policy.get("prohibited_terms", []))
        llm_result = await self.llm.structured_json(
            name=f"listing_copy_{locale.replace('-', '_')}",
            system=(
                "You write compliant ecommerce listing copy. Avoid prohibited terms, unsupported claims, "
                "fake certifications, and brand affiliation claims. Return JSON only."
            ),
            prompt=(
                f"Marketplace: {compliance.platform_name}\n"
                f"Locale: {locale}\n"
                f"Audience: {target_audience}\n"
                f"Title limit: {policy.get('title_max_chars', 160)} chars\n"
                f"Product facts:\n{facts.model_dump_json(indent=2)}\n\n"
                f"Compliance issues to respect:\n{compliance.model_dump_json(indent=2)}\n\n"
                "Generate a marketplace title, exactly five bullets, HTML description, search terms, "
                "backend keywords, and attributes. Use only supported facts."
            ),
            schema=schema_for(ListingCopy),
        )
        if llm_result:
            try:
                copy = ListingCopy(**llm_result)
                copy.locale = locale
                return _sanitize_copy(copy, blocked_terms, int(policy.get("title_max_chars", 160)))
            except Exception:
                pass

        copy = _template_copy(facts, compliance, locale, target_audience)
        return _sanitize_copy(copy, blocked_terms, int(policy.get("title_max_chars", 160)))


def _template_copy(
    facts: ProductFacts,
    compliance: ComplianceReport,
    locale: str,
    target_audience: str,
) -> ListingCopy:
    labels = LOCALE_LABELS.get(locale, LOCALE_LABELS["en-US"])
    material = ", ".join(facts.materials[:3]) or "selected materials"
    color = ", ".join(facts.colors[:3])
    size = facts.dimensions or facts.specs.get("Size") or facts.specs.get("size") or ""
    category = facts.category.replace("_", " ")
    base_name = facts.product_name or f"{category.title()} Product"

    descriptors = dedupe_keep_order([material, size, color, category])
    title = " ".join([base_name] + [item for item in descriptors if item])

    package = ", ".join(facts.package_includes) or "product and standard packaging"
    use_case = ", ".join(facts.use_cases) or target_audience
    compatibility = ", ".join(facts.compatible_with)

    bullets = [
        f"{labels['durable']}: made with {material} for dependable daily use.",
        f"{labels['design']}: {base_name} is sized for {use_case}.",
        f"{labels['fit']}: {('compatible with ' + compatibility) if compatibility else 'suitable for common ecommerce use cases'}.",
        f"{labels['package']}: includes {package}.",
        f"{labels['care']}: review dimensions, material, and local requirements before purchase.",
    ]

    if locale == "zh-CN":
        bullets = [
            f"{labels['durable']}：采用{material}，适合稳定的日常使用。",
            f"{labels['design']}：{base_name}，适用于{use_case}。",
            f"{labels['fit']}：{('适配 ' + compatibility) if compatibility else '适合常见跨境电商使用场景'}。",
            f"{labels['package']}：包含{package}。",
            f"{labels['care']}：下单前请核对尺寸、材质与当地合规要求。",
        ]

    description_items = [
        f"<p><strong>{html.escape(labels['description'])}</strong></p>",
        "<ul>",
        f"<li>{html.escape(base_name)}</li>",
        f"<li>{html.escape('Material: ' + material)}</li>",
    ]
    if size:
        description_items.append(f"<li>{html.escape('Size: ' + size)}</li>")
    if facts.weight:
        description_items.append(f"<li>{html.escape('Weight: ' + facts.weight)}</li>")
    if facts.certifications:
        description_items.append(f"<li>{html.escape('Supplier documents: ' + ', '.join(facts.certifications))}</li>")
    description_items.append("</ul>")

    keywords = dedupe_keep_order(
        [
            base_name,
            category,
            material,
            color,
            "cross border ecommerce",
            "daily use",
        ]
    )
    attributes = {
        "Brand": facts.brand or "Unbranded",
        "Category": facts.category or "general",
        "Material": material,
        "Dimensions": size or "See supplier specification",
        "Package Includes": package,
    }

    return ListingCopy(
        locale=locale,
        title=title,
        bullets=bullets,
        description_html="\n".join(description_items),
        search_terms=keywords[:12],
        backend_keywords=keywords[:20],
        attributes=attributes,
        tone_notes=f"Generated conservatively for {compliance.platform_name}; compliance status: {compliance.category_fit}.",
    )


def _sanitize_copy(copy: ListingCopy, blocked_terms: list[str], title_limit: int) -> ListingCopy:
    copy.title = truncate(_remove_terms(copy.title, blocked_terms), title_limit)
    copy.bullets = [truncate(_remove_terms(bullet, blocked_terms), 500) for bullet in copy.bullets[:5]]
    while len(copy.bullets) < 5:
        copy.bullets.append("Confirm product specifications and marketplace requirements before publishing.")
    copy.description_html = _remove_terms(copy.description_html, blocked_terms)
    copy.search_terms = dedupe_keep_order(_remove_terms(term, blocked_terms) for term in copy.search_terms)[:20]
    copy.backend_keywords = dedupe_keep_order(_remove_terms(term, blocked_terms) for term in copy.backend_keywords)[:40]
    copy.attributes = {
        compact_whitespace(key): compact_whitespace(_remove_terms(value, blocked_terms))
        for key, value in copy.attributes.items()
        if compact_whitespace(value)
    }
    return copy


def _remove_terms(text: str, terms: list[str]) -> str:
    cleaned = text or ""
    for term in terms:
        if not term:
            continue
        cleaned = re.sub(re.escape(term), "", cleaned, flags=re.IGNORECASE)
    return compact_whitespace(cleaned)
