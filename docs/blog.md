# Private blog on DigitalOcean

The website stays on its existing Caddy Droplet. A second London Basic
Droplet runs two instances of the same [blog-service image](../blog/image.txt)
and a private nginx listener. Initial image from
[Verify run 52292406081](https://github.com/SamuelCox/blog-service/actions/runs/52292406081).
No Kubernetes, public API DNS record or load balancer is required.

| Caller | Allowed path | Credentials |
| --- | --- | --- |
| Visitor | Website GET list, UUID or search | None |
| Website Caddy | Private nginx GET on those paths | Website client certificate |
| Author | POST /api/v1/blogs through an SSH tunnel via the website | SSH key, author client certificate and short-lived JWT |
| Reader container | Managed private OpenSearch on TCP 25060 | Scoped read account and pinned CA |
| Publisher container | Same endpoint | Scoped readwrite account and pinned CA |

The private OpenSearch hostname presents a Let’s Encrypt chain. The installer
checks the host’s ISRG Root X1 fingerprint before mounting it for the service.
Verify the live chain before changing the pin during CA rotation.

nginx drops forwarded credentials on reads and verifies the upstream TLS
certificate. Neither container publishes a host port. Docker bridge filtering
blocks other destinations, including metadata, and host processes cannot
connect directly to port 25060. The database firewall trusts one private
IPv4. Administrators with host root, cloud control or state access remain
trusted. Protect these accounts with MFA and restrict the production environment.
This is single-host infrastructure. Expect downtime during replacement and
brief interruptions during releases.

## Bring up the host

1. Confirm [website](website.md) state exists and the existing database is
   in the same London VPC. Confirm the private database port is 25060 and
   the VPC does not overlap the Docker bridge 172.30.90.0/29. Check for
   existing consumers before removing previous trusted IPs. Back up the index.
2. Use the website's existing production VPC, admin SSH key, SSH /32 and
   Spaces settings. Set production secret `BLOG_DIGITALOCEAN_TOKEN` with
   VPC read and blog Droplet, tag and firewall management permissions.
   Run **Deploy blog Droplet** on promoted main with plan then apply.
   Record both IPs. The public address only accepts admin SSH.
3. Verify both SSH host keys through the provider console. On the blog
   host run `cloud-init status --wait` and
   `age-keygen -y /etc/blog/identity`. Save only the age public recipient
   as production secret `BLOG_RECIPIENT`. The private identity stays on
   the host. In the blog-service package settings, grant
   SamuelCox/samuel-cox-infra Read under Manage Actions access. The plan
   checks the pinned image with the job token. During configure-blog the
   runner encrypts the image and records its Docker image ID in the encrypted
   configuration. The host loads that ID offline. No registry token leaves
   the runner. Allow disk space for both the archive and unpacked image.
4. From this repo on the author's Windows PC, use PowerShell 7.4+, a TPM,
   Python 3.13+, OpenSSL 3 and authenticated GitHub CLI. Run these commands
   in a private user profile. The TLS script refuses to overwrite existing keys.

   ```powershell
   python scripts/blog-tls.py
   ./scripts/Publish-Blog.ps1 -Register
   ```

   Registration creates a non-exportable signing key using the Windows
   Platform Crypto Provider. It uploads only its public key and server
   TLS bundle to the production environment. The two client keys stay
   outside Git. Keep the author key on this machine. Neither client
   receives an OpenSearch credential. Protect the Windows account and
   disk. A process running as the author could request a signature.

## Apply the database boundary and release

Use **Deploy managed OpenSearch** on the promoted main revision. Plan
and review before each apply. The matching firewall change cuts off
old clients. Avoid applying if the database would move or be replaced.
The configuration workflow obtains runtime credentials from private state
and encrypts them to the blog host. Only ciphertext is stored as a one-day
Actions artifact. It does not require GitHub runner SSH access.

1. If the service's `blogs` alias already points at `blogs-v1` with the
   expected mapping, skip to step 2. Otherwise, only on an empty database,
   plan then apply with `bootstrap_index` enabled. Run `configure-blog`
   and deliver that run as below. Only the initializer runs. The readiness
   request creates the mapping and alias using temporary index admin.
   It has no route from nginx. Even after failure, remove the temporary
   account in step 2 before investigating or opening the origin.
2. Plan and apply with `bootstrap_index` **off**. Check the initializer
   account is absent. Run `configure-blog` again and deliver its artifact.
   Configuration follows the applied state. The checkbox only affects plans
   and applies. No cluster admin password is delivered.
3. For each delivery use the exact promoted checkout and the relevant
   successful configure run ID. Replace the example addresses and ID.

   ```powershell
   python scripts/deploy-blog.py 203.0.113.10 123456
   ```

   The installer verifies TLS readiness for each container before
   enabling nginx. If the provider denies alias HEAD requests under the
   read ACL, keep the site closed and correct the service's index checks.
   Do not give the runtime accounts admin rights.

## Connect the website

Transfer only the following files over verified SSH to a private root
directory on the website Droplet. Use the website IP for WEBSITE.

```powershell
$keys = "$HOME/.samuelcox-blog"
scp "$keys/blog-ca.pem" "$keys/website.pem" "$keys/website.key" tofu/digitalocean/website/files/blog-private.caddy.example root@WEBSITE:/root/
```

On the website, substitute the private blog IP below. Keep the original
503 snippet for rollback. The configuration uses the dedicated internal
server CA. No public certificate or new public route is needed.

```sh
cd /root
install -o root -g caddy -m 0640 website.key /etc/caddy/blog-client.key
install -m 0644 website.pem /etc/caddy/blog-client.pem
install -m 0644 blog-ca.pem /etc/caddy/blog-ca.pem
cp /etc/caddy-blog-upstream.caddy /root/previous-blog.caddy
sed 's/10.0.0.10/BLOG_PRIVATE_IP/' blog-private.caddy.example > /etc/caddy-blog-upstream.caddy
caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
```

## Publish and verify

Use a separate SSH key for publishing. Restrict its authorized_keys
entry on the website to `restrict,port-forwarding,permitopen="BLOG_PRIVATE_IP:443",command="/bin/false"`
and the admin /32. Prefer a dedicated unprivileged tunnel account with
only local forwarding enabled. Do not enable SSH agent forwarding.
From Windows, keep this tunnel running while publishing.

```powershell
ssh -N -o ExitOnForwardFailure=yes -i "$HOME/.ssh/blog" -L 127.0.0.1:9443:BLOG_PRIVATE_IP:443 tunnel@WEBSITE
```

In a second terminal, run `./scripts/Publish-Blog.ps1 -Post ./post.json`
with a JSON file containing `title` and `bodyHtml`. This creates a real
post. The JWT expires in 60 seconds plus the service's 30-second clock
tolerance. Check for HTTP 201 and the returned ID before retrying.

- Confirm public list, search and fetch by ID succeed. Public POST, PUT
  and health endpoints must return 404. A website certificate must get
  403 on a direct private POST, even with a bearer token.
- Check author POST without a JWT returns 401 and PUT returns 403.
  Missing client certificates must fail. Other VPC sources and public
  clients must be unable to reach the origin. Test that the website
  and author cannot connect directly to OpenSearch.
- Confirm the two normal ACLs and single private firewall source in
  DigitalOcean. Confirm no initializer or unexpected database users.
  Verify the nginx listener, Docker port bindings and nft rules after reboot.

## Rotation, failure and rollback

Rotate the 90-day TLS leaves before expiry. Move the old key directory to
a secure location, generate a new set, register, configure, deliver and
replace the website files together. Remove superseded keys after verification.
If the PC is lost, close the origin, rotate both client certificates and
replace the registered signing public key before reopening.
Repeat delivery if the managed private IP changes. Egress fails closed
until then. For a host replacement, update the age recipient and reapply
the database firewall. If the website moves, reapply the blog stack,
then reconfigure and deliver again.

To fail closed, restore the original 503 include and reload Caddy. For
image updates, copy the container manifest digest from a successful
blog-service main publish job into `blog/image.txt`, validate, commit and
promote. Deliver a fresh configure run. Revert the digest on main and
repeat for rollback. No Droplet recreation is needed for an image update.

## Reproduce the production checks

Install Docker with Compose v2, Python 3.13+, Git, OpenSSL 3 and the standard
repository checks. Run `pre-commit install` and `pre-commit run blog-e2e --all-files`.
On a developer machine, keep a clone of blog-service beside this checkout or
set `BLOG_SOURCE` to its path. The hook builds from a Git archive of the pinned
commit, ignoring the developer's working tree. Update SOURCE and the expected
digest in scripts/blog-e2e.py together with blog/image.txt on release.
Actions pulls the pinned GHCR image using its read-only job token.

Each run creates an internal Docker network with no published ports, an empty
OpenSearch node, TLS termination for its test endpoint, two service instances,
nginx, Caddy and a test client. Only throwaway keys are used. The test validates
HTTP responses through both proxies and direct mTLS requests to the origin.
It does not exercise DigitalOcean ACLs, DNS, public certificate issuance or a
successful publication. Check those separately when releasing.

## Public transfer budget

The two 1 TiB Droplets use eth0 for public traffic and eth1 for private
traffic. On **both** hosts, after provisioning or replacement, verify the
interfaces and existing qdisc before installing the promoted unit. Do not
replace custom traffic shaping. This is an in-place host setting, outside
cloud-init, to avoid replacing either production Droplet.

```sh
ip route show default
tc qdisc show dev eth0
install -m 0644 edge/public-egress.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now public-egress.service
tc -s qdisc show dev eth0
```

The 2,500 kbit/s token bucket per host allows about 780 GiB per 31 days
at saturation plus a 256 KiB burst. It covers static assets, TLS traffic,
error responses and SSH, including traffic via the reserved address.
Long queues drop packets. Saturation can slow visitors and administrators.
Private traffic stays outside the shaper. For rollback, disable and stop
public-egress.service and restore the previous qdisc if necessary.

nginx shares five reads per second and 15 excess burst requests across
the website, including search. Excess reads get 429. Publishing has a
separate certificate and is outside this bucket. A busy client can consume
the shared read budget. Review monthly team transfer and alerts separately.
[DigitalOcean pools transfer](https://docs.digitalocean.com/platform/billing/bandwidth/)
across the team. This limit cannot cap other resources or the total invoice.
