# samuel-cox-infra

OpenTofu provisions the DigitalOcean Kubernetes cluster. Flux reconciles the
platform and workloads from the latest revision promoted by GitHub Actions
to the `production` tag. The production website
will be served at `https://samuelcox.london`.

| Path | Responsibility |
| --- | --- |
| `tofu/digitalocean/production/` | DigitalOcean managed Kubernetes cluster |
| `clusters/production/` | Flux entry point and reconciliation order |
| `infrastructure/production/` | Namespaces and future shared cluster services |
| `apps/production/` | Website and hobby app deployments |

There is one cluster target, `production`. Flux reconciles infrastructure
first. Apps reconciliation starts when the first workload is added and
the apps Kustomization is resumed. The website and hobby app namespaces
are protected from Flux pruning to avoid cascading deletions.

## Working on main

Commit small changes directly to `main`. Install Python, OpenTofu at
the version in `.opentofu-version`, and `kubectl` for local validation.
From the repository root, install and run the hooks.

```text
python -m pip install pre-commit==4.5.1
pre-commit install
pre-commit run --all-files
```

The hooks check formatting, YAML, merge markers, filename conflicts, GitHub
Actions workflows, staged secrets, OpenTofu configuration, and Kustomize
rendering. tfsec scans the OpenTofu files for security misconfigurations.
GitHub repeats the checks and scans Git history after a push.
These checks use no production credentials.

When all checks pass, the [promotion workflow](.github/workflows/validate.yaml)
moves the `production` Git tag to the checked commit if it is still the head
of `main`. This is an automation-managed tag. Flux polls it for Kubernetes
changes. If a push fails checks, Flux keeps reconciling the previously
promoted revision. Fix or revert the change on `main` and let the workflow
check and promote the new commit.

## Deploy infrastructure from GitHub Actions

The [Deploy production workflow](.github/workflows/deploy.yaml) repeats the
repository checks before it runs OpenTofu or bootstraps Flux. Start it on
demand from `main`. All deployment commands run on GitHub-hosted runners.

### One-time setup

1. Create a private **Standard Spaces** bucket in London (`lon1`) in the
   DigitalOcean control panel. Use a dedicated bucket with restricted file
   listing and [enable versioning](https://docs.digitalocean.com/products/spaces/how-to/enable-versioning/)
   so you can recover a previous state. Create the bucket separately from the
   cluster because OpenTofu needs the backend before it can plan the cluster.
2. Create a [limited Spaces access key](https://docs.digitalocean.com/products/spaces/how-to/manage-access/)
   with **Read/Write/Delete** access to that bucket only. OpenTofu writes state
   at `doks/production.tfstate` and creates and removes the adjacent lock
   object when it needs exclusive access.
3. Create a GitHub Actions environment named `production`. Add these
   environment variables and secrets. You can restrict the environment to
   `main` and require approval if your GitHub plan supports it.

| Environment variable | Value |
| --- | --- |
| `SPACES_STATE_BUCKET` | Name of the existing Spaces bucket in `lon1` |
| `DOKS_VERSION` | Supported DOKS version slug, including the `-do.N` suffix |

| Environment secret | Value |
| --- | --- |
| `SPACES_ACCESS_KEY_ID` | ID of the dedicated Spaces access key |
| `SPACES_SECRET_ACCESS_KEY` | Secret for that Spaces access key |
| `DIGITALOCEAN_TOKEN` | DigitalOcean API token with access to manage the cluster and retrieve its kubeconfig |
| `FLUX_DEPLOY_KEY` | Private half of a dedicated, unencrypted SSH deploy key |

Register the matching public key under **Settings → Deploy keys** and leave
write access disabled. The workflow installs the private key as a
Kubernetes Secret, and Flux uses it to read this private repo. See
[GitHub deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys#deploy-keys).

### First deployment

OpenTofu defaults to London (`lon1`) with three Basic workers
(`s-1vcpu-2gb`) and the standard control plane. Change the worker settings
in OpenTofu and commit the change to `main`. The initial pool is sized for the
website and light hobby apps. Revisit worker memory and persistent storage
when adding OpenSearch.

1. In GitHub, open **Actions → Deploy production → Run workflow**. Select
   `main` and run `plan` to see what OpenTofu would change.
2. Dispatch `apply` to provision the cluster. It creates a fresh plan and
   applies that plan in the same run.
3. After **Validate and promote** has promoted the current revision of
   `main`, dispatch `bootstrap-flux`. The runner obtains a short-lived
   kubeconfig, applies the Flux manifests, and waits for Flux and the
   infrastructure layer to report ready.

Run `plan` and `apply` for subsequent OpenTofu changes. Kubernetes changes
deploy after promotion. See [adding applications](apps/production/README.md)
for the first workload.

## Container images

GitHub hosts the registry at `ghcr.io/samuelcox`. This repo owns the
[shared publishing workflow](.github/workflows/publish-image.yaml),
cluster pull access, and the image digests deployed by Flux. Each app repo
owns its Dockerfile and publishes its own package, such as
`ghcr.io/samuelcox/website`. GitHub creates the package on the first push.
See [publishing and deploying an image](apps/production/README.md).

## Publish samuelcox.london

The DigitalOcean DNS zone already exists. Website hosting and DNS delegation
are separate. You can point the domain at a DigitalOcean load balancer from
the current DNS provider, or delegate the domain to DigitalOcean.

1. Deploy the website through Flux. Configure a public route for
   `samuelcox.london` to the website Service and get the public load balancer IP.
2. If moving DNS to DigitalOcean, inventory the current zone and migrate
   records for services you want to keep before changing nameservers.
   Check whether the registrar's email forwarding depends on its DNS
   service and arrange a replacement if needed. Follow the
   [DigitalOcean DNS setup guide](https://docs.digitalocean.com/products/networking/dns/getting-started/quickstart/).
3. Set the apex `A` record for `samuelcox.london` to the load balancer's IPv4
   address in the zone that will serve the domain. Configure TLS for
   `samuelcox.london` and verify the public HTTPS endpoint.
