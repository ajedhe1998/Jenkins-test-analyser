from app.core.exceptions import EmptyFailuresError
from app.models.schemas import AnalysisItem, AnalyzeResponse, BuildReport, PipelineSummary
from app.services.ai_service import AIService
from app.services.parser_service import ParserService


class AnalysisService:
    def __init__(self) -> None:
        self.parser = ParserService()
        self.ai = AIService()

    async def analyze_report(
        self,
        report: object,
        source: str,
        pipeline_name: str | None = None,
        pipeline_url: str | None = None,
        build_number: int | None = None,
        build_url: str | None = None,
    ) -> AnalyzeResponse:
        failures = self.parser.extract_failed_scenarios(report)

        analyses: list[AnalysisItem] = []
        for failure in failures:
            ai_result = await self.ai.analyze_failure(failure)
            analyses.append(
                AnalysisItem(
                    pipeline_name=pipeline_name,
                    pipeline_url=pipeline_url,
                    build_number=build_number,
                    build_url=build_url,
                    feature_name=failure.feature_name,
                    scenario_name=failure.scenario_name,
                    failed_step=failure.failed_step,
                    error_message=failure.error_message,
                    root_cause=ai_result.root_cause,
                    category=ai_result.category,
                    fix_suggestion=ai_result.fix_suggestion,
                    confidence=ai_result.confidence,
                )
            )

        summary = PipelineSummary(
            pipeline_name=pipeline_name or "manual",
            pipeline_url=pipeline_url,
            total_builds=1,
            total_failures=len(analyses),
        )
        return AnalyzeResponse(
            source=source,
            total_builds=1,
            total_failures=len(analyses),
            analyses=analyses,
            pipeline_summaries=[summary],
        )

    async def analyze_build_reports(self, build_reports: list[BuildReport], source: str) -> AnalyzeResponse:
        analyses: list[AnalysisItem] = []
        pipeline_totals: dict[str, PipelineSummary] = {}

        for build_report in build_reports:
            pipeline_key = build_report.pipeline_name or "unknown-pipeline"
            if pipeline_key not in pipeline_totals:
                pipeline_totals[pipeline_key] = PipelineSummary(
                    pipeline_name=pipeline_key,
                    pipeline_url=build_report.pipeline_url,
                    total_builds=0,
                    total_failures=0,
                )
            pipeline_totals[pipeline_key].total_builds += 1

            try:
                failures = self.parser.extract_failed_scenarios(build_report.report)
            except EmptyFailuresError:
                continue

            for failure in failures:
                ai_result = await self.ai.analyze_failure(failure)
                analyses.append(
                    AnalysisItem(
                    pipeline_name=build_report.pipeline_name,
                    pipeline_url=build_report.pipeline_url,
                    build_number=build_report.build_number,
                    build_url=build_report.build_url,
                    feature_name=failure.feature_name,
                        scenario_name=failure.scenario_name,
                        failed_step=failure.failed_step,
                        error_message=failure.error_message,
                        root_cause=ai_result.root_cause,
                        category=ai_result.category,
                        fix_suggestion=ai_result.fix_suggestion,
                        confidence=ai_result.confidence,
                    )
                )
                pipeline_totals[pipeline_key].total_failures += 1

        if not analyses:
            raise EmptyFailuresError("No failed scenarios found in today's Jenkins builds.")

        return AnalyzeResponse(
            source=source,
            total_builds=len(build_reports),
            total_failures=len(analyses),
            analyses=analyses,
            pipeline_summaries=sorted(pipeline_totals.values(), key=lambda item: item.pipeline_name.lower()),
        )
