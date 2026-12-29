data "digitalocean_vpc" "blog" {
  id = var.vpc_uuid
}

resource "digitalocean_tag" "blog" {
  name = "production-blog"
}

# Package updates, DNS and GHCR use changing addresses. The host also
# filters forwarded container traffic separately from these host services.
#tfsec:ignore:digitalocean-compute-no-public-egress
resource "digitalocean_firewall" "blog" {
  name = "production-blog"
  tags = [digitalocean_tag.blog.name]

  inbound_rule {
    protocol         = "tcp"
    port_range       = "443"
    source_addresses = ["${var.website_private_ipv4}/32"]
  }

  inbound_rule {
    protocol         = "tcp"
    port_range       = "22"
    source_addresses = [var.admin_ipv4]
  }

  dynamic "outbound_rule" {
    for_each = toset(["53", "80", "443"])
    content {
      protocol              = "tcp"
      port_range            = outbound_rule.value
      destination_addresses = ["0.0.0.0/0"]
    }
  }

  outbound_rule {
    protocol              = "udp"
    port_range            = "53"
    destination_addresses = ["0.0.0.0/0"]
  }

  outbound_rule {
    protocol              = "tcp"
    port_range            = "25060"
    destination_addresses = [data.digitalocean_vpc.blog.ip_range]
  }

  lifecycle {
    precondition {
      condition     = data.digitalocean_vpc.blog.region == "lon1" && cidrcontains(data.digitalocean_vpc.blog.ip_range, var.website_private_ipv4)
      error_message = "The website must be in the London blog VPC."
    }
  }
}

resource "digitalocean_droplet" "blog" {
  name       = "production-blog"
  region     = "lon1"
  image      = "ubuntu-24-04-x64"
  size       = "s-1vcpu-1gb"
  vpc_uuid   = var.vpc_uuid
  ssh_keys   = [var.admin_ssh_key]
  monitoring = true
  tags       = [digitalocean_tag.blog.name]

  user_data = "#cloud-config\n${yamlencode({
    package_update = true
    packages       = ["age", "docker.io", "nginx", "nftables", "unattended-upgrades"]
    write_files = [{
      path        = "/etc/ssh/sshd_config.d/00-blog.conf"
      permissions = "0644"
      content     = "PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\nDisableForwarding yes\n"
    }]
    runcmd = [
      ["systemctl", "reload", "ssh"],
      ["systemctl", "disable", "--now", "nginx"],
      ["unlink", "/etc/nginx/sites-enabled/default"],
      ["install", "-d", "-m", "0700", "/etc/blog"],
      ["age-keygen", "-o", "/etc/blog/identity"],
      ["systemctl", "enable", "--now", "docker"]
    ]
  })}"

  depends_on = [digitalocean_firewall.blog]
}

output "blog_private_ipv4" {
  value = digitalocean_droplet.blog.ipv4_address_private
}

output "blog_ipv4" {
  description = "SSH administration only."
  value       = digitalocean_droplet.blog.ipv4_address
}

output "website_private_ipv4" {
  value = var.website_private_ipv4
}

output "blog_vpc_uuid" {
  value = digitalocean_droplet.blog.vpc_uuid
}
