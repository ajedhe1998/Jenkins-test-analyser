from __future__ import annotations

from app.core.exceptions import EmptyFailuresError, InvalidReportFormatError
from app.models.schemas import FailedScenario


class ParserService:
    @staticmethod
    def extract_failed_scenarios(report: object) -> list[FailedScenario]:
        if not isinstance(report, list):
            raise InvalidReportFormatError("Cucumber report must be a JSON array.")

        failures: list[FailedScenario] = []

        for feature in report:
            if not isinstance(feature, dict):
                continue

            feature_name = str(feature.get("name", "Unknown Feature"))
            elements = feature.get("elements", [])
            if not isinstance(elements, list):
                continue

            for scenario in elements:
                if not isinstance(scenario, dict):
                    continue

                scenario_name = str(scenario.get("name", "Unknown Scenario"))
                line = scenario.get("line")
                steps = scenario.get("steps", [])
                if not isinstance(steps, list):
                    continue

                failed_step_name = None
                failed_error = None

                for step in steps:
                    if not isinstance(step, dict):
                        continue

                    result = step.get("result", {})
                    if not isinstance(result, dict):
                        continue

                    status = str(result.get("status", "")).lower()
                    if status == "failed":
                        failed_step_name = str(step.get("name", "Unnamed Step"))
                        failed_error = str(result.get("error_message", "No error message provided."))
                        break

                if failed_step_name and failed_error is not None:
                    failures.append(
                        FailedScenario(
                            feature_name=feature_name,
                            scenario_name=scenario_name,
                            failed_step=failed_step_name,
                            error_message=failed_error,
                            line=line if isinstance(line, int) else None,
                        )
                    )

        if not failures:
            raise EmptyFailuresError("No failed scenarios found in report.")

        return failures
