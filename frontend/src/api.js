export async function analyzeLatestRun() {
  const response = await fetch("/api/analyze-latest", { method: "POST" });
  return parseResponse(response);
}

export async function analyzeTodayRuns(pipelines = []) {
  const response =
    pipelines.length > 0
      ? await fetch("/api/analyze-today", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pipelines }),
        })
      : await fetch("/api/analyze-today", { method: "POST" });

  return parseResponse(response);
}

export async function fetchLatestAnalysis() {
  const response = await fetch("/api/analysis/latest", { method: "GET" });
  return parseResponse(response);
}

export async function fetchPipelines() {
  const response = await fetch("/api/pipelines", { method: "GET" });
  return parseResponse(response);
}

async function parseResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || "Request failed");
  }
  return data;
}
