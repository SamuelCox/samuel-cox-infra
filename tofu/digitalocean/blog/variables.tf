variable "vpc_uuid" {
  description = "UUID of the London DigitalOcean VPC that contains the blog origin."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", var.vpc_uuid))
    error_message = "Set the UUID of the existing London VPC."
  }
}

variable "admin_ssh_key" {
  description = "Fingerprint of an existing DigitalOcean administrator SSH key."
  type        = string

  validation {
    condition     = can(regex("^([0-9a-fA-F]{2}:){15}[0-9a-fA-F]{2}$", var.admin_ssh_key))
    error_message = "Set the colon-separated DigitalOcean SSH key fingerprint."
  }
}

variable "admin_ipv4" {
  description = "Single trusted administrator IPv4 address in /32 notation."
  type        = string

  validation {
    condition     = endswith(var.admin_ipv4, "/32") && can(cidrnetmask(var.admin_ipv4))
    error_message = "Set a trusted IPv4 address in /32 notation."
  }
}

variable "website_private_ipv4" {
  description = "Private source address of the Caddy Droplet from the website state."
  type        = string
  validation {
    condition     = can(cidrnetmask("${var.website_private_ipv4}/32")) && can(regex("^(10\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.|192\\.168\\.)", var.website_private_ipv4))
    error_message = "Use a single RFC 1918 address without a CIDR suffix."
  }
}
