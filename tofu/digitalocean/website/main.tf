locals {
  public_ipv4 = ["0.0.0.0/0"]
  bootstrap_files = {
    "/usr/local/share/website/Caddyfile"        = "Caddyfile"
    "/etc/caddy-blog-upstream.caddy"            = "blog-unavailable.caddy"
    "/usr/local/bin/website-sync"               = "website-sync.sh"
    "/etc/systemd/system/website-sync.service"  = "website-sync.service"
    "/etc/systemd/system/website-sync.timer"    = "website-sync.timer"
    "/etc/ssh/ssh_known_hosts.d/website-github" = "../../../../clusters/production/flux-system/github-known-hosts"
    "/etc/ssh/sshd_config.d/00-website.conf"    = "sshd.conf"
  }
}

resource "digitalocean_tag" "website" {
  name = "production-website"
}

# Public ingress serves HTTP-01 and HTTPS. SSH has a separate /32 rule.
# Egress uses public endpoints with changing IPs for DNS, updates, ACME and GitHub.
#tfsec:ignore:digitalocean-compute-no-public-ingress
#tfsec:ignore:digitalocean-compute-no-public-egress
resource "digitalocean_firewall" "website" {
  name = "production-website"
  tags = [digitalocean_tag.website.name]

  dynamic "inbound_rule" {
    for_each = toset(["80", "443"])
    content {
      protocol         = "tcp"
      port_range       = inbound_rule.value
      source_addresses = local.public_ipv4
    }
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = [var.admin_ipv4]
  }

  dynamic "outbound_rule" {
    for_each = toset(["22", "53", "80", "443"])
    content {
      protocol              = "tcp"
      port_range            = outbound_rule.value
      destination_addresses = local.public_ipv4
    }
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "53"
    destination_addresses = local.public_ipv4
  }
}

resource "digitalocean_droplet" "website" {
  name       = "production-website"
  region     = "lon1"
  image      = "ubuntu-24-04-x64"
  size       = "s-1vcpu-1gb"
  vpc_uuid   = var.vpc_uuid
  ssh_keys   = [var.admin_ssh_key]
  monitoring = true
  tags       = [digitalocean_tag.website.name]

  user_data = "#cloud-config\n${yamlencode({
    package_update = true
    packages       = ["caddy", "git", "unattended-upgrades"]
    users = [
      "default",
      { name = "website-publisher", system = true, lock_passwd = true, shell = "/usr/sbin/nologin" }
    ]
    write_files = [
      for destination, source in local.bootstrap_files : {
        path        = destination
        permissions = destination == "/usr/local/bin/website-sync" ? "0755" : "0644"
        content     = replace(file("${path.module}/files/${source}"), "\r\n", "\n")
      }
    ]
    runcmd = [
      ["install", "-d", "-o", "website-publisher", "-g", "website-publisher", "-m", "0755", "/srv/website"],
      ["install", "-d", "-o", "website-publisher", "-g", "website-publisher", "-m", "0700", "/home/website-publisher/.ssh"],
      ["systemctl", "reload", "ssh"],
      ["install", "-m", "0644", "/usr/local/share/website/Caddyfile", "/etc/caddy/Caddyfile"],
      ["caddy", "validate", "--config", "/etc/caddy/Caddyfile"],
      ["systemctl", "enable", "--now", "caddy"],
      ["systemctl", "reload", "caddy"],
      ["systemctl", "daemon-reload"],
      ["systemctl", "enable", "--now", "website-sync.timer"]
    ]
  })}"

  depends_on = [digitalocean_firewall.website]
}

resource "digitalocean_reserved_ip" "website" {
  region = digitalocean_droplet.website.region
}

resource "digitalocean_reserved_ip_assignment" "website" {
  ip_address = digitalocean_reserved_ip.website.ip_address
  droplet_id = digitalocean_droplet.website.id
}

output "website_ipv4" {
  description = "Stable IPv4 address for the website DNS A record."
  value       = digitalocean_reserved_ip.website.ip_address
}

output "website_private_ipv4" {
  description = "Website source address to allow at the private blog origin."
  value       = digitalocean_droplet.website.ipv4_address_private
}
