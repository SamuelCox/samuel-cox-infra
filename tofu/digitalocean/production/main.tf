resource "digitalocean_kubernetes_cluster" "production" {
  name          = var.cluster_name
  region        = var.region
  version       = var.kubernetes_version
  auto_upgrade  = true
  surge_upgrade = true
  ha            = false

  node_pool {
    name       = "workers"
    size       = var.node_size
    node_count = var.node_count
  }
}
