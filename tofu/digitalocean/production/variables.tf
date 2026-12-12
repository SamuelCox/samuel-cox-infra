variable "cluster_name" {
  description = "Name of the DigitalOcean Kubernetes cluster."
  type        = string
  default     = "production"
}

variable "region" {
  description = "DigitalOcean region slug."
  type        = string
  default     = "lon1"
}

variable "kubernetes_version" {
  description = "Supported DigitalOcean Kubernetes version slug."
  type        = string
}

variable "node_size" {
  description = "DigitalOcean worker size slug."
  type        = string
  default     = "s-1vcpu-2gb"
}

variable "node_count" {
  description = "Number of workers in the default node pool."
  type        = number
  default     = 3

  validation {
    condition     = var.node_count >= 1 && floor(var.node_count) == var.node_count
    error_message = "Node count must be a positive whole number."
  }
}
