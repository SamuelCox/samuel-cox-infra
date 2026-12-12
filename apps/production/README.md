# Production applications

Put the website and each hobby app in its own subdirectory with a
`kustomization.yaml`. Set the namespace to `website` or `hobby-apps` in that
file. Add the subdirectory under `resources` in this directory's
`kustomization.yaml`.

The website's public hostname is `samuelcox.london`. Use that hostname in
its public route and TLS configuration.

Pin application images to immutable digests. For the first deployment,
remove `spec.suspend` from `clusters/production/apps.yaml` in the same
commit on `main`. GitHub Actions promotes the commit after the checks pass.
For subsequent deployments, update the image digest in Git. Revert the Git
change to roll back to a previous digest.

Use SOPS-encrypted manifests for secrets stored in Git. Configure Flux
decryption and provision the key separately before referencing a secret.
See the [Flux SOPS guide](https://fluxcd.io/flux/guides/mozilla-sops/).

## Publish an app image

In this infra repo's **Settings → Actions → General → Access**, allow
workflows from your other private repositories to use the shared workflow.
In each private app repo under the same owner, put a `Dockerfile` in the
root and add a job like this to its push-to-`main` workflow. Make the
publish job depend on the app's test jobs. Replace `CHECKED_COMMIT_SHA`
with a validated commit of this infra repo.

```yaml
jobs:
  publish:
    permissions:
      contents: read
      packages: write
    uses: SamuelCox/samuel-cox-infra/.github/workflows/publish-image.yaml@CHECKED_COMMIT_SHA
```

The workflow uses the app repository's `GITHUB_TOKEN` and publishes
`ghcr.io/samuelcox/<app-repository>` with a commit SHA tag. It reports the
immutable image reference in its run summary and as the `image` output.
Public app repos can publish from their own workflow using the same
registry and token permissions.

## Pull private images in Kubernetes

After Flux bootstrap, set the `GHCR_USERNAME` variable and the
`GHCR_PULL_TOKEN` secret in this repo's `production` GitHub environment.
Use a classic GitHub PAT with `read:packages` from an account that has read
access to the private packages. Run **Deploy production → configure-registry**
to create the `ghcr-pull` Secret in the `website` and `hobby-apps` namespaces.
Update the GitHub secret and rerun that operation when rotating the token.
Public GHCR images can be pulled anonymously.

For private images, include this in the workload's Pod spec and use the
published digest for its container image.

```yaml
imagePullSecrets:
  - name: ghcr-pull
```

Commit the image digest to `main` in this infra repo. GitHub Actions
validates and promotes the change, then Flux applies it.
