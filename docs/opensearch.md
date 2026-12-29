# Managed OpenSearch on DigitalOcean

OpenTofu defines a single-node managed OpenSearch 3.6 cluster in London
(`lon1`). GitHub Actions runs plans and applies from `main`. This stack
uses its own state and trusts only the private IP from the [blog Droplet stack](blog.md).

## Monthly cost

Budget **$19.60 USD/month** for the Basic node with 1 vCPU, 2 GiB RAM and
40 GiB of included storage. If this is your first Spaces Standard bucket,
budget **$24.60 USD/month** including the $5 Spaces subscription for state.
Prices are before tax and optional storage increases. DigitalOcean manages
updates and backups. A single node can experience downtime.
[Managed database pricing](https://www.digitalocean.com/pricing/managed-databases)
· [Spaces pricing](https://docs.digitalocean.com/products/spaces/details/pricing/)

## Bootstrap the state backend

1. In the DigitalOcean control panel, create a dedicated private Standard
   Spaces bucket in London. Restrict file listing and leave the CDN disabled.
   Keep the bucket independent of the database lifecycle. You can reuse the
   production state bucket if you already created it for DOKS.
2. Create a [limited Spaces access key](https://docs.digitalocean.com/products/spaces/how-to/manage-access/)
   with Read, Write, and Delete access to that bucket. In the infra repo's
   **Settings → Secrets and variables → Actions**, add repository secrets
   named `SPACES_ACCESS_KEY_ID` and `SPACES_SECRET_ACCESS_KEY`. OpenTofu creates
   `opensearch/production.tfstate` on the first apply and locks it with
   `opensearch/production.tfstate.tflock`. Keep the state bucket private because
   state can contain database credentials.
3. In GitHub, go to **Settings → Environments** and create or open
   `production`. Restrict deployments to `main` if your GitHub plan supports it.
   Add the following environment variables and secrets.

| Environment secret | Value |
| --- | --- |
| `SPACES_STATE_BUCKET` | Existing private Spaces bucket name |
| `OPENSEARCH_DIGITALOCEAN_TOKEN` | DigitalOcean API token with permissions to create, read, update, and delete managed database resources |

The workflow reads the blog host address from the private Spaces state.
Remove the old public trusted-address secret once the firewall change has
been verified. Check the VPC UUID against the existing database before
applying. Stop on any replacement or unexpected migration.

### Enable state bucket versioning

Spaces enables versioning through its S3-compatible API. Use a separate
full-access Spaces key locally for this bucket administration step. Keep
using the limited key in GitHub Actions for normal state access.
[DigitalOcean versioning guide](https://docs.digitalocean.com/products/spaces/how-to/enable-versioning/)
· [Spaces key permissions](https://docs.digitalocean.com/products/spaces/how-to/manage-access/)

Configure an AWS CLI profile interactively with the full-access Spaces key.
Use `us-east-1` as the signing region and the London endpoint for requests.
Replace `YOUR_BUCKET` with the name of your Space.

```sh
aws configure --profile spaces-admin
aws --profile spaces-admin --endpoint-url https://lon1.digitaloceanspaces.com s3api put-bucket-versioning --bucket YOUR_BUCKET --versioning-configuration Status=Enabled
aws --profile spaces-admin --endpoint-url https://lon1.digitaloceanspaces.com s3api get-bucket-versioning --bucket YOUR_BUCKET
```

Check that the response reports `"Status": "Enabled"`.

## Deployment and access

Follow the [blog deployment sequence](blog.md) for the first apply, index
setup, credentials and verification. The only trusted source is the private
IPv4 of the blog host. Both the website and author go through the API.
Never install the cluster administrator password on either Droplet.

The blog reader has read access to the alias and concrete index. The
publisher needs alias checks and document writes. Managed OpenSearch grants
readwrite at index scope, which also permits other mutations if the publisher
process is compromised. The private gateway restricts it to POST and the
service uses create semantics. An optional initializer has index admin
only during initial setup. The two normal accounts have no admin grant.
Reapply the firewall after a blog host address change.
