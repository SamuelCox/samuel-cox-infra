terraform {
  required_version = "~> 1.13.0"

  backend "s3" {
    endpoints = {
      s3 = "https://lon1.digitaloceanspaces.com"
    }

    # Spaces uses an AWS-compatible signing region independently of the endpoint.
    region = "us-east-1"
    key    = "opensearch/production.tfstate"

    skip_credentials_validation = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    skip_s3_checksum            = true
    use_lockfile                = true
  }

  required_providers {
    digitalocean = {
      source  = "digitalocean/digitalocean"
      version = "~> 2.111.0"
    }
  }
}
