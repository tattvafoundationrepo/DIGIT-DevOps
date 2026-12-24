# Distributed tracing: Tempo + OpenTelemetry agent (dev, UAT)

```
DIGIT service (Jaeger client) --UDP 6831 / sampling 5778--> otel-agent (DaemonSet, hostPorts)
                                                              `-- OTLP --> tempo.tracing:4317  (Grafana datasource "Tempo")
OTel-SDK apps (inventory, ...)  --OTLP gRPC <node IP>:4317-->  otel-agent
Alloy (dev, ns logging) OTLP receiver                  -->  tempo.tracing:4318
```

Services need **no change**: they already send to `<node IP>:6831` and read sampling
from `<node IP>:5778` (`JAEGER_AGENT_HOST=status.hostIP`, `JAEGER_SAMPLER_TYPE=remote`).
Newer OTel SDK apps can send OTLP to `<node IP>:4317`.

| Release | Chart | Values |
|---|---|---|
| `tempo` (ns tracing) | grafana-community/tempo 3.2.2 (Tempo 3.1.2) | `tempo/values.yaml` + `values-<env>.yaml` |
| `otel-agent` (ns tracing) | open-telemetry/opentelemetry-collector 0.185.0 (contrib 0.167.0) | `otel-agent/values.yaml` + `values-<env>.yaml` |

Retention: dev 72h, UAT 7d (local-path PV 10Gi). Sampling: 100%, health/metrics endpoints
excluded (`manifests/sampling-configmap.yaml`, reloaded every 60s).

## Deploy
```bash
ENV=dev   # or uat ; KUBECONFIG for that cluster
kubectl create ns tracing
kubectl apply -f manifests/sampling-configmap.yaml
helm upgrade --install tempo grafana-community/tempo --version 3.2.2 -n tracing \
  -f tempo/values.yaml -f tempo/values-$ENV.yaml
helm upgrade --install otel-agent open-telemetry/opentelemetry-collector --version 0.185.0 -n tracing \
  -f otel-agent/values.yaml -f otel-agent/values-$ENV.yaml
# dev:  kubectl apply -f manifests/dev/   (Grafana datasource ConfigMap)
# uat:  see manifests/uat/grafana-values-tempo.yaml (helm upgrade grafana --reuse-values)
```

## Jaeger removed from dev (2026-12-17)
Dev ran Jaeger 1.76 all-in-one (ES storage) + jaeger-agent in ns `jaeger`. Removed:
- otel-agent, Alloy and `inventory` repointed to Tempo first, then `kubectl delete ns jaeger`
  (all-in-one, agent DS, oauth2-proxy, `/jaeger` + `/oauth2` ingresses, netpols)
- Grafana: Jaeger datasource deleted (`grafana.deleteDatasources`), Loki "View Trace" link -> Tempo,
  "Jaeger trace explorer" dashboard removed from ConfigMap `monitoring/grafana-k8s-observability`
- `jaeger` dropped from `es-cluster/allow-es-clients` netpol; 72 `jaeger-span-*`/`jaeger-service-*`
  indices (~4.4 GB) and their index templates deleted from ES
- Backups of every object: `bmc-prod-hardening/dev-run/backup/jaeger-removal/` (local, not in git)

Apps using the OTel Java agent must use OTLP, not the Jaeger exporter:
```yaml
- name: OTEL_NODE_IP
  valueFrom: {fieldRef: {fieldPath: status.hostIP}}
- name: OTEL_TRACES_EXPORTER
  value: otlp
- name: OTEL_EXPORTER_OTLP_ENDPOINT
  value: http://$(OTEL_NODE_IP):4317
- name: OTEL_EXPORTER_OTLP_PROTOCOL
  value: grpc
```
`deploy-as-code/helm/charts/backbone-services/jaeger` is kept for now (not used by dev/UAT).

## Check
- Grafana -> Explore -> Tempo -> Search (service.name), or TraceQL `{resource.service.name="zuul"}`
- Agent counters: `otelcol_receiver_accepted_spans`, `otelcol_exporter_sent_spans`, `otelcol_exporter_send_failed_spans` (port 8888, ServiceMonitor)

## Dashboard: "Tracing - Find the Problem"
Grafana -> Dashboards -> **Tracing - Find the Problem** (uid `bmc-tracing`)
- dev: https://upyog.tattvagavi.org/grafana/d/bmc-tracing
- UAT: https://uat.tattvafoundation.org/monitoring/d/bmc-tracing

Top: counts of failed (error/5xx), 4xx and slow requests, p95. Graphs: per-service failures, p95, traffic,
slowest operations. Tables: failed / slow / 4xx / slow-DB requests; click a Trace ID to open the request,
then "Logs for this span" for Loki. Edit `dashboards/generate.py`, run it, then `kubectl apply -k dashboards`.
