# The owner's way in, instead of public SSH (like SSM on AWS, ADR-023). The Bastion service
# is free; each session lives at most three hours and needs the owner's API key to create.
# deploy/oracle/kube.sh opens one and forwards the Kubernetes API to localhost.
resource "oci_bastion_bastion" "main" {
  compartment_id               = local.compartment
  bastion_type                 = "STANDARD"
  name                         = "scheduling-agent"
  target_subnet_id             = oci_core_subnet.public.id
  client_cidr_block_allow_list = var.bastion_allowed_cidrs
  max_session_ttl_in_seconds   = 10800
}
