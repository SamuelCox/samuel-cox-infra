# Website Droplet

The London Droplet serves the build from
`SamuelCox/samuel-cox-website-deploy` on `samuelcox.london`. Caddy obtains and
renews a Let's Encrypt certificate on the Droplet. The stack has its own locked
Spaces state at `website/production.tfstate`.

## Provision and verify

1. In the infrastructure repo's GitHub `production` environment, set
   `WEBSITE_VPC_UUID` to the existing London VPC where the blog origin will
   have its private listener. Set `WEBSITE_ADMIN_IPV4` to your administrative
   IPv4 address with a `/32` suffix and `WEBSITE_ADMIN_SSH_KEY` to the
   fingerprint of your registered DigitalOcean SSH key. Set
   `WEBSITE_DIGITALOCEAN_TOKEN` with access to Droplets, firewalls, tags and
   Reserved IPs. The workflow also uses the existing Spaces bucket and keys.
2. Run **Deploy website Droplet** with `plan`, review it, then run with
   `apply`. Record both output addresses. From the allowed SSH source, connect
   as `root` with the registered key and run `cloud-init status --wait`.
3. Generate a dedicated pull key on the Droplet. Add its **public** key to the
   deployment repository's deploy keys with write access unchecked.

   ```sh
   sudo -u website-publisher ssh-keygen -t ed25519 -N '' \
     -f /home/website-publisher/.ssh/deploy_key
   cat /home/website-publisher/.ssh/deploy_key.pub
   systemctl start website-sync.service
   journalctl -u website-sync.service -n 25
   ```

   The timer checks for new builds every two minutes. A failed fetch or build
   validation leaves the current release serving. When a Droplet is replaced,
   repeat key setup, revoke the old key, restore any private origin configuration
   and update the origin's source allowlist.

4. Before apex DNS cutover, point a temporary preview hostname at the Reserved
   IP. Back up `/etc/caddy/Caddyfile` and use the preview hostname and the
   [Let's Encrypt staging ACME directory](https://letsencrypt.org/docs/staging-environment/)
   in that file. Run `caddy validate --config /etc/caddy/Caddyfile` and
   `systemctl reload caddy`. Verify the staging certificate and check that
   `/`, `/about/` and `/blog/` serve the site. Confirm a missing asset returns
   404, `GET /api/v1/blogs` returns 503 before the origin is configured, and
   `POST /api/v1/blogs` returns 404.

## Connect the private blog origin

Deploy blog-service with a private HTTPS listener in the same VPC. In DOKS,
manage the workload and private ingress through Flux. An
[internal DigitalOcean load balancer](https://docs.digitalocean.com/products/kubernetes/how-to/configure-load-balancers/)
can forward TLS to an ingress that requires client certificates. Allow inbound
443 from the Droplet's `website_private_ipv4` at the private edge. Require a
dedicated client certificate for this proxy, and use an origin certificate whose
SAN matches the upstream name configured in Caddy.

Install the origin CA and client certificate under `/etc/caddy`, with the client
key readable by the `caddy` service only (for example `root:caddy`, mode
`0640`). Keep the key outside Git and OpenTofu. Take
[`blog-private.caddy.example`](../tofu/digitalocean/website/files/blog-private.caddy.example),
substitute the private IP and certificate name, and install it as
`/etc/caddy-blog-upstream.caddy`. Validate and reload Caddy as above.

From the Droplet, confirm the private origin rejects clients that lack the
client certificate. Through the public site, confirm the list and search return
200 and a known post returns 200 with its HTML. Confirm public POST and PUT
requests and `/health/ready` return 404. The public site supports reading.
Publishing and editing still use the service's authorized private entry point.

## Cut over and roll back

1. Record the current DNS records and keep the App Platform deployment serving
   for rollback. Restore the original Droplet Caddyfile and reload Caddy.
2. Point the apex A record at `website_ipv4` and remove any old conflicting
   AAAA or alias records. Confirm the production certificate validates and
   repeat the site and API checks from outside the VPC.
3. If the cutover fails, restore the recorded DNS records. Retire the old App
   Platform deployment only after the new site has been verified.

The Basic Droplet is [US$6 per month](https://www.digitalocean.com/pricing/droplets).
The [Cloud Firewall](https://docs.digitalocean.com/products/networking/firewalls/details/)
and [assigned Reserved IP](https://docs.digitalocean.com/products/networking/reserved-ips/details/pricing/)
have no additional recurring charge. An additional single-node internal
[regional HTTP load balancer](https://docs.digitalocean.com/products/networking/load-balancers/details/pricing/)
would bring the incremental total to US$18 per month. The estimate excludes
taxes, transfer overages, backups and blog-service infrastructure.
