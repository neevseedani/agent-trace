# agent-trace brief

A profiler for AI agent runs, then a published optimization using it.

## Scope
- Capture spans for every LLM call and tool call: tokens in/out, cache hits, cost, latency, parent/child. Python SDK wrapper for the Anthropic and OpenAI clients plus an OpenTelemetry exporter.
- Viewer: flame graph and timeline in the browser, critical-path highlighting.
- Case study: take one realistic agent task (e.g. a coding or research agent over a fixed benchmark set), profile it, then apply prompt caching, parallel tool calls, and context pruning one at a time. Report latency, tokens and cost before/after, and task success so speed does not hide quality loss.

## Done when
Viewer works on real traces; case study table from real runs; README with screenshots. API keys only from the environment, never committed; ask before spending more than a few dollars of API usage.
