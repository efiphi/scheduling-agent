terraform {
  required_version = "~> 1.17.0"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "9.13.0" # published 11.11.2026; pinned, at least two weeks old (T20)
    }
  }

  # Local state for the first apply; moved into the state bucket (state.tf) right after,
  # with `terraform init -migrate-state` (README.md). Local state files are git-ignored.
}

# The owner's own API key (~/.oci), never in the repository. CI does not apply this stack.
provider "oci" {
  tenancy_ocid     = var.tenancy_ocid
  user_ocid        = var.user_ocid
  fingerprint      = var.fingerprint
  private_key_path = var.private_key_path
  region           = var.region
}
