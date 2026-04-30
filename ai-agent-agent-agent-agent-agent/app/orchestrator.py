from __future__ import annotations

import time

from app.agents.copywriter import CopyGenerationAgent
from app.agents.extractor import InformationExtractionAgent
from app.agents.qa import QualityControlAgent
from app.agents.rules import RuleUnderstandingAgent
from app.llm import LLMClient
from app.models import AgentTraceStep, AnalyzePayload, PipelineResult
from app.utils import normalize_locale


class ListingComplianceOrchestrator:
    def __init__(self) -> None:
        llm = LLMClient()
        self.extractor = InformationExtractionAgent(llm)
        self.rules = RuleUnderstandingAgent()
        self.copywriter = CopyGenerationAgent(llm)
        self.qa = QualityControlAgent()

    async def run(self, payload: AnalyzePayload) -> PipelineResult:
        trace: list[AgentTraceStep] = []

        start = time.perf_counter()
        facts = await self.extractor.run(payload.assets, payload.notes)
        trace.append(
            AgentTraceStep(
                agent="InformationExtractionAgent",
                summary=f"Extracted {len(facts.materials)} material(s), category '{facts.category}', confidence {facts.source_confidence}.",
                duration_ms=_elapsed_ms(start),
            )
        )

        start = time.perf_counter()
        compliance = self.rules.run(facts, payload.platform, payload.assets, payload.notes)
        trace.append(
            AgentTraceStep(
                agent="RuleUnderstandingAgent",
                summary=f"Found {len(compliance.issues)} compliance issue(s), risk score {compliance.risk_score}.",
                duration_ms=_elapsed_ms(start),
            )
        )

        listings = []
        locales = [normalize_locale(locale) for locale in payload.locales] or ["en-US"]
        for locale in dict.fromkeys(locales):
            start = time.perf_counter()
            listings.append(
                await self.copywriter.run(
                    facts,
                    compliance,
                    locale,
                    payload.target_audience,
                )
            )
            trace.append(
                AgentTraceStep(
                    agent="CopyGenerationAgent",
                    summary=f"Generated listing copy for {locale}.",
                    duration_ms=_elapsed_ms(start),
                )
            )

        start = time.perf_counter()
        qa = self.qa.run(facts, compliance, listings)
        trace.append(
            AgentTraceStep(
                agent="QualityControlAgent",
                summary=f"QA status {qa.status}, score {qa.score}.",
                duration_ms=_elapsed_ms(start),
            )
        )

        return PipelineResult(
            facts=facts,
            compliance=compliance,
            listings=listings,
            qa=qa,
            agent_trace=trace,
        )


def _elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)

