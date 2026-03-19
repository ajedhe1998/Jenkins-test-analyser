from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import AIAnalysisError
from app.models.schemas import AnalysisPayload, FailedScenario
from app.services.prompt_builder import build_failure_prompt


class AIService:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def analyze_failure(self, failure: FailedScenario) -> AnalysisPayload:
        provider = self.settings.ai_provider.lower()

        if provider == "mock":
            return self._mock_analyze(failure)
        if provider == "ollama":
            return await self._ollama_analyze(failure)

        return await self._openai_analyze(failure)

    async def _openai_analyze(self, failure: FailedScenario) -> AnalysisPayload:
        if not self.settings.ai_api_key:
            raise AIAnalysisError("AI_API_KEY is required when AI_PROVIDER is not 'mock'.")

        prompt = build_failure_prompt(failure)
        endpoint = f"{self.settings.ai_base_url.rstrip('/')}/chat/completions"

        payload = {
            "model": self.settings.ai_model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a test failure analyst. Always output valid JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }

        headers = {
            "Authorization": f"Bearer {self.settings.ai_api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)

        if resp.status_code >= 400:
            raise AIAnalysisError(f"AI API request failed with status {resp.status_code}.")

        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            parsed = self._parse_json_payload(content)
            normalized = self._normalize_analysis_payload(parsed)
            return AnalysisPayload.model_validate(normalized)
        except Exception as exc:
            raise AIAnalysisError("Failed to parse AI response into expected JSON format.") from exc

    async def _ollama_analyze(self, failure: FailedScenario) -> AnalysisPayload:
        prompt = build_failure_prompt(failure)
        endpoint = f"{self.settings.ai_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.ai_model,
            "stream": False,
            "format": "json",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a test failure analyst. Return only JSON with root_cause, category, fix_suggestion, confidence.",
                },
                {"role": "user", "content": prompt},
            ],
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(endpoint, json=payload)

        if resp.status_code >= 400:
            raise AIAnalysisError(f"Ollama API request failed with status {resp.status_code}.")

        try:
            data = resp.json()
            content = data["message"]["content"]
            parsed = self._parse_json_payload(content)
            normalized = self._normalize_analysis_payload(parsed)
            return AnalysisPayload.model_validate(normalized)
        except Exception as exc:
            raise AIAnalysisError("Failed to parse Ollama response into expected JSON format.") from exc

    @staticmethod
    def _parse_json_payload(content: str) -> dict[str, Any]:
        text = content.strip()
        if text.startswith("```"):
            text = text.replace("```json", "").replace("```", "").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1 or end <= start:
                raise
            return json.loads(text[start : end + 1])

    @staticmethod
    def _normalize_analysis_payload(payload: dict[str, Any]) -> dict[str, Any]:
        raw_fix = payload.get("fix_suggestion", "Investigate logs and recent changes.")
        if isinstance(raw_fix, dict):
            steps = raw_fix.get("steps")
            if isinstance(steps, list):
                step_texts = []
                for step in steps:
                    if isinstance(step, dict):
                        action = step.get("action")
                        if action:
                            step_texts.append(str(action))
                    elif step:
                        step_texts.append(str(step))
                raw_fix = " ".join(step_texts) if step_texts else json.dumps(raw_fix)
            else:
                raw_fix = json.dumps(raw_fix)

        nested_confidence = None
        if isinstance(payload.get("fix_suggestion"), dict):
            nested_confidence = payload["fix_suggestion"].get("confidence")

        result = {
            "root_cause": str(payload.get("root_cause", "Unknown cause.")),
            "category": str(payload.get("category", "Unknown")),
            "fix_suggestion": str(raw_fix),
            "confidence": payload.get("confidence", nested_confidence if nested_confidence is not None else 0.5),
        }

        confidence = result["confidence"]
        if isinstance(confidence, str):
            confidence_clean = confidence.strip().replace("%", "").lower()
            if confidence_clean == "high":
                confidence = 0.85
            elif confidence_clean == "medium":
                confidence = 0.65
            elif confidence_clean == "low":
                confidence = 0.4
            else:
                confidence = confidence_clean
        try:
            confidence_value = float(confidence)
        except (TypeError, ValueError):
            confidence_value = 0.5

        if confidence_value > 1.0:
            confidence_value = confidence_value / 100.0
        confidence_value = max(0.0, min(confidence_value, 1.0))
        result["confidence"] = confidence_value

        return result

    @staticmethod
    def _mock_analyze(failure: FailedScenario) -> AnalysisPayload:
        msg = failure.error_message.lower()

        if "element" in msg and "not found" in msg:
            return AnalysisPayload(
                root_cause="UI locator is stale or incorrect.",
                category="Locator",
                fix_suggestion="Review selector strategy and add a stable test id for the target element.",
                confidence=0.88,
            )
        if "timeout" in msg:
            return AnalysisPayload(
                root_cause="Step likely failed due to synchronization/timing issue.",
                category="Timing",
                fix_suggestion="Add explicit wait for the expected condition and verify backend response latency.",
                confidence=0.84,
            )
        if "assert" in msg or "expected" in msg:
            return AnalysisPayload(
                root_cause="Expected and actual values diverged.",
                category="Assertion",
                fix_suggestion="Verify test data setup and recent product behavior changes before updating assertion.",
                confidence=0.79,
            )

        return AnalysisPayload(
            root_cause="General test failure due to environment, data, or product regression.",
            category="Unknown",
            fix_suggestion="Re-run with debug logs enabled and inspect the exact failing step context.",
            confidence=0.55,
        )
