# samuel-cox-infra

Infrastructure for Samuel Cox's [personal website](https://samuelcox.london)
and optional Kubernetes and OpenSearch deployments on DigitalOcean.

## What this repo manages

| Component | Configuration |
| --- | --- |
| Website | [DigitalOcean App Platform spec](website/app.yaml) |
| Kubernetes | [DigitalOcean Kubernetes stack](tofu/digitalocean/production) and [Flux entry point](clusters/production) |
| OpenSearch | [Managed OpenSearch stack](tofu/digitalocean/opensearch) |

App Platform serves the website as static files over its CDN and manages HTTPS.
The site is built in a separate repository. Its CI publishes the build output
to a deployment repository that App Platform watches.

OpenTofu defines the Kubernetes cluster and a separate single-node OpenSearch
instance. Both stacks use private DigitalOcean Spaces for remote state and
state locking. GitHub Actions runs plans and applies on demand.

## How changes deploy

GitHub Actions checks each push to `main` with the same pre-commit hooks used
locally. The checks validate OpenTofu, render the Kubernetes manifests with
Kustomize, lint workflows, and scan for secrets. CI also scans Git history for
secrets.

After the checks pass, the [promotion workflow](.github/workflows/validate.yaml)
moves the `production` tag to the validated commit. Flux watches that tag and
applies the Kubernetes manifests. To roll back a Kubernetes change, revert it on `main`
and let the workflow promote the revert.

The [website workflow](.github/workflows/deploy-website.yaml) applies changes
to the App Platform spec. Website content deploys independently when the
deployment repository receives a new build.

## Deployment guides

- [Kubernetes setup and Flux bootstrap](docs/kubernetes.md)
- [Publishing and deploying container images](apps/production/README.md)
- [OpenSearch setup and access](docs/opensearch.md)

## License

[MIT](LICENSE)
