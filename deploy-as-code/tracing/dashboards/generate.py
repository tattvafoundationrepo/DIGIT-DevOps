#!/usr/bin/env python3
"""Generates tracing-find-the-problem.json (Grafana 11+ / Tempo 3, TraceQL metrics).
Run: python3 generate.py  (writes the JSON next to this file)"""
import json, os

DS = {"type": "tempo", "uid": "tempo"}
SVC = 'resource.service.name =~ "${service:regex}"'
FAIL = '(status = error || span.http.status_code >= 500 || span.http.response.status_code >= 500)'
C4XX = '((span.http.status_code >= 400 && span.http.status_code < 500) || (span.http.response.status_code >= 400 && span.http.response.status_code < 500))'
panels = []; pid = [0]

def nid():
    pid[0] += 1; return pid[0]

def metric(q, legend=None):
    t = {"refId": "A", "datasource": DS, "queryType": "traceql", "query": q,
         "limit": 20, "tableType": "traces", "metricsQueryType": "range"}
    return t

def search(q, limit=50, table="traces"):
    return {"refId": "A", "datasource": DS, "queryType": "traceql", "query": q,
            "limit": limit, "tableType": table, "spss": 5}

def row(title, y):
    panels.append({"type": "row", "title": title, "id": nid(), "collapsed": False,
                   "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []})

def stat(title, q, x, y, w, unit="short", red_above=None, desc="", reducer="sum", novalue="0"):
    steps = [{"color": "green", "value": None}]
    if red_above is not None:
        steps.append({"color": "red", "value": red_above})
    panels.append({"type": "stat", "title": title, "id": nid(), "description": desc, "datasource": DS,
        "gridPos": {"h": 4, "w": w, "x": x, "y": y}, "targets": [metric(q)],
        "options": {"reduceOptions": {"calcs": [reducer], "fields": "", "values": False},
                    "colorMode": "background", "graphMode": "area", "textMode": "value", "justifyMode": "center"},
        "fieldConfig": {"defaults": {"unit": unit, "noValue": novalue, "decimals": 2 if unit == "s" else 0,
                        "color": {"mode": "thresholds"},
                        "thresholds": {"mode": "absolute", "steps": steps}}, "overrides": []}})

def ts(title, q, x, y, w, unit="reqps", desc="", h=8):
    panels.append({"type": "timeseries", "title": title, "id": nid(), "description": desc, "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": [metric(q)],
        "options": {"legend": {"displayMode": "table", "placement": "right", "calcs": ["max", "mean"],
                               "sortBy": "Max", "sortDesc": True},
                    "tooltip": {"mode": "multi", "sort": "desc"}},
        "fieldConfig": {"defaults": {"unit": unit, "noValue": "None ✓", "custom": {"lineWidth": 2, "fillOpacity": 10,
                        "showPoints": "never", "spanNulls": True}}, "overrides": []}})

def table(title, q, x, y, w, h=10, desc="", limit=50, tbl="traces"):
    panels.append({"type": "table", "title": title, "id": nid(), "description": desc, "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y}, "targets": [search(q, limit, tbl)],
        "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False},
                    "sortBy": [{"displayName": "Duration", "desc": True}]},
        "fieldConfig": {"defaults": {"noValue": "None ✓"}, "overrides": []}})

y = 0
panels.append({"type": "text", "title": "How to find a problem", "id": nid(),
    "gridPos": {"h": 5, "w": 24, "x": 0, "y": y},
    "options": {"mode": "markdown", "content":
        "**1.** Pick a **service** (or All) and time range. "
        "**2.** Top row: red numbers = something is wrong (failed / slow requests). "
        "**3.** Graphs show *when* and *which service*: look for the spike. "
        "**4.** In the tables below, **click a Trace ID** to open the full request: every service and DB call it went "
        "through, with timings. The longest bar is the bottleneck; a red span is where it failed. "
        "**5.** In the trace, open a span and click **Logs for this span** to jump to that service's logs in Loki.\n\n"
        "_Failed_ = error flag or HTTP 5xx. _Client errors_ = HTTP 4xx (login/permission/not found, bad request). "
        "Slow threshold: the **slow** selector above."}})
y += 5
row("At a glance", y); y += 1
stat("Requests", f'{{ kind = server && {SVC} }} | count_over_time()', 0, y, 4, desc="Server requests handled in the time range")
stat("Failed requests", f'{{ {SVC} && {FAIL} }} | count_over_time()', 4, y, 5, red_above=1,
     desc="Spans with error status or HTTP 5xx. Anything above 0 needs a look: see 'Failed requests' table.")
stat("Client errors (4xx)", f'{{ {SVC} && {C4XX} }} | count_over_time()', 9, y, 5, red_above=50,
     desc="HTTP 4xx: unauthorised, forbidden, not found, bad request. A sudden jump usually means a broken UI call or login issue.")
stat("Slow requests (> $slow)", f'{{ kind = server && {SVC} && duration > $slow }} | count_over_time()', 14, y, 5, red_above=1,
     desc="Server requests slower than the 'slow' selector")
stat("p95 response time", f'{{ kind = server && {SVC} }} | quantile_over_time(duration, .95)', 19, y, 5, unit="s",
     reducer="max", novalue="-", desc="95% of requests were faster than this (worst value in the range)")
panels[-1]["fieldConfig"]["defaults"]["thresholds"]["steps"] = [
    {"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 3}]
y += 4
ts("Failed requests / sec by service", f'{{ {SVC} && {FAIL} }} | rate() by (resource.service.name)', 0, y, 12,
   desc="When and where requests fail. Spikes line up with deployments, DB or Kafka problems.")
ts("p95 response time by service", f'{{ kind = server && {SVC} }} | quantile_over_time(duration, .95) by (resource.service.name)',
   12, y, 12, unit="s", desc="Which service got slow, and when")
y += 8
ts("Requests / sec by service", f'{{ kind = server && {SVC} }} | rate() by (resource.service.name)', 0, y, 12,
   desc="Traffic. A drop to zero for a service usually means it is down or not reachable.")
ts("Client errors (4xx) / sec by service", f'{{ {SVC} && {C4XX} }} | rate() by (resource.service.name)', 12, y, 12)
y += 8
panels.append({"type": "bargauge", "title": "Slowest operations (p95)", "id": nid(), "datasource": DS,
    "description": "Top 10 slowest operations (service + API/method). Start optimising here.",
    "gridPos": {"h": 9, "w": 24, "x": 0, "y": y},
    "targets": [metric(f'{{ kind = server && {SVC} }} | quantile_over_time(duration, .95) by (resource.service.name, name) | topk(10)')],
    "options": {"reduceOptions": {"calcs": ["max"], "fields": "", "values": False}, "orientation": "horizontal",
                "displayMode": "gradient", "showUnfilled": True, "valueMode": "color", "namePlacement": "left",
                "sizing": "auto"},
    "fieldConfig": {"defaults": {"unit": "s", "decimals": 2, "noValue": "None ✓", "min": 0,
                    "displayName": "${__field.labels[\"resource.service.name\"]} - ${__field.labels.name}",
                    "color": {"mode": "thresholds"},
                    "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None},
                                   {"color": "orange", "value": 1}, {"color": "red", "value": 3}]}}, "overrides": []}})
y += 9
row("Find the bad requests  (click a Trace ID to open it)", y); y += 1
table("Failed requests (error / HTTP 5xx)", f'{{ {SVC} && {FAIL} }}', 0, y, 12,
      desc="Each row is one request. Click the Trace ID to see exactly which service/span failed.")
table("Slow requests (> $slow)", f'{{ kind = server && {SVC} && duration > $slow }}', 12, y, 12,
      desc="Slowest requests first. Open one and look for the longest span.")
y += 10
table("Client errors (HTTP 4xx)", f'{{ {SVC} && {C4XX} }} | select(span.http.status_code, span.http.response.status_code, span.http.url, span.http.target)',
      0, y, 12)
table("Slow database queries (> 200ms)", f'{{ {SVC} && span.db.statement != nil && duration > 200ms }} | select(span.db.statement, span.db.sql.table)',
      12, y, 12, desc="Only services instrumented with the OpenTelemetry Java agent report SQL (e.g. inventory, workflow).")
y += 10
row("Browse", y); y += 1
table("Latest requests", f'{{ kind = server && {SVC} }}', 0, y, 24, h=10, limit=100)
y += 10
panels.append({"type": "text", "title": "Search a specific trace", "id": nid(),
    "gridPos": {"h": 3, "w": 24, "x": 0, "y": y}, "options": {"mode": "markdown", "content":
    "Have a **trace ID** or **correlation id** from a log line? Open **Explore → Tempo** and paste the trace ID, or "
    "search TraceQL `{ span.correlation.id = \"<id>\" }`."}})

dash = {
    "uid": "bmc-tracing", "title": "Tracing - Find the Problem", "tags": ["tracing", "tempo", "bmc"],
    "timezone": "browser", "editable": True, "schemaVersion": 39, "version": 1, "refresh": "5m",
    "time": {"from": "now-1h", "to": "now"}, "graphTooltip": 1,
    "templating": {"list": [
        {"name": "service", "label": "service", "type": "query", "datasource": DS,
         "query": {"type": 1, "label": "resource.service.name", "refId": "TempoDatasourceVariableQueryEditor-VariableQuery"},
         "definition": "resource.service.name", "refresh": 2, "multi": True, "includeAll": True, "allValue": ".*",
         "current": {"selected": True, "text": ["All"], "value": ["$__all"]}, "sort": 1},
        {"name": "slow", "label": "slow", "type": "custom", "query": "500ms,1s,2s,5s,10s",
         "current": {"selected": True, "text": "1s", "value": "1s"},
         "options": [{"selected": v == "1s", "text": v, "value": v} for v in ["500ms", "1s", "2s", "5s", "10s"]]},
    ]},
    "links": [],
    "panels": panels,
}
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracing-find-the-problem.json")
json.dump(dash, open(out, "w"), indent=2, ensure_ascii=False)
print("wrote", out, len(panels), "panels")
