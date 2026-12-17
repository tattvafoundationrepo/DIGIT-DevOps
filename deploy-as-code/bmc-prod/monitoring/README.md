# BMC prod monitoring (EKS `bmc-prod`, ap-south-1)

Source of truth for the monitoring stack running on prod. Exported from the live Helm releases on **17-Dec-2026**.
Change things **here first**, then deploy with the commands below. Don't hand-edit in Lens or the Grafana UI
(those changes are lost on the next deploy).

| Folder | Helm release | Chart | Namespace |
|---|---|---|---|
| `kube-prometheus-stack/` | kube-prometheus-stack | prometheus-community/kube-prometheus-stack **56.6.2** | monitoring |
| `grafana/` | grafana | grafana/grafana **7.3.0** | monitoring |
| `loki-stack/` | loki-stack | grafana/loki-stack **2.10.1** | monitoring |
| `blackbox-exporter/` | blackbox | prometheus-community/prometheus-blackbox-exporter **8.2.0** | monitoring |
| `cloudwatch-exporter/` | cloudwatch-exporter | prometheus-community/prometheus-cloudwatch-exporter **0.28.1** | monitoring |
| `redis-exporter/` | prometheus-redis-exporter | prometheus-community/prometheus-redis-exporter **6.40.0** | backbone |
| `alerting/` | (kubectl apply) | PrometheusRule + AlertmanagerConfig | monitoring / egov |
| `grafana/dashboards/` | (import) | 21 dashboards, JSON | Grafana |

## Alerting
- All alerts go to Slack **#digit-alert**: warnings repeat every 4h, critical every 1h.
- Rules: `alerting/bmc-platform-alerts.yaml` (site/DB/ES/Kafka/node/job) + `egov-app-alerts` + chart rules in values.
- Loki `ServiceHigh5xxRate` (label `route=gchat`) goes to Slack via `alerting/amc-loki-service-errors.yaml`.

## Secrets (never commit)
| Secret | Used by | Create |
|---|---|---|
| `monitoring/alertmanager-slack-webhook` (key `url`) | Alertmanager (`slack_api_url_file`) | `kubectl -n monitoring create secret generic alertmanager-slack-webhook --from-literal=url='<webhook>'` |
| `egov/alertmanager-slack-webhook` (key `url`) | AlertmanagerConfig in egov | same command with `-n egov` |
| Grafana GitHub OAuth (`GF_AUTH_GITHUB_CLIENT_ID/SECRET`) | grafana | pass with `--set envRenderSecret.GF_AUTH_GITHUB_CLIENT_SECRET=...` |

To rotate the Slack webhook: update both secrets. Alertmanager reads the file, so no redeploy is needed.

## Deploy (always `helm diff` first)
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
cd deploy-as-code/bmc-prod/monitoring

helm diff upgrade kube-prometheus-stack prometheus-community/kube-prometheus-stack --version 56.6.2 -n monitoring -f kube-prometheus-stack/values.yaml
helm upgrade      kube-prometheus-stack prometheus-community/kube-prometheus-stack --version 56.6.2 -n monitoring -f kube-prometheus-stack/values.yaml

helm upgrade --install prometheus-redis-exporter prometheus-community/prometheus-redis-exporter --version 6.40.0 -n backbone -f redis-exporter/values.yaml
kubectl apply -f alerting/
```
Grafana: pass the real OAuth values with `--set envRenderSecret...`. The chart also regenerates its admin-password Secret on
every upgrade (no `adminPassword` set). That's harmless because the real admin password lives in Grafana's DB, but `helm diff` will show it.

`helm diff` status on 17-Dec: kube-prometheus-stack, loki-stack, cloudwatch-exporter **0 changes**; blackbox only cosmetic
(namespace field, config checksum); grafana only the redacted secrets.

## Dashboards (provisioned from git)
`grafana/dashboards/<folder>/*.json` are turned into ConfigMaps (`grafana/dashboards/kustomization.yaml`) and loaded by
Grafana file providers (`grafana/values.yaml`):

| Folder in git | Grafana folder | Dashboards |
|---|---|---|
| `bmc-services/` | BMC Services | Platform Health Overview (**home page**), DIGIT Services RED, PostgreSQL, Elasticsearch, Kafka, Redis, Blackbox |
| `kubernetes/` | Kubernetes | Views Global/Namespaces/Nodes/Pods, Node Exporter Full, Persistent Volumes, EKS+EC2 Infra, NGINX Ingress controller |
| `logs-audit/` | Logs & Audit | Kubernetes Logs from Loki, Log Triage, Authentication & Login Audit |

**To change a dashboard:** edit it in the Grafana UI (allowed) → *Save* → Share → Export → *Export for sharing externally: OFF*
→ replace the JSON file in git (keep the file name, the `uid` must not change) → PR → after merge:
```bash
kubectl apply -k deploy-as-code/bmc-prod/monitoring/grafana/dashboards --server-side --field-manager=bmc-gitops
```
Grafana picks the files up within 60 s (no restart). If you don't commit, a UI edit is overwritten the next time that file changes in git.
**Add** a dashboard: put the JSON in a folder and add it to `kustomization.yaml`. **Delete**: remove the file and the line.
Each folder's ConfigMap must stay under 1 MiB (kubernetes/ is ~700 KB).

Datasource UIDs are pinned (Prometheus `PBFA97CFB590B2093`, Loki `P8E80F9AEF21F6940`), so dashboards keep working if Grafana's DB is lost.

Removed on 17-Dec-2026: *Trace Workbench* (needed Tempo, which doesn't exist), *Kubernetes Nginx Ingress Dashboard* (duplicate),
*Loki Issue Finder* (duplicate; its queries timed out). Datasources removed: Tempo ×3, PMM VictoriaMetrics, broken "CloudWatch".
