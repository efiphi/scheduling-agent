output "public_ip" {
  description = "The server's reserved address: the A record in infra/terraform/dns"
  value       = oci_core_public_ip.server.ip_address
}

output "private_ip" {
  value = data.oci_core_private_ips.server.private_ips[0].ip_address
}

output "instance_id" {
  value = oci_core_instance.server.id
}

output "bastion_id" {
  value = oci_bastion_bastion.main.id
}
