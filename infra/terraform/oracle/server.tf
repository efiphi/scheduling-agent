# One Always Free Ampere A1 server (ADR-025). Not spot: Oracle does not take it back while
# it is in use. It may reclaim an Always Free server that looks idle for 7 days (CPU at the
# 95th percentile under 20%, and for A1 low memory use too); this stack keeps about a third
# of the memory in use, and Oracle warns by email first.

data "oci_identity_availability_domains" "all" {
  compartment_id = var.tenancy_ocid
}

# Oracle Linux 9 for ARM, the newest build; pinned in the state after the first apply, and
# ignored afterwards (lifecycle below) so a newer image never replaces the server.
data "oci_core_images" "ol9" {
  compartment_id           = local.compartment
  operating_system         = "Oracle Linux"
  operating_system_version = "9"
  shape                    = "VM.Standard.A1.Flex"
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

resource "oci_core_instance" "server" {
  compartment_id      = local.compartment
  availability_domain = data.oci_identity_availability_domains.all.availability_domains[var.availability_domain_index].name
  display_name        = "scheduling-agent"
  shape               = "VM.Standard.A1.Flex"

  shape_config {
    ocpus         = var.ocpus
    memory_in_gbs = var.memory_gbs
  }

  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ol9.images[0].id
    boot_volume_size_in_gbs = var.boot_volume_gbs
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.public.id
    assign_public_ip = false # the reserved address below, which survives a rebuild
    hostname_label   = "server"
  }

  # The Bastion plugin lets the Bastion service open SSH sessions to this server.
  agent_config {
    plugins_config {
      name          = "Bastion"
      desired_state = "ENABLED"
    }
  }

  # IMDSv2 only: a pod that reaches the metadata address cannot use plain GET requests.
  instance_options {
    are_legacy_imds_endpoints_disabled = true
  }

  metadata = {
    ssh_authorized_keys = trimspace(file(pathexpand(var.ssh_public_key_path)))
    user_data = base64encode(templatefile("${path.module}/user-data.sh.tftpl", {
      k3s_version      = var.k3s_version
      k3s_sha256       = var.k3s_sha256
      backup_namespace = data.oci_objectstorage_namespace.main.namespace
      backup_bucket    = local.backup_bucket
    }))
  }

  lifecycle {
    ignore_changes = [source_details[0].source_id, metadata]
  }
}

data "oci_core_vnic_attachments" "server" {
  compartment_id = local.compartment
  instance_id    = oci_core_instance.server.id
}

data "oci_core_private_ips" "server" {
  vnic_id = data.oci_core_vnic_attachments.server.vnic_attachments[0].vnic_id
}

# A reserved public address: the DNS record points here (infra/terraform/dns), and it stays
# the same if the server is ever rebuilt. Always Free includes it.
resource "oci_core_public_ip" "server" {
  compartment_id = local.compartment
  lifetime       = "RESERVED"
  display_name   = "scheduling-agent"
  private_ip_id  = data.oci_core_private_ips.server.private_ips[0].id
}
