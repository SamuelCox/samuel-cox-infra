variable "vpc_uuid" {
  description = "UUID of the London DigitalOcean VPC that contains the blog origin."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.vpc_uuid))
    error_message = "Set the UUID of the existing London VPC."
  }
}

variable "blog_private_ipv4" {
  description = "Private address of the dedicated blog Droplet from its locked state."
  type        = string
  validation {
    condition     = can(cidrnetmask("${var.blog_private_ipv4}/32")) && can(regex("^(10\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.|192\\.168\\.)", var.blog_private_ipv4))
    error_message = "Use a single RFC 1918 address without a CIDR suffix."
  }
}

variable "bootstrap_index" {
  description = "Temporarily provision the isolated blog index initializer."
  type        = bool
  default     = false
}

resource "digitalocean_database_cluster" "opensearch" {
  name                 = "opensearch-production"
  engine               = "opensearch"
  version              = "3.6"
  region               = "lon1"
  size                 = "db-s-1vcpu-2gb"
  node_count           = 1
  private_network_uuid = var.vpc_uuid

  lifecycle {
    prevent_destroy = true
  }
}

resource "digitalocean_database_firewall" "opensearch" {
  cluster_id = digitalocean_database_cluster.opensearch.id
  rule {
    type  = "ip_addr"
    value = var.blog_private_ipv4
  }
}

resource "digitalocean_database_user" "blog" {
  for_each = merge(
    { reader = "read", publisher = "readwrite" },
    var.bootstrap_index ? { initializer = "admin" } : {}
  )
  cluster_id = digitalocean_database_cluster.opensearch.id
  name       = "blog_${each.key}"

  settings {
    opensearch_acl {
      index      = "blogs"
      permission = each.value
    }
    opensearch_acl {
      index      = "blogs-v1"
      permission = each.value
    }
  }
  depends_on = [digitalocean_database_firewall.opensearch]
}

data "digitalocean_database_ca" "blog" {
  cluster_id = digitalocean_database_cluster.opensearch.id
}

output "blog_runtime" {
  sensitive = true
  value = {
    host = digitalocean_database_cluster.opensearch.private_host
    port = digitalocean_database_cluster.opensearch.port
    ca   = data.digitalocean_database_ca.blog.certificate
    users = {
      for role, user in digitalocean_database_user.blog : role => {
        username = user.name
        password = user.password
      }
    }
  }
}
