from app.models.schemas import FailedScenario


def build_failure_prompt(failure: FailedScenario) -> str:
    return (
        "You are analyzing a failed Cucumber test scenario. "
        "Return strict JSON with keys: root_cause, category, fix_suggestion, confidence. "
        "confidence must be a float between 0 and 1.\n\n"
        f"Feature: {failure.feature_name}\n"
        f"Scenario: {failure.scenario_name}\n"
        f"Failed Step: {failure.failed_step}\n"
        f"Error Message:\n{failure.error_message}\n\n"
        "Focus on concrete and actionable debugging suggestions."
    )
