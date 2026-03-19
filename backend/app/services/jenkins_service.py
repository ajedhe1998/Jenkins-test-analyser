from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

import httpx

from app.core.config import get_settings
from app.core.exceptions import InvalidReportFormatError, JenkinsReportNotFoundError
from app.models.schemas import BuildReport, PipelineConfig


class JenkinsService:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def fetch_latest_report(self) -> Any:
        latest = await self.fetch_latest_build_report()
        return latest.report

    async def fetch_latest_build_report(self) -> BuildReport:
        if self.settings.mock_jenkins_report_file:
            pipeline_name, pipeline_url = self._resolve_pipeline(self.settings.jenkins_job_name)
            return BuildReport(
                pipeline_name=pipeline_name,
                pipeline_url=pipeline_url,
                build_number=0,
                build_url="local://mock-report",
                report=self._load_local_mock(self.settings.mock_jenkins_report_file),
            )

        auth = None
        if self.settings.jenkins_username and self.settings.jenkins_api_token:
            auth = (self.settings.jenkins_username, self.settings.jenkins_api_token)

        pipeline_name, pipeline_url = self._resolve_pipeline(self.settings.jenkins_job_name)
        build_meta_url = f"{pipeline_url}/lastCompletedBuild/api/json"

        async with httpx.AsyncClient(timeout=20.0, verify=self.settings.jenkins_verify_ssl, auth=auth) as client:
            meta_resp = await client.get(build_meta_url)
            if meta_resp.status_code == 404:
                raise JenkinsReportNotFoundError("Latest Jenkins build metadata not found.")
            meta_resp.raise_for_status()

            try:
                metadata = meta_resp.json()
            except Exception as exc:
                raise InvalidReportFormatError("Invalid JSON in Jenkins build metadata.") from exc

            report_url = self._find_report_url(metadata)
            if report_url is None:
                raise JenkinsReportNotFoundError(
                    f"Cucumber report artifact '{self.settings.jenkins_report_path}' not found in latest build."
                )

            report_resp = await client.get(report_url)
            if report_resp.status_code == 404:
                raise JenkinsReportNotFoundError("Cucumber report artifact URL returned 404.")
            report_resp.raise_for_status()

            try:
                report = report_resp.json()
            except Exception as exc:
                raise InvalidReportFormatError("Invalid JSON in Jenkins cucumber report.") from exc

            return BuildReport(
                pipeline_name=pipeline_name,
                pipeline_url=pipeline_url,
                build_number=metadata.get("number") if isinstance(metadata.get("number"), int) else None,
                build_url=metadata.get("url") if isinstance(metadata.get("url"), str) else None,
                report=report,
            )

    async def fetch_today_build_reports(self, pipelines: list[str] | None = None) -> list[BuildReport]:
        normalized_pipelines = self._normalize_pipeline_inputs(pipelines)

        if self.settings.mock_jenkins_report_file:
            mock_report = self._load_local_mock(self.settings.mock_jenkins_report_file)
            return [
                BuildReport(
                    pipeline_name=pipeline.name,
                    pipeline_url=pipeline.url,
                    build_number=0,
                    build_url="local://mock-report",
                    report=mock_report,
                )
                for pipeline in normalized_pipelines
            ]

        auth = None
        if self.settings.jenkins_username and self.settings.jenkins_api_token:
            auth = (self.settings.jenkins_username, self.settings.jenkins_api_token)

        local_tz = datetime.now().astimezone().tzinfo
        today = datetime.now().astimezone().date()
        build_reports: list[BuildReport] = []
        failures: list[str] = []

        async with httpx.AsyncClient(timeout=30.0, verify=self.settings.jenkins_verify_ssl, auth=auth) as client:
            for pipeline in normalized_pipelines:
                pipeline_name = pipeline.name
                pipeline_url = pipeline.url
                builds_url = (
                    f"{pipeline_url}/api/json"
                    "?tree=builds[number,url,timestamp,building,artifacts[relativePath]]"
                )

                builds_resp = await client.get(builds_url)
                if builds_resp.status_code == 404:
                    failures.append(f"Pipeline not found: {pipeline_name}")
                    continue
                try:
                    builds_resp.raise_for_status()
                except Exception:
                    failures.append(f"Unable to fetch pipeline: {pipeline_name}")
                    continue

                try:
                    payload = builds_resp.json()
                except Exception as exc:
                    raise InvalidReportFormatError(
                        f"Invalid JSON in Jenkins builds response for pipeline '{pipeline_name}'."
                    ) from exc

                builds = payload.get("builds", [])
                if not isinstance(builds, list):
                    raise InvalidReportFormatError(
                        f"Jenkins builds response has invalid format for pipeline '{pipeline_name}'."
                    )

                # Jenkins returns latest builds first; process in ascending build order for stable UI.
                sorted_builds = sorted(
                    [build for build in builds if isinstance(build, dict)],
                    key=lambda item: item.get("number", 0),
                )

                for build in sorted_builds:
                    timestamp_ms = build.get("timestamp")
                    if not isinstance(timestamp_ms, int):
                        continue
                    if build.get("building") is True:
                        continue

                    build_date = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).astimezone(local_tz).date()
                    if build_date != today:
                        continue

                    report_url = self._find_report_url(build)
                    if report_url is None:
                        continue

                    report_resp = await client.get(report_url)
                    if report_resp.status_code == 404:
                        continue
                    report_resp.raise_for_status()

                    try:
                        report = report_resp.json()
                    except Exception as exc:
                        raise InvalidReportFormatError(
                            f"Invalid JSON in Jenkins cucumber report for pipeline '{pipeline_name}' build #{build.get('number')}."
                        ) from exc

                    build_reports.append(
                        BuildReport(
                            pipeline_name=pipeline_name,
                            pipeline_url=pipeline_url,
                            build_number=build.get("number") if isinstance(build.get("number"), int) else None,
                            build_url=build.get("url") if isinstance(build.get("url"), str) else None,
                            report=report,
                        )
                    )

        if not build_reports:
            if failures:
                raise JenkinsReportNotFoundError("; ".join(failures))
            raise JenkinsReportNotFoundError("No Jenkins builds with cucumber reports found for today.")

        return build_reports

    def get_configured_pipelines(self) -> list[PipelineConfig]:
        config_path = self._pipelines_config_file_path()
        if not config_path.exists():
            raise JenkinsReportNotFoundError(f"Pipelines config file not found: {config_path}")

        try:
            with config_path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except json.JSONDecodeError as exc:
            raise InvalidReportFormatError("Invalid JSON in pipelines config file.") from exc

        entries = payload.get("pipelines") if isinstance(payload, dict) else payload
        if not isinstance(entries, list):
            raise InvalidReportFormatError("Pipelines config must contain a 'pipelines' array.")

        configured: list[PipelineConfig] = []
        seen: set[str] = set()

        for entry in entries:
            if isinstance(entry, str):
                pipeline_name, pipeline_url = self._resolve_pipeline(entry)
            elif isinstance(entry, dict):
                raw_url = entry.get("url")
                raw_job = entry.get("job_name")
                raw_name = entry.get("name")

                if isinstance(raw_url, str) and raw_url.strip():
                    resolved_name, pipeline_url = self._resolve_pipeline(raw_url.strip())
                    pipeline_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else resolved_name
                elif isinstance(raw_job, str) and raw_job.strip():
                    resolved_name, pipeline_url = self._resolve_pipeline(raw_job.strip())
                    pipeline_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else resolved_name
                else:
                    continue
            else:
                continue

            key = pipeline_url.lower()
            if key in seen:
                continue
            seen.add(key)
            configured.append(PipelineConfig(name=pipeline_name, url=pipeline_url))

        if not configured:
            raise JenkinsReportNotFoundError("No valid pipelines found in pipelines config file.")

        return configured

    def _normalize_pipeline_inputs(self, pipelines: list[str] | None) -> list[PipelineConfig]:
        if pipelines:
            normalized: list[PipelineConfig] = []
            seen: set[str] = set()

            for item in pipelines:
                value = str(item).strip()
                if not value:
                    continue
                pipeline_name, pipeline_url = self._resolve_pipeline(value)
                key = pipeline_url.lower()
                if key in seen:
                    continue
                seen.add(key)
                normalized.append(PipelineConfig(name=pipeline_name, url=pipeline_url))

            if normalized:
                return normalized

        return self.get_configured_pipelines()

    def _resolve_pipeline(self, value: str) -> tuple[str, str]:
        candidate = value.strip()
        if candidate.startswith("http://") or candidate.startswith("https://"):
            pipeline_url = candidate.rstrip("/")
            pipeline_name = self._extract_pipeline_name_from_url(pipeline_url)
            return pipeline_name, pipeline_url

        pipeline_name = candidate.strip("/")
        path = self._build_job_path(pipeline_name)
        pipeline_url = f"{self.settings.jenkins_base_url.rstrip('/')}/{path}"
        return pipeline_name, pipeline_url

    @staticmethod
    def _extract_pipeline_name_from_url(job_url: str) -> str:
        parsed = urlparse(job_url)
        parts = [part for part in parsed.path.split("/") if part]
        names: list[str] = []
        index = 0

        while index < len(parts):
            if parts[index] == "job" and index + 1 < len(parts):
                names.append(unquote(parts[index + 1]))
                index += 2
                continue
            index += 1

        if names:
            return "/".join(names)
        return unquote(parts[-1]) if parts else job_url

    @staticmethod
    def _build_job_path(job_name: str) -> str:
        segments = [segment for segment in job_name.split("/") if segment]
        quoted = [f"job/{quote(segment, safe='')}" for segment in segments]
        return "/".join(quoted)

    def _pipelines_config_file_path(self) -> Path:
        configured = Path(self.settings.pipelines_config_path)
        if configured.is_absolute():
            return configured
        backend_root = Path(__file__).resolve().parents[2]
        return (backend_root / configured).resolve()

    def _find_report_url(self, metadata: dict[str, Any]) -> str | None:
        url = metadata.get("url")
        if not isinstance(url, str) or not url:
            return None

        artifacts = metadata.get("artifacts", [])
        if isinstance(artifacts, list):
            for artifact in artifacts:
                if not isinstance(artifact, dict):
                    continue

                relative = artifact.get("relativePath")
                if isinstance(relative, str) and (
                    relative == self.settings.jenkins_report_path
                    or relative.endswith(f"/{self.settings.jenkins_report_path}")
                ):
                    return f"{url.rstrip('/')}/artifact/{relative}"

        return f"{url.rstrip('/')}/artifact/{self.settings.jenkins_report_path}"

    @staticmethod
    def _load_local_mock(path_str: str) -> Any:
        path = Path(path_str)
        if not path.exists():
            raise JenkinsReportNotFoundError(f"Mock report file not found: {path_str}")

        try:
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except json.JSONDecodeError as exc:
            raise InvalidReportFormatError("Mock report contains invalid JSON.") from exc
