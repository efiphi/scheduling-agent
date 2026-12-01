# Identifiers, not secrets: the private key stays in ~/.oci and is referenced by path only.
variable "tenancy_ocid" {
  type = string
}

variable "user_ocid" {
  type = string
}

variable "fingerprint" {
  type = string
}

variable "private_key_path" {
  type    = string
  default = "~/.oci/sa_api_key.pem"
}

variable "region" {
  type    = string
  default = "eu-frankfurt-1"
}

# Always Free Ampere A1 (halved in 2026): 2 OCPUs and 12 GB in all. One server takes it all.
variable "ocpus" {
  type    = number
  default = 2
}

variable "memory_gbs" {
  type    = number
  default = 12
}

# Always Free block storage is 200 GB in all; the boot volume holds k3s's state too.
variable "boot_volume_gbs" {
  type    = number
  default = 100
}

# The same k3s as the AWS server (ADR-023), checked against its published SHA-256 (T20).
variable "k3s_version" {
  type    = string
  default = "v1.35.10+k3s1"
}

variable "k3s_sha256" {
  type    = string
  default = "0c780ef4b6275bd27c77ed64a647fa1d859b1bd60597ad420f3243c261e5ffb6"
}

# The owner's SSH public key, used only through the Bastion service (no public SSH).
variable "ssh_public_key_path" {
  type    = string
  default = "~/.oci/sa_ssh.pub"
}

# Where the owner may open Bastion sessions from. A session also needs the owner's API key
# and SSH key, so a wide list alone gives nothing.
variable "bastion_allowed_cidrs" {
  type    = list(string)
  default = ["0.0.0.0/0"]
}

# Frankfurt has three availability domains. Free A1 capacity comes and goes per domain
# ("Out of host capacity"), so the first apply may need to try each one.
variable "availability_domain_index" {
  type    = number
  default = 0
}
