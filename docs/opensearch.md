# Managed OpenSearch on DigitalOcean

OpenTofu defines a single-node managed OpenSearch 3.6 cluster in London
(`lon1`). GitHub Actions runs plans and applies from `main`. This stack
uses its own state and deploys independently of the website and Kubernetes.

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
| `OPENSEARCH_TRUSTED_IPV4` | JSON array of public IPv4 addresses for the clients that will connect. Use the clients' outbound addresses in a value such as `["203.0.113.10"]`. |
| `OPENSEARCH_DIGITALOCEAN_TOKEN` | DigitalOcean API token with permissions to create, read, update, and delete managed database resources |

GitHub Actions masks the bucket name and each trusted address in the
deployment log. If an existing setup stores these values as environment
variables, copy them to environment secrets before switching to these
workflows. Remove the old variables after the updated workflows are on
`main`.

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

## First deployment

1. Once the changes are on `main`, open **Actions → Deploy managed OpenSearch
   → Run workflow** and select `plan` on `main`. Expect one managed database
   cluster and one trusted-sources firewall resource.
2. Run the workflow again with `apply`. It reruns the repository checks and
   applies a fresh plan. Review the run for both resources to complete.
3. In DigitalOcean, open **Databases → opensearch-production**. Copy the
   public hostname and port, download the CA certificate, and retrieve the
   generated `doadmin` password from Connection Details. From a trusted
   address, verify the TLS connection. Curl will prompt for the password.

   ```sh
   curl --fail --show-error --silent --cacert ./ca-certificate.crt \
     --user doadmin 'https://HOST:PORT/_cluster/health'
   ```

   Check that `number_of_nodes` is `1` and the status is green or yellow.
   Replica shards can remain unassigned on a single node.

For sizing changes, update OpenTofu in Git and run `plan` before `apply`.
If a client's outbound IP changes, update `OPENSEARCH_TRUSTED_IPV4` and apply
again. Source rules are managed by OpenTofu, so use this workflow for changes
to trusted addresses.
