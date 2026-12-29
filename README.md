# samuel-cox-infra

Infrastructure for Samuel Cox's [personal website](https://samuelcox.london)
and private blog on DigitalOcean, with optional Kubernetes.

## What this repo manages

| Component | Configuration |
| --- | --- |
| Website | [London Droplet stack](tofu/digitalocean/website) |
| Blog | [Private blog Droplet](tofu/digitalocean/blog) |
| Kubernetes | [DigitalOcean Kubernetes stack](tofu/digitalocean/production) and [Flux entry point](clusters/production) |
| OpenSearch | [Managed OpenSearch stack](tofu/digitalocean/opensearch) |

Caddy serves the static website over HTTPS. The website's existing CI publishes
verified builds to the private deployment repository, which the Droplet polls
with a read-only deploy key.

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

The [website workflow](.github/workflows/deploy-website.yaml) plans and applies
the Droplet stack on demand. Website content deploys independently when the
deployment repository receives a new build.

## Deployment guides

- [Deploy the private blog and publish posts](docs/blog.md)
- [Kubernetes setup and Flux bootstrap](docs/kubernetes.md)
- [Website cutover and private blog access](docs/website.md)
- [Publishing and deploying container images](apps/production/README.md)
- [OpenSearch setup and access](docs/opensearch.md)

## License

[MIT](LICENSE)
