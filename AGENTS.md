# Repository instructions

## Trunk-based development

- Use `main` as the sole development branch. Make small commits and push directly to `main`.
- Install the repository's pre-commit hooks. Run the checks before committing and resolve failures before pushing.
- Run tfsec on OpenTofu changes through the shared pre-commit and GitHub Actions checks. Resolve findings before promotion or deployment.
- Every push to `main` must pass GitHub Actions validation before its Kubernetes changes can deploy. Fix or revert a failed change on `main`.
- GitHub Actions owns the `production` tag that Flux watches. Leave tag updates to the promotion job. Roll back by reverting the relevant change on `main` and letting the checks and promotion run again.

## Infrastructure and deployments

- Use OpenTofu for infrastructure as code. Use the version pinned in `.opentofu-version` and commit provider lockfile changes.
- Run production OpenTofu plans and applies and Flux bootstrap from GitHub Actions only. Local commands may run credential-free formatting, validation, and Kustomize builds.
- OpenTofu owns the DigitalOcean Kubernetes cluster. Flux owns Kubernetes resources and application releases. Use Git to change the desired state.
- Keep the initial production cluster in London with three Basic workers and the standard control plane to keep costs low. Size OpenSearch separately when it is ready to deploy.
- The public website hostname is `samuelcox.london`.
- Use GitHub Container Registry for our app images. Publish each image from its app repository with that repository's GitHub Actions token. Deploy immutable digests through this repo and give Kubernetes read-only registry credentials through GitHub Actions.
- Store OpenTofu production state in the private DigitalOcean Spaces bucket in London. Keep S3 state locking enabled and keep the bucket independent of the cluster stack.
- Keep credentials and OpenTofu state outside Git. Use GitHub environment secrets for deployment credentials and SOPS-encrypted manifests for application secrets committed to Git.
