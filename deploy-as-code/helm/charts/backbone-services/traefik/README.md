# Traefik ingress (BMC dev + UAT)

Traefik replaces ingress-nginx as the traffic entry point **without changing any Ingress**:
the `kubernetesIngressNGINX` provider reads the existing `nginx` Ingresses and their
`nginx.ingress.kubernetes.io/*` annotations (auth-url, limit-rps, proxy-body-size, ...).

What ingress-nginx did globally (ConfigMap / flags), this chart does with Traefik objects:

| ingress-nginx | here (`bmc:` values) |
|---|---|
| `add-headers` ConfigMap, hidden `Server` header | `globalMiddleware` (Headers middleware on every entrypoint) |
| `server-snippet`: `/` → `/digit-ui` | `rootRedirect` |
| `server-snippet`: only GET/HEAD/POST/OPTIONS (405) | `allowedMethods` (others get **403**) |
| `--default-ssl-certificate` | `defaultCertificateSecret` (TLSStore `default`) |
| http → https 308 | `traefik.ports.web.http.redirections` (UAT) |

## How traffic reaches it

The old Service `release-name-ingress-nginx-controller` stays (cloudflared on dev and the
UAT LoadBalancer/klipper point at it). Its selector is patched to the Traefik pods:

```sh
kubectl -n <ns> patch svc release-name-ingress-nginx-controller --type=json -p '[
 {"op":"replace","path":"/spec/selector","value":{"app.kubernetes.io/name":"traefik","app.kubernetes.io/instance":"traefik-<ns>"}},
 {"op":"replace","path":"/spec/ports/0/targetPort","value":"web"},
 {"op":"replace","path":"/spec/ports/1/targetPort","value":"websecure"}]'
```

Rollback = apply the saved Service (selector back to ingress-nginx; nginx keeps running).

## Environments

| env | ns | live since | chart | notes |
|---|---|---|---|---|
| dev (k3s 1.33) | backbone | 2026-12-17 | this chart, upstream 43.3.0 / v3.8.2 | 2 replicas, behind Cloudflare tunnel (forwarded headers trusted from 10.42.0.0/16) |
| UAT (k3s 1.27) | egov | 2026-12-17 | **upstream 41.7.1 / v3.7.20** + this chart's templates applied with kubectl | DaemonSet (externalTrafficPolicy Local, public traffic lands on k8s-master). Move to this chart after the k3s ≥ 1.30 upgrade |

```sh
helm dependency build .
helm upgrade --install traefik . -n backbone -f values-dev.yaml   # dev
helm upgrade --install traefik . -n egov -f values-uat.yaml       # UAT, once k3s >= 1.30
```

## Before cutting over a new environment

- Compare every route on nginx vs Traefik (status, Location, security headers, TLS cert).
- Ingress `configuration-snippet`s must end with `;` or Traefik skips the Ingress.
- All Ingresses for a host must name a **valid** TLS secret: Traefik may serve any of them
  (UAT `egov-indexer` pointed at an expired `uat-tls-certs`; fixed to the domain secret).
