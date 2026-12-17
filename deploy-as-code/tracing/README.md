# Distributed tracing: Tempo + OpenTelemetry agent (dev, UAT)

```
DIGIT service (Jaeger client) --UDP 6831 / sampling 5778--> otel-agent (DaemonSet, hostPorts)
                                                              |-- OTLP --> tempo.tracing:4317  (Grafana datasource "Tempo")
                                                              `-- OTLP --> jaeger-collector.jaeger:4317   (dev only, keeps Jaeger UI)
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
# dev:  kubectl apply -f manifests/dev/   (Jaeger netpol + Grafana datasource ConfigMap)
# uat:  see manifests/uat/grafana-values-tempo.yaml (helm upgrade grafana --reuse-values)
```

## Dev cutover from jaeger-agent
The otel-agent needs host ports 6831/6832/5778 that jaeger-agent held. jaeger-agent was
parked (not deleted) with a nodeSelector that matches no node:
```bash
kubectl -n jaeger patch ds jaeger-agent --type merge \
  -p '{"spec":{"template":{"spec":{"nodeSelector":{"bmc/jaeger-agent-parked":"true"}}}}}'
```
Rollback: `helm -n tracing uninstall otel-agent` then remove that nodeSelector
(`kubectl -n jaeger patch ds jaeger-agent --type json -p '[{"op":"remove","path":"/spec/template/spec/nodeSelector/bmc~1jaeger-agent-parked"}]'`).

## Check
- Grafana -> Explore -> Tempo -> Search (service.name), or TraceQL `{resource.service.name="zuul"}`
- Agent counters: `otelcol_receiver_accepted_spans`, `otelcol_exporter_sent_spans`, `otelcol_exporter_send_failed_spans` (port 8888, ServiceMonitor)
