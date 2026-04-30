from __future__ import annotations

import re

from app.file_parser import merge_asset_text
from app.llm import LLMClient
from app.models import ProductFacts, UploadedAsset
from app.utils import compact_whitespace, dedupe_keep_order, schema_for


FIELD_ALIASES = {
    "product_name": ["product name", "title", "name", "商品名称", "品名", "标题"],
    "brand": ["brand", "品牌", "商标"],
    "category": ["category", "类目", "分类"],
    "materials": ["material", "materials", "材质", "材料", "fabric", "composition"],
    "dimensions": ["size", "dimensions", "dimension", "尺寸", "规格", "length"],
    "weight": ["weight", "重量", "净重", "gross weight"],
    "colors": ["color", "colour", "颜色"],
    "compatible_with": ["compatible", "compatibility", "适配", "适用于"],
    "package_includes": ["package", "package includes", "packing list", "包装", "清单", "包含"],
    "certifications": ["certification", "certificate", "认证", "证书", "compliance"],
}

MATERIAL_KEYWORDS = [
    "stainless steel",
    "aluminum",
    "silicone",
    "cotton",
    "polyester",
    "nylon",
    "plastic",
    "ABS",
    "PVC",
    "TPU",
    "glass",
    "ceramic",
    "bamboo",
    "wood",
    "leather",
    "不锈钢",
    "硅胶",
    "棉",
    "涤纶",
    "尼龙",
    "塑料",
    "玻璃",
]

COLOR_KEYWORDS = [
    "black",
    "white",
    "red",
    "blue",
    "green",
    "yellow",
    "silver",
    "gray",
    "grey",
    "pink",
    "transparent",
    "黑",
    "白",
    "红",
    "蓝",
    "绿",
    "银",
    "灰",
    "粉",
    "透明",
]

CERTIFICATION_PATTERN = re.compile(
    r"\b(CE|FCC|RoHS|REACH|LFGB|CPSIA|CPC|ASTM\s?F963|FDA(?:\sfood\scontact)?|UL|ETL|MSDS|UN38\.3|CA65|Prop\s?65)\b",
    flags=re.IGNORECASE,
)

CATEGORY_KEYWORDS = {
    "electronics": ["charger", "cable", "adapter", "bluetooth", "led", "usb", "electronic", "电源", "充电", "蓝牙"],
    "battery": ["battery", "power bank", "lithium", "电池", "锂电"],
    "toy": ["toy", "children", "kids", "儿童", "玩具"],
    "baby": ["baby", "infant", "婴儿", "宝宝"],
    "food_contact": ["cup", "bottle", "spoon", "plate", "kitchen", "food", "drink", "餐具", "杯", "厨房"],
    "cosmetic": ["cream", "serum", "makeup", "cosmetic", "skin", "护肤", "化妆"],
    "textile": ["shirt", "pants", "fabric", "socks", "dress", "服装", "面料"],
    "medical": ["medical", "therapy", "pain relief", "diagnostic", "医疗", "治疗"],
    "home": ["organizer", "storage", "decor", "lamp", "home", "收纳", "家居"],
}


class InformationExtractionAgent:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient()

    async def run(self, assets: list[UploadedAsset], notes: str = "") -> ProductFacts:
        source_text = merge_asset_text(assets, notes)
        llm_result = await self.llm.structured_json(
            name="product_facts",
            system=(
                "You extract ecommerce product facts from supplier files and images. "
                "Return only verifiable facts; keep unknown fields empty; do not invent certifications."
            ),
            prompt=(
                "Extract product facts for cross-border ecommerce listing. "
                "Use concise values and include evidence snippets.\n\n"
                f"Supplier text and user notes:\n{source_text[:12000]}"
            ),
            schema=schema_for(ProductFacts),
            assets=assets,
        )
        if llm_result:
            try:
                facts = ProductFacts(**llm_result)
                return _post_process(facts, source_text, assets)
            except Exception:
                pass

        return _post_process(_heuristic_extract(source_text, assets), source_text, assets)


def _heuristic_extract(source_text: str, assets: list[UploadedAsset]) -> ProductFacts:
    lower = source_text.lower()
    facts = ProductFacts()
    facts.product_name = _first_value(source_text, FIELD_ALIASES["product_name"])
    facts.brand = _first_value(source_text, FIELD_ALIASES["brand"])
    facts.category = _first_value(source_text, FIELD_ALIASES["category"])
    facts.dimensions = _first_value(source_text, FIELD_ALIASES["dimensions"]) or _first_match(
        source_text,
        r"\b\d+(?:\.\d+)?\s?(?:cm|mm|in|inch|inches|m)\s?[x×*]\s?\d+(?:\.\d+)?\s?(?:cm|mm|in|inch|inches|m)(?:\s?[x×*]\s?\d+(?:\.\d+)?\s?(?:cm|mm|in|inch|inches|m))?",
    )
    facts.weight = _first_value(source_text, FIELD_ALIASES["weight"]) or _first_match(
        source_text,
        r"\b\d+(?:\.\d+)?\s?(?:g|kg|lb|lbs|oz)\b",
    )

    material_value = _first_value(source_text, FIELD_ALIASES["materials"])
    facts.materials = dedupe_keep_order(_split_values(material_value) + _keywords_found(source_text, MATERIAL_KEYWORDS))

    color_value = _first_value(source_text, FIELD_ALIASES["colors"])
    facts.colors = dedupe_keep_order(_split_values(color_value) + _keywords_found(source_text, COLOR_KEYWORDS))

    facts.compatible_with = dedupe_keep_order(_split_values(_first_value(source_text, FIELD_ALIASES["compatible_with"])))
    facts.package_includes = dedupe_keep_order(_split_values(_first_value(source_text, FIELD_ALIASES["package_includes"])))
    facts.certifications = dedupe_keep_order(
        _split_values(_first_value(source_text, FIELD_ALIASES["certifications"]))
        + [match.group(1).upper().replace(" ", "") for match in CERTIFICATION_PATTERN.finditer(source_text)]
    )

    facts.specs = _extract_specs(source_text)
    if not facts.product_name:
        facts.product_name = _infer_name_from_assets(assets)
    if not facts.category:
        facts.category = _classify_category(lower)
    facts.use_cases = _infer_use_cases(lower, facts.category)
    facts.warnings = _extract_warning_lines(source_text)
    facts.evidence = _evidence_lines(source_text)
    return facts


def _post_process(facts: ProductFacts, source_text: str, assets: list[UploadedAsset]) -> ProductFacts:
    if not facts.product_name:
        facts.product_name = _infer_name_from_assets(assets)
    if not facts.category:
        facts.category = _classify_category(source_text.lower())
    facts.materials = dedupe_keep_order(facts.materials)
    facts.colors = dedupe_keep_order(facts.colors)
    facts.compatible_with = dedupe_keep_order(facts.compatible_with)
    facts.package_includes = dedupe_keep_order(facts.package_includes)
    facts.certifications = dedupe_keep_order(facts.certifications)
    facts.use_cases = dedupe_keep_order(facts.use_cases or _infer_use_cases(source_text.lower(), facts.category))
    facts.evidence = dedupe_keep_order((facts.evidence or []) + _evidence_lines(source_text))[:10]

    important_fields = [
        "product_name",
        "brand",
        "category",
        "materials",
        "dimensions",
        "weight",
        "package_includes",
        "certifications",
    ]
    facts.missing_fields = [
        field
        for field in important_fields
        if not getattr(facts, field) or getattr(facts, field) == []
    ]
    present = len(important_fields) - len(facts.missing_fields)
    facts.source_confidence = round(min(0.95, 0.2 + present / len(important_fields) * 0.75), 2)
    return facts


def _first_value(text: str, aliases: list[str]) -> str:
    for line in text.splitlines():
        clean = compact_whitespace(line)
        if not clean:
            continue
        tokens = [compact_whitespace(token) for token in re.split(r"\s*[|:：]\s*", clean) if compact_whitespace(token)]
        if len(tokens) >= 2:
            key = tokens[0].casefold()
            if any(alias.casefold() in key for alias in aliases):
                return tokens[1]
        for alias in aliases:
            match = re.search(rf"{re.escape(alias)}\s*[:：]\s*(.+)", clean, flags=re.IGNORECASE)
            if match:
                return compact_whitespace(match.group(1))
    return ""


def _first_match(text: str, pattern: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return match.group(0) if match else ""


def _split_values(value: str) -> list[str]:
    if not value:
        return []
    return [
        compact_whitespace(part)
        for part in re.split(r"[,;/，、\n]+", value)
        if compact_whitespace(part)
    ]


def _keywords_found(text: str, keywords: list[str]) -> list[str]:
    lower = text.casefold()
    return [keyword for keyword in keywords if keyword.casefold() in lower]


def _extract_specs(text: str) -> dict[str, str]:
    specs: dict[str, str] = {}
    allowed = [
        "model",
        "sku",
        "capacity",
        "voltage",
        "power",
        "size",
        "dimension",
        "material",
        "型号",
        "容量",
        "功率",
        "电压",
        "尺寸",
    ]
    for line in text.splitlines():
        tokens = [compact_whitespace(token) for token in re.split(r"\s*[|:：]\s*", line) if compact_whitespace(token)]
        if len(tokens) >= 2:
            key = tokens[0]
            if any(alias in key.casefold() for alias in allowed):
                specs[key[:40]] = tokens[1][:120]
    return specs


def _classify_category(lower_text: str) -> str:
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword.casefold() in lower_text for keyword in keywords):
            return category
    return "general"


def _infer_use_cases(lower_text: str, category: str) -> list[str]:
    use_cases = []
    if category == "electronics":
        use_cases.append("daily charging and device setup")
    if category == "food_contact":
        use_cases.append("home kitchen and drinkware use")
    if category == "home":
        use_cases.append("home organization and everyday storage")
    if "travel" in lower_text or "旅行" in lower_text:
        use_cases.append("travel")
    if "outdoor" in lower_text or "户外" in lower_text:
        use_cases.append("outdoor use")
    return use_cases


def _extract_warning_lines(text: str) -> list[str]:
    return [
        compact_whitespace(line)
        for line in text.splitlines()
        if re.search(r"warning|caution|注意|警告|not for|keep away", line, flags=re.IGNORECASE)
    ][:6]


def _evidence_lines(text: str) -> list[str]:
    lines = [compact_whitespace(line) for line in text.splitlines()]
    useful = [
        line
        for line in lines
        if line and any(alias in line.casefold() for aliases in FIELD_ALIASES.values() for alias in aliases)
    ]
    return useful[:8]


def _infer_name_from_assets(assets: list[UploadedAsset]) -> str:
    for asset in assets:
        stem = re.sub(r"[_-]+", " ", asset.filename.rsplit(".", 1)[0])
        stem = compact_whitespace(stem)
        if stem and stem.lower() not in {"image", "document", "supplier"}:
            return stem[:80].title()
    return "Untitled Product"
