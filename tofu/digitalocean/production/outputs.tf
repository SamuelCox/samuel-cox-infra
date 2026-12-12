output "cluster_name" {
  description = "Cluster name to use when retrieving credentials with doctl."
  value       = digitalocean_kubernetes_cluster.production.name
}

output "cluster_id" {
  description = "Cluster ID used by GitHub Actions to retrieve the kubeconfig."
  value       = digitalocean_kubernetes_cluster.production.id
}
