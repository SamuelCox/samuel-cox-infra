variable "trusted_ipv4" {
  description = "Public IPv4 addresses allowed to connect to OpenSearch."
  type        = set(string)

  validation {
    condition = length(var.trusted_ipv4) > 0 && alltrue([
      for ip in var.trusted_ipv4 : can(cidrnetmask("${ip}/32"))
    ])
    error_message = "Provide at least one public IPv4 address without a CIDR suffix."
  }
}

resource "digitalocean_database_cluster" "opensearch" {
  name       = "opensearch-production"
  engine     = "opensearch"
  version    = "3.6"
  region     = "lon1"
  size       = "db-s-1vcpu-2gb"
  node_count = 1
}

resource "digitalocean_database_firewall" "opensearch" {
  cluster_id = digitalocean_database_cluster.opensearch.id

  dynamic "rule" {
    for_each = var.trusted_ipv4
    content {
      type  = "ip_addr"
      value = rule.value
    }
  }
}
