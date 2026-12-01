# Nightly database backups off the server (ADR-025), in Object Storage: free up to 20 GB
# on the Always Free tier, and a dump is under 1 MB. The server's backup script
# (user-data.sh.tftpl, step 5) uploads each dump with the server's own identity (an
# instance principal), so no key is stored on the server.
#
# The server may only add new objects: it cannot read, overwrite or delete a backup, so
# someone who takes over the server cannot wipe them. Only the owner's API key can read.

data "oci_objectstorage_namespace" "main" {
  compartment_id = var.tenancy_ocid
}

locals {
  backup_bucket = "scheduling-agent-backups"
}

resource "oci_objectstorage_bucket" "backups" {
  compartment_id = local.compartment
  namespace      = data.oci_objectstorage_namespace.main.namespace
  name           = local.backup_bucket
  access_type    = "NoPublicAccess" # encrypted at rest by Oracle by default
  storage_tier   = "Standard"
  versioning     = "Disabled" # nothing can overwrite an object, so there is nothing to keep
}

# Old backups go away by themselves after 14 days. The lifecycle rule runs as the Object
# Storage service, which needs its own permission in the compartment (Oracle's requirement).
resource "oci_identity_policy" "lifecycle" {
  compartment_id = local.compartment
  name           = "objectstorage-lifecycle"
  description    = "Lets Object Storage delete expired backups (ADR-025)"
  statements = [
    "Allow service objectstorage-${var.region} to manage object-family in compartment id ${local.compartment}",
  ]
}

resource "oci_objectstorage_object_lifecycle_policy" "backups" {
  namespace = data.oci_objectstorage_namespace.main.namespace
  bucket    = oci_objectstorage_bucket.backups.name

  rules {
    name        = "delete-after-14-days"
    action      = "DELETE"
    target      = "objects"
    is_enabled  = true
    time_amount = 14
    time_unit   = "DAYS"
  }

  depends_on = [oci_identity_policy.lifecycle]
}

# The server's identity: exactly this one instance, not anything else in the compartment.
resource "oci_identity_dynamic_group" "server" {
  compartment_id = var.tenancy_ocid
  name           = "scheduling-agent-server"
  description    = "The scheduling agent's server, for uploading backups (ADR-025)"
  matching_rule  = "ALL {instance.id = '${oci_core_instance.server.id}'}"
}

# Create only: no read, list, overwrite or delete (T18).
resource "oci_identity_policy" "backup_write" {
  compartment_id = local.compartment
  name           = "server-writes-backups"
  description    = "The server may add new backups and nothing else (ADR-025)"
  statements = [
    "Allow dynamic-group ${oci_identity_dynamic_group.server.name} to manage objects in compartment id ${local.compartment} where all {target.bucket.name = '${local.backup_bucket}', request.permission = 'OBJECT_CREATE'}",
  ]
}

output "backup_bucket" {
  value = oci_objectstorage_bucket.backups.name
}

output "backup_namespace" {
  value = data.oci_objectstorage_namespace.main.namespace
}
