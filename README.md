# samuel-cox-infra

The public site at `https://samuelcox.london` is configured as a single static
site component on DigitalOcean App Platform. App Platform serves the built
files on its CDN and manages HTTPS. The site can launch without creating a
Kubernetes cluster, a load balancer, or a Spaces state bucket.

| Path | Responsibility |
| --- | --- |
| [website/app.yaml](website/app.yaml) | App Platform release configuration for the public site |
| [Deploy static website](.github/workflows/deploy-website.yaml) | Applies the checked website spec from `main` |
| [Managed OpenSearch](docs/opensearch.md) | State backend setup, deployment, access, and monthly cost |
| [Kubernetes setup](docs/kubernetes.md) | Optional private homelab or managed DOKS setup |

## Initial website setup

1. In DigitalOcean App Platform, connect GitHub and grant the integration
   access to the private `SamuelCox/samuel-cox-website-deploy` repository. Use the
   DigitalOcean account that will authorize the deploy token.
2. In this infrastructure repository, create a GitHub Actions environment
   named `website`. Add a DigitalOcean API token as its
   `DIGITALOCEAN_APP_TOKEN` secret with access to list, create, and update
   App Platform apps. Restrict deployment to `main` if available.
3. Run **Actions → Deploy static website → Run workflow** from `main`.
   After the deployment, copy the app ID from the workflow output into the
   **repository** Actions variable `STATIC_WEBSITE_APP_ID`. Future pushes
   that change the spec or deployment workflow will update that app after
   the repository checks pass. You can also dispatch it manually to retry
   or reconcile the spec.
4. Test the reported `ondigitalocean.app` URL. Open the app's domain settings
   for `samuelcox.london` and use the records DigitalOcean supplies to replace
   the existing apex web record at the authoritative DNS provider. If the
   provider needs apex A records, use the ones shown by App Platform.
   Preserve mail and other unrelated records.
   Wait for App Platform to report the domain active, then verify
   `https://samuelcox.london`. See [App Platform domain setup](https://docs.digitalocean.com/products/app-platform/how-to/manage-domains/).

The website repository's **Verify main** workflow publishes the verified
`dist/` files into `public/` on the deployment repository's `main` branch.
App Platform auto-deploys that branch. The generated repository uses SHA-1
because [App Platform cannot read SHA-256 Git repositories](https://docs.digitalocean.com/products/app-platform/details/limits/#repository-service-limits).
If using the DigitalOcean wizard, select the deployment repository's `main`
branch and enter `public` in **Source directories** so it detects
`public/index.html` as a Static Site.
The website repository remains the source for site changes. Roll back by
reverting the relevant change in the website or infrastructure repository.

The website workflow uses its `STATIC_DEPLOY_KEY` Actions secret to push to
the generated repository. The matching write-enabled deploy key has access
only to that repository. DigitalOcean reads it through its GitHub integration.

A static-only app is eligible for a **$0 monthly base price** under
DigitalOcean's free tier, which includes **1 GiB** of outbound transfer per
app. Extra outbound transfer costs **$0.02/GiB**. Keep the CDN enabled and
watch App Platform bandwidth in the Billing dashboard. Set a
[spend alert](https://docs.digitalocean.com/platform/billing/spend-alerts/)
for the account or app. Alerts notify you about charges and usage can continue
after they fire. Review [App Platform pricing](https://docs.digitalocean.com/products/app-platform/details/pricing/).

## Working on main

Commit small changes directly to `main`. Install Python, OpenTofu at the
version in `.opentofu-version`, and `kubectl` for local validation.

```text
python -m pip install pre-commit==4.5.1
pre-commit install
pre-commit run --all-files
```

GitHub Actions repeats the checks and scans Git history for secrets. The
[Validate and promote workflow](.github/workflows/validate.yaml) moves the
`production` tag to the checked head of `main` for Flux. The tag is owned by
automation. For Kubernetes changes, fix or revert a failed change on `main`
and let the checks and promotion run again.
