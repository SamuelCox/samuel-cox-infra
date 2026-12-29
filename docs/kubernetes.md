# Optional Kubernetes environments

The public website has its own [Droplet deployment](website.md). Start with a private
homelab for apps and OpenSearch if you have a suitable host. Use DigitalOcean
Kubernetes if you need a managed cluster later.

## Private homelab

Use a dedicated single-node K3s installation on an always-on Linux host or VM.
Install Tailscale on the host for SSH and administration. Keep Kubernetes and
OpenSearch ports on the LAN or tailnet and leave router port forwarding disabled.
Use a separate Flux entry point such as `clusters/homelab` when adding the
cluster to this repo. Give it a dedicated read-only deploy key and let it
follow the checked `production` tag from GitHub Actions.

For private web apps, add the
[Tailscale Kubernetes Operator](https://tailscale.com/docs/kubernetes-operator)
and use tailnet-only ingress. Restrict access with tailnet grants. Keep
OpenSearch on a ClusterIP Service for in-cluster clients and use private
administrative access when needed. Size memory and SSD storage for the actual
indices, and back up OpenSearch snapshots off the host before relying on it.
A single host is appropriate for experiments and can go offline independently
of the public website.

## Managed Kubernetes on DigitalOcean

The [Deploy production workflow](../.github/workflows/deploy.yaml) runs
OpenTofu and bootstraps Flux on demand from `main`. Provisioning adds ongoing
worker charges. A public Kubernetes Service of type LoadBalancer adds a
separate charge. Keep OpenSearch private and size it separately.

## One-time setup

1. Create a private **Standard Spaces** bucket in London (`lon1`) in the
   DigitalOcean control panel. Use a dedicated bucket with restricted file
   listing and [enable versioning through the Spaces API](opensearch.md#enable-state-bucket-versioning)
   so you can recover a previous state. Create the bucket separately from the
   cluster because OpenTofu needs the backend before it can plan the cluster.
2. Create a [limited Spaces access key](https://docs.digitalocean.com/products/spaces/how-to/manage-access/)
   with **Read/Write/Delete** access to that bucket only. OpenTofu writes state
   at `doks/production.tfstate` and creates and removes the adjacent lock
   object when it needs exclusive access. Add `SPACES_ACCESS_KEY_ID` and
   `SPACES_SECRET_ACCESS_KEY` as repository Actions secrets. You can reuse
   these secrets if you already set them up for managed OpenSearch.
3. Create a GitHub Actions environment named `production`. Add these
   environment variables and secrets. You can restrict the environment to
   `main` and require approval if your GitHub plan supports it.

| Environment variable | Value |
| --- | --- |
| `DOKS_VERSION` | Supported DOKS version slug, including the `-do.N` suffix |

| Environment secret | Value |
| --- | --- |
| `SPACES_STATE_BUCKET` | Name of the existing Spaces bucket in `lon1` |
| `DIGITALOCEAN_TOKEN` | DigitalOcean API token with access to manage the cluster and retrieve its kubeconfig |
| `FLUX_DEPLOY_KEY` | Private half of a dedicated, unencrypted SSH deploy key |

Register the matching public key under **Settings → Deploy keys** and leave
write access disabled. The workflow installs the private key as a
Kubernetes Secret, and Flux uses it for read-only access to this repository. See
[GitHub deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys#deploy-keys).

## First deployment

OpenTofu defaults to London (`lon1`) with three Basic workers
(`s-1vcpu-2gb`) and the standard control plane. Change the worker settings
in OpenTofu and commit the change to `main`.

1. In GitHub, open **Actions → Deploy production → Run workflow**. Select
   `main` and run `plan` to see what OpenTofu would change.
2. Dispatch `apply` to provision the cluster. It creates a fresh plan and
   applies that plan in the same run.
3. After **Validate and promote** has promoted the current revision of
   `main`, dispatch `bootstrap-flux`. The runner obtains a short-lived
   kubeconfig, applies the Flux manifests, and waits for Flux and the
   infrastructure layer to report ready.

Run `plan` and `apply` for subsequent OpenTofu changes. Kubernetes changes
deploy after promotion. See [adding applications](../apps/production/README.md)
for the first workload.

## Container images

GitHub hosts the registry at `ghcr.io/samuelcox`. This repo owns the
[shared publishing workflow](../.github/workflows/publish-image.yaml),
cluster pull access, and the image digests deployed by Flux. Each app repo
owns its Dockerfile and publishes its own package, such as
`ghcr.io/samuelcox/website`. GitHub creates the package on the first push.
See [publishing and deploying an image](../apps/production/README.md).
