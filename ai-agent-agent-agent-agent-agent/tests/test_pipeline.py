import pytest

from app.models import AnalyzePayload, TargetPlatform, UploadedAsset
from app.orchestrator import ListingComplianceOrchestrator


@pytest.mark.asyncio
async def test_pipeline_generates_listing_and_compliance_report():
    payload = AnalyzePayload(
        platform=TargetPlatform.amazon_us,
        locales=["en-US", "zh-CN"],
        target_audience="commuters and outdoor shoppers",
        notes="\n".join(
            [
                "Product Name: Stainless Steel Insulated Travel Tumbler",
                "Brand: Northpeak Home",
                "Category: food_contact",
                "Material: 304 stainless steel, BPA-free PP lid, silicone seal",
                "Dimensions: 8.2 x 8.2 x 20.5 cm",
                "Weight: 320 g",
                "Color: matte black, silver",
                "Package Includes: 1 tumbler, 1 lid, 1 straw, 1 cleaning brush",
                "Certification: LFGB, FDA food contact",
            ]
        ),
        assets=[],
    )

    result = await ListingComplianceOrchestrator().run(payload)

    assert result.facts.product_name == "Stainless Steel Insulated Travel Tumbler"
    assert result.facts.category == "food_contact"
    assert len(result.listings) == 2
    assert all(len(listing.bullets) == 5 for listing in result.listings)
    assert result.compliance.platform == TargetPlatform.amazon_us
    assert result.qa.score > 50


@pytest.mark.asyncio
async def test_pipeline_flags_prohibited_terms_and_missing_certifications():
    payload = AnalyzePayload(
        platform=TargetPlatform.amazon_us,
        locales=["en-US"],
        notes="\n".join(
            [
                "Product Name: Kids LED Toy With Lithium Battery",
                "Brand: BrightFun",
                "Category: toy",
                "Material: ABS plastic",
                "Dimensions: 12 x 8 x 5 cm",
                "Package Includes: toy, USB cable",
                "Claim: 100% safe and best in the world",
            ]
        ),
        assets=[],
    )

    result = await ListingComplianceOrchestrator().run(payload)
    codes = {issue.code for issue in result.compliance.issues}

    assert "prohibited_term" in codes
    assert "missing_certification" in codes
    assert result.qa.status in {"needs_review", "blocked"}


def test_uploaded_asset_model_accepts_supplier_text():
    asset = UploadedAsset(
        filename="supplier.txt",
        mime_type="text/plain",
        kind="text",
        extracted_text="Material: silicone\nDimensions: 10 x 5 cm",
    )

    assert asset.filename == "supplier.txt"
    assert "silicone" in asset.extracted_text
