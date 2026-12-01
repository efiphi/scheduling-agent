terraform {
  required_version = "~> 1.17.0"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.28.1"
    }
  }

  # Local, git-ignored, like the Oracle stack's (ADR-025): the S3 state bucket went with AWS.
  # It holds only two DNS records and no secrets; the Cloudflare token comes from the env.
  backend "local" {}
}


# A token scoped to this one zone, DNS edit only (deploy/compose/.env, never committed).
provider "cloudflare" {
  api_token = var.cloudflare_api_token
}
