from typing import Any

from pydantic import BaseModel, Field


class FailedScenario(BaseModel):
    feature_name: str
    scenario_name: str
    failed_step: str
    error_message: str
    line: int | None = None


class BuildReport(BaseModel):
    pipeline_name: str | None = None
    pipeline_url: str | None = None
    build_number: int | None = None
    build_url: str | None = None
    report: Any


class AnalysisPayload(BaseModel):
    root_cause: str
    category: str
    fix_suggestion: str
    confidence: float = Field(ge=0.0, le=1.0)


class AnalysisItem(BaseModel):
    pipeline_name: str | None = None
    pipeline_url: str | None = None
    build_number: int | None = None
    build_url: str | None = None
    feature_name: str
    scenario_name: str
    failed_step: str
    error_message: str
    root_cause: str
    category: str
    fix_suggestion: str
    confidence: float = Field(ge=0.0, le=1.0)


class PipelineSummary(BaseModel):
    pipeline_name: str
    pipeline_url: str | None = None
    total_builds: int = 0
    total_failures: int = 0


class PipelineConfig(BaseModel):
    name: str
    url: str


class AnalyzeReportRequest(BaseModel):
    report: Any


class AnalyzeTodayRequest(BaseModel):
    pipelines: list[str] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    source: str
    total_builds: int = 0
    total_failures: int
    analyses: list[AnalysisItem]
    pipeline_summaries: list[PipelineSummary] = Field(default_factory=list)


class PipelinesResponse(BaseModel):
    pipelines: list[PipelineConfig] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    detail: str
