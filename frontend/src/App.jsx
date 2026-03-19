import { useEffect, useMemo, useState } from "react";
import { analyzeTodayRuns, fetchLatestAnalysis, fetchPipelines } from "./api";
import hsbcMark from "./assets/hsbc-mark.svg";

function formatConfidence(value) {
  return `${Math.round(value * 100)}%`;
}

function confidenceTone(value) {
  if (value >= 0.75) return "tone-high";
  if (value >= 0.55) return "tone-medium";
  return "tone-low";
}

function confidenceLabel(value) {
  if (value >= 0.75) return "High";
  if (value >= 0.55) return "Medium";
  return "Low";
}

function matchesConfidenceBand(item, band) {
  if (band === "high") return item.confidence >= 0.75;
  if (band === "medium") return item.confidence >= 0.55 && item.confidence < 0.75;
  if (band === "low") return item.confidence < 0.55;
  return true;
}

function App() {
  const [analysis, setAnalysis] = useState(null);
  const [configuredPipelines, setConfiguredPipelines] = useState([]);
  const [activePipeline, setActivePipeline] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState("");
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [confidenceBand, setConfidenceBand] = useState("all");
  const [sortBy, setSortBy] = useState("risk-first");

  useEffect(() => {
    loadPipelines();
    loadLatestAnalysis();
  }, []);

  async function loadPipelines() {
    try {
      const result = await fetchPipelines();
      setConfiguredPipelines(result.pipelines || []);
    } catch (err) {
      setError((prev) => prev || err.message || "Failed to load pipeline config");
    }
  }

  async function loadLatestAnalysis() {
    try {
      const result = await fetchLatestAnalysis();
      setAnalysis(result);
      setLastUpdated(new Date().toLocaleString());
    } catch (err) {
      if (!String(err.message).includes("No analysis available")) {
        setError((prev) => prev || err.message);
      }
    }
  }

  async function handleAnalyzeToday() {
    setLoading(true);
    setError("");

    try {
      const result = await analyzeTodayRuns();
      setAnalysis(result);
      setLastUpdated(new Date().toLocaleString());
    } catch (err) {
      setError(err.message || "Analysis failed");
    } finally {
      setLoading(false);
    }
  }

  const analyses = analysis?.analyses ?? [];

  const pipelineTabs = useMemo(() => {
    const tabMap = new Map();

    for (const pipeline of configuredPipelines) {
      tabMap.set(pipeline.name, {
        name: pipeline.name,
        url: pipeline.url,
        total_builds: 0,
        total_failures: 0,
      });
    }

    for (const summary of analysis?.pipeline_summaries ?? []) {
      const existing = tabMap.get(summary.pipeline_name);
      if (existing) {
        existing.total_builds = summary.total_builds;
        existing.total_failures = summary.total_failures;
        if (!existing.url && summary.pipeline_url) {
          existing.url = summary.pipeline_url;
        }
      } else {
        tabMap.set(summary.pipeline_name, {
          name: summary.pipeline_name,
          url: summary.pipeline_url,
          total_builds: summary.total_builds,
          total_failures: summary.total_failures,
        });
      }
    }

    return Array.from(tabMap.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [analysis, configuredPipelines]);

  useEffect(() => {
    if (pipelineTabs.length === 0) {
      setActivePipeline("");
      return;
    }

    if (!activePipeline || !pipelineTabs.some((tab) => tab.name === activePipeline)) {
      setActivePipeline(pipelineTabs[0].name);
    }
  }, [pipelineTabs, activePipeline]);

  const currentTab = useMemo(() => {
    return pipelineTabs.find((tab) => tab.name === activePipeline) || null;
  }, [pipelineTabs, activePipeline]);

  const scopedAnalyses = useMemo(() => {
    if (!activePipeline) return analyses;
    return analyses.filter((item) => (item.pipeline_name || "") === activePipeline);
  }, [analyses, activePipeline]);

  const categoryCounts = useMemo(() => {
    return scopedAnalyses.reduce((acc, item) => {
      acc[item.category] = (acc[item.category] || 0) + 1;
      return acc;
    }, {});
  }, [scopedAnalyses]);

  const categories = useMemo(() => {
    return ["all", ...Object.keys(categoryCounts).sort((a, b) => a.localeCompare(b))];
  }, [categoryCounts]);

  const stats = useMemo(() => {
    const totalFailures = scopedAnalyses.length;
    const averageConfidence =
      totalFailures > 0
        ? scopedAnalyses.reduce((sum, item) => sum + item.confidence, 0) / totalFailures
        : 0;
    const lowConfidenceCount = scopedAnalyses.filter((item) => item.confidence < 0.55).length;
    const riskIndex = totalFailures > 0 ? Math.round((lowConfidenceCount / totalFailures) * 100) : 0;

    const topCategory = Object.keys(categoryCounts).sort(
      (a, b) => categoryCounts[b] - categoryCounts[a]
    )[0];

    return {
      totalBuilds: currentTab?.total_builds ?? analysis?.total_builds ?? 0,
      totalFailures,
      averageConfidence,
      lowConfidenceCount,
      riskIndex,
      topCategory: topCategory || "N/A",
    };
  }, [scopedAnalyses, categoryCounts, currentTab, analysis]);

  const categoryDistribution = useMemo(() => {
    const total = scopedAnalyses.length || 1;
    return Object.entries(categoryCounts)
      .sort((a, b) => b[1] - a[1])
      .map(([name, count]) => ({
        name,
        count,
        percentage: Math.round((count / total) * 100),
      }));
  }, [scopedAnalyses.length, categoryCounts]);

  const filteredAnalyses = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();

    const filtered = scopedAnalyses.filter((item) => {
      const matchesCategory = categoryFilter === "all" || item.category === categoryFilter;
      const matchesBand = matchesConfidenceBand(item, confidenceBand);
      const haystack =
        `${item.pipeline_name || ""} ${item.feature_name} ${item.scenario_name} ${item.failed_step} ${item.error_message} ${item.root_cause} ${item.build_number || ""}`.toLowerCase();
      const matchesQuery = normalizedQuery === "" || haystack.includes(normalizedQuery);

      return matchesCategory && matchesBand && matchesQuery;
    });

    return filtered.sort((a, b) => {
      if (sortBy === "risk-first") return a.confidence - b.confidence;
      if (sortBy === "confidence-first") return b.confidence - a.confidence;
      if (sortBy === "scenario-az") return a.scenario_name.localeCompare(b.scenario_name);
      if (sortBy === "category") return a.category.localeCompare(b.category);
      return 0;
    });
  }, [scopedAnalyses, categoryFilter, confidenceBand, query, sortBy]);

  const executiveInsights = useMemo(() => {
    if (scopedAnalyses.length === 0) {
      return [
        "Run analysis to generate quality intelligence for this pipeline.",
        "Once data is available, this section summarizes risk and recurring failure patterns.",
      ];
    }

    const insights = [];

    if (stats.riskIndex >= 40) {
      insights.push(`High risk posture (${stats.riskIndex}% low-confidence findings). Immediate triage recommended.`);
    } else if (stats.riskIndex >= 20) {
      insights.push(`Moderate risk posture (${stats.riskIndex}% low-confidence findings). Monitor closely.`);
    } else {
      insights.push(`Low risk posture (${stats.riskIndex}% low-confidence findings). Current quality is stable.`);
    }

    insights.push(`Top recurring failure category: ${stats.topCategory}.`);
    if (filteredAnalyses[0]) {
      insights.push(`Highest-priority current scenario: ${filteredAnalyses[0].scenario_name}.`);
    }

    return insights;
  }, [scopedAnalyses.length, stats.riskIndex, stats.topCategory, filteredAnalyses]);

  const statusLabel = loading
    ? "Analysis in progress"
    : analysis
      ? "Snapshot ready"
      : "Waiting for first run";

  const statusClass = loading ? "status-running" : analysis ? "status-ready" : "status-idle";

  return (
    <main className="workspace">
      <header className="top-frame">
        <div className="brand-block">
          <img src={hsbcMark} alt="HSBC logo" className="brand-mark" />
          <div>
            <p className="brand-name">HSBC</p>
            <p className="brand-unit">Quality Engineering Intelligence</p>
          </div>
        </div>

        <div className="header-actions">
          <button className="btn btn-primary" onClick={handleAnalyzeToday} disabled={loading}>
            {loading ? "Analyzing today..." : "Analyze today's builds"}
          </button>
          <button
            className="btn btn-secondary"
            onClick={async () => {
              await loadPipelines();
              await loadLatestAnalysis();
            }}
            disabled={loading}
          >
            Refresh
          </button>
        </div>
      </header>

      <section className="status-strip">
        <span className={`status-pill ${statusClass}`}>{statusLabel}</span>
        <span>
          Active pipeline: <strong>{activePipeline || "N/A"}</strong>
        </span>
        <span>
          Source: <strong>{analysis?.source ?? "Unavailable"}</strong>
        </span>
        <span>
          Updated: <strong>{lastUpdated || "Not yet"}</strong>
        </span>
      </section>

      {loading ? (
        <section className="loading-banner">
          <div className="loading-bar" />
          <p>Analyzing builds and generating AI insights. Large build sets may take longer.</p>
        </section>
      ) : null}

      {error ? <section className="alert">{error}</section> : null}

      <section className="layout-grid">
        <aside className="left-rail">
          <div className="rail-head">
            <h2>Pipelines</h2>
            <span>{pipelineTabs.length} configured</span>
          </div>

          <div className="tabs-column">
            {pipelineTabs.length === 0 ? (
              <p className="empty-text">No pipelines configured in JSON.</p>
            ) : (
              pipelineTabs.map((tab) => {
                const health = tab.total_builds > 0 ? Math.min(100, Math.round((tab.total_failures / tab.total_builds) * 100)) : 0;

                return (
                  <button
                    key={tab.name}
                    type="button"
                    className={`pipeline-tab ${activePipeline === tab.name ? "active" : ""}`}
                    onClick={() => setActivePipeline(tab.name)}
                  >
                    <span>{tab.name}</span>
                    <small>
                      {tab.total_builds} builds • {tab.total_failures} failures
                    </small>
                    <div className="tab-health-track">
                      <div className="tab-health-fill" style={{ width: `${health}%` }} />
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        <section className="content-area">
          <section className="hero-panel">
            <h1>Failure Intelligence Dashboard</h1>
            <p>
              Pipeline tabs are automatically generated from <code>backend/config/pipelines.json</code>.
            </p>
          </section>

          <section className="kpi-grid">
            <article className="kpi-card">
              <p>Builds</p>
              <strong>{stats.totalBuilds}</strong>
            </article>
            <article className="kpi-card">
              <p>Failures</p>
              <strong>{stats.totalFailures}</strong>
            </article>
            <article className="kpi-card">
              <p>Avg Confidence</p>
              <strong>{formatConfidence(stats.averageConfidence)}</strong>
            </article>
            <article className="kpi-card danger">
              <p>Risk Index</p>
              <strong>{stats.riskIndex}%</strong>
            </article>
          </section>

          <section className="insight-grid">
            <article className="panel controls-panel">
              <header>
                <h2>Filters</h2>
              </header>

              <div className="controls-grid">
                <label>
                  Search
                  <input
                    type="text"
                    placeholder="Scenario, step, error, root cause"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                  />
                </label>

                <label>
                  Category
                  <select
                    value={categoryFilter}
                    onChange={(event) => setCategoryFilter(event.target.value)}
                  >
                    {categories.map((category) => (
                      <option key={category} value={category}>
                        {category === "all" ? "All categories" : category}
                      </option>
                    ))}
                  </select>
                </label>

                <label>
                  Confidence
                  <select
                    value={confidenceBand}
                    onChange={(event) => setConfidenceBand(event.target.value)}
                  >
                    <option value="all">All bands</option>
                    <option value="high">High (&gt;= 75%)</option>
                    <option value="medium">Medium (55% - 74%)</option>
                    <option value="low">Low (&lt; 55%)</option>
                  </select>
                </label>

                <label>
                  Sort
                  <select value={sortBy} onChange={(event) => setSortBy(event.target.value)}>
                    <option value="risk-first">Risk first</option>
                    <option value="confidence-first">Confidence first</option>
                    <option value="scenario-az">Scenario A-Z</option>
                    <option value="category">Category</option>
                  </select>
                </label>
              </div>
            </article>

            <article className="panel distribution-panel">
              <header>
                <h2>Category Distribution</h2>
              </header>

              {categoryDistribution.length === 0 ? (
                <p className="empty-text">No categorized failures yet.</p>
              ) : (
                <ul className="distribution-list">
                  {categoryDistribution.map((item) => (
                    <li key={item.name}>
                      <div className="distribution-meta">
                        <span>{item.name}</span>
                        <span>
                          {item.count} ({item.percentage}%)
                        </span>
                      </div>
                      <div className="bar-track">
                        <div className="bar-fill" style={{ width: `${item.percentage}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </article>

            <article className="panel executive-panel">
              <header>
                <h2>Executive Insights</h2>
              </header>
              <ul className="executive-list">
                {executiveInsights.map((insight, index) => (
                  <li key={`${insight}-${index}`}>{insight}</li>
                ))}
              </ul>
            </article>
          </section>

          <section className="panel records-panel">
            <header className="records-head">
              <h2>Failure Records</h2>
              <span>
                Showing {filteredAnalyses.length} of {scopedAnalyses.length}
              </span>
            </header>

            {!analysis ? (
              <div className="empty-block">
                <h3>No analysis available</h3>
                <p>Run analysis to pull latest Jenkins failures and generate AI insights.</p>
              </div>
            ) : filteredAnalyses.length === 0 ? (
              <div className="empty-block">
                <h3>No records match current filters</h3>
                <p>Adjust search, category, or confidence filters.</p>
              </div>
            ) : (
              <div className="record-list">
                {filteredAnalyses.map((item, index) => (
                  <article
                    className={`record-card ${confidenceTone(item.confidence)}`}
                    key={`${item.scenario_name}-${index}`}
                  >
                    <header className="record-header">
                      <div>
                        <h3>{item.scenario_name}</h3>
                        <p className="feature-name">
                          Pipeline: {item.pipeline_name || "N/A"}
                          {item.pipeline_url ? (
                            <>
                              {" "}
                              •{" "}
                              <a href={item.pipeline_url} target="_blank" rel="noreferrer">
                                Pipeline URL
                              </a>
                            </>
                          ) : null}
                          {" • "}Feature: {item.feature_name}
                          {item.build_number !== null && item.build_number !== undefined ? (
                            <>
                              {" "}
                              • Build #{item.build_number}
                            </>
                          ) : null}
                          {item.build_url ? (
                            <>
                              {" "}
                              •{" "}
                              <a href={item.build_url} target="_blank" rel="noreferrer">
                                Build URL
                              </a>
                            </>
                          ) : null}
                        </p>
                      </div>

                      <div className="record-chips">
                        <span className={`chip confidence ${confidenceTone(item.confidence)}`}>
                          {formatConfidence(item.confidence)} • {confidenceLabel(item.confidence)}
                        </span>
                        <span className="chip category">{item.category}</span>
                      </div>
                    </header>

                    <div className="record-grid">
                      <section>
                        <h4>Failed Step</h4>
                        <p>{item.failed_step}</p>
                      </section>

                      <section>
                        <h4>AI Root Cause</h4>
                        <p>{item.root_cause}</p>
                      </section>

                      <section className="span-two">
                        <h4>Fix Suggestion</h4>
                        <p>{item.fix_suggestion}</p>
                      </section>

                      <details className="raw-error span-two">
                        <summary>Raw Error Message</summary>
                        <pre>{item.error_message}</pre>
                      </details>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </section>
      </section>
    </main>
  );
}

export default App;
