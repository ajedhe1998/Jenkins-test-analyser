from fastapi import APIRouter, HTTPException, status

from app.core.exceptions import AIAnalysisError, EmptyFailuresError, InvalidReportFormatError, JenkinsReportNotFoundError
from app.core.state import analysis_state
from app.models.schemas import AnalyzeReportRequest, AnalyzeResponse, AnalyzeTodayRequest, ErrorResponse, PipelinesResponse
from app.services.analysis_service import AnalysisService
from app.services.jenkins_service import JenkinsService

router = APIRouter()
analysis_service = AnalysisService()
jenkins_service = JenkinsService()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/pipelines", response_model=PipelinesResponse, responses={404: {"model": ErrorResponse}})
async def list_pipelines() -> PipelinesResponse:
    try:
        pipelines = jenkins_service.get_configured_pipelines()
        return PipelinesResponse(pipelines=pipelines)
    except JenkinsReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidReportFormatError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post(
    "/analyze-latest",
    response_model=AnalyzeResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def analyze_latest() -> AnalyzeResponse:
    try:
        latest_build = await jenkins_service.fetch_latest_build_report()
        result = await analysis_service.analyze_report(
            report=latest_build.report,
            source="jenkins-latest",
            pipeline_name=latest_build.pipeline_name,
            pipeline_url=latest_build.pipeline_url,
            build_number=latest_build.build_number,
            build_url=latest_build.build_url,
        )
        analysis_state.latest = result
        return result
    except JenkinsReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidReportFormatError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyFailuresError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except AIAnalysisError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post(
    "/analyze-today",
    response_model=AnalyzeResponse,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def analyze_today(payload: AnalyzeTodayRequest | None = None) -> AnalyzeResponse:
    try:
        pipelines = payload.pipelines if payload else []
        today_build_reports = await jenkins_service.fetch_today_build_reports(pipelines=pipelines)
        result = await analysis_service.analyze_build_reports(
            build_reports=today_build_reports,
            source="jenkins-today",
        )
        analysis_state.latest = result
        return result
    except JenkinsReportNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidReportFormatError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyFailuresError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except AIAnalysisError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post(
    "/analyze-report",
    response_model=AnalyzeResponse,
    responses={422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
async def analyze_report(payload: AnalyzeReportRequest) -> AnalyzeResponse:
    try:
        result = await analysis_service.analyze_report(report=payload.report, source="manual")
        analysis_state.latest = result
        return result
    except InvalidReportFormatError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except EmptyFailuresError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except AIAnalysisError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get(
    "/analysis/latest",
    response_model=AnalyzeResponse,
    responses={404: {"model": ErrorResponse}},
)
async def latest_analysis() -> AnalyzeResponse:
    if analysis_state.latest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No analysis available yet.")
    return analysis_state.latest
