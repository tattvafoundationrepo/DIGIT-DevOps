# BMC dev Grafana: copy of the prod dashboards

`dashboards.yaml` is generated from `deploy-as-code/bmc-prod/monitoring/grafana/dashboards/`
by `sync-from-prod.py`. It changes only what dev needs: datasource UIDs (`prometheus`, `loki`)
and the Loki label `app` → `container` in the Logs & Audit folder.

```sh
python3 deploy-as-code/bmc-dev/monitoring/grafana/sync-from-prod.py
KUBECONFIG=~/.kube/bmc-dev kubectl apply -f deploy-as-code/bmc-dev/monitoring/grafana/dashboards.yaml \
  --server-side --field-manager=bmc-gitops
```

Dev Grafana is kube-prometheus-stack; folders need these values (set on dev, kps rev 9):

```yaml
grafana:
  sidecar:
    dashboards:
      folderAnnotation: grafana_folder
      provider:
        foldersFromFilesStructure: true
```

Dashboards that stay empty on dev until the matching exporter exists there:
Blackbox, PostgreSQL, Redis, Kafka, Elasticsearch, DIGIT Services RED, NGINX Ingress
(dev runs Traefik), most of Platform Health Overview.
