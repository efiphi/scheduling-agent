# The Oracle cloud server (ADR-025): everything in its own compartment, one public subnet.
# Only HTTP and HTTPS come in from the internet. SSH and the Kubernetes API are open only
# inside the network, which the Bastion service reaches on the owner's behalf (bastion.tf).

resource "oci_identity_compartment" "main" {
  compartment_id = var.tenancy_ocid
  name           = "scheduling-agent"
  description    = "The scheduling agent's cloud server (ADR-025)"
  enable_delete  = true # `terraform destroy` removes it too
}

locals {
  compartment = oci_identity_compartment.main.id
  vcn_cidr    = "10.30.0.0/16"
}

resource "oci_core_vcn" "main" {
  compartment_id = local.compartment
  cidr_blocks    = [local.vcn_cidr]
  display_name   = "scheduling-agent"
  dns_label      = "sa"
}

resource "oci_core_internet_gateway" "main" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.main.id
  display_name   = "scheduling-agent"
}

resource "oci_core_route_table" "public" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.main.id
  display_name   = "scheduling-agent-public"
  route_rules {
    destination       = "0.0.0.0/0"
    network_entity_id = oci_core_internet_gateway.main.id
  }
}

resource "oci_core_security_list" "server" {
  compartment_id = local.compartment
  vcn_id         = oci_core_vcn.main.id
  display_name   = "scheduling-agent-server"

  # Out to the internet: Google, Meta, Anthropic, GitHub, registries. Per pod, the
  # NetworkPolicies decide who may go where.
  egress_security_rules {
    destination = "0.0.0.0/0"
    protocol    = "all"
  }

  # HTTP for Let's Encrypt and the redirect; HTTPS for the web app, Meta and Google.
  dynamic "ingress_security_rules" {
    for_each = [80, 443]
    content {
      source   = "0.0.0.0/0" #trivy:ignore:OCI-0001 public by design: Meta and Google call in
      protocol = "6"
      tcp_options {
        min = ingress_security_rules.value
        max = ingress_security_rules.value
      }
    }
  }

  # SSH and the Kubernetes API: from inside the network only, that is, from the Bastion.
  dynamic "ingress_security_rules" {
    for_each = [22, 6443]
    content {
      source   = local.vcn_cidr
      protocol = "6"
      tcp_options {
        min = ingress_security_rules.value
        max = ingress_security_rules.value
      }
    }
  }
}

resource "oci_core_subnet" "public" {
  compartment_id    = local.compartment
  vcn_id            = oci_core_vcn.main.id
  cidr_block        = "10.30.1.0/24"
  display_name      = "scheduling-agent-public"
  dns_label         = "public"
  route_table_id    = oci_core_route_table.public.id
  security_list_ids = [oci_core_security_list.server.id]
  # The server gets the reserved address (server.tf), not a changing ephemeral one.
  prohibit_public_ip_on_vnic = false
}
