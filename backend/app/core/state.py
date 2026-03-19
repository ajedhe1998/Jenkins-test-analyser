from app.models.schemas import AnalyzeResponse


class AnalysisState:
    latest: AnalyzeResponse | None = None


analysis_state = AnalysisState()
