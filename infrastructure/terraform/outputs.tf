output "vm_id" {
  description = "Created Proxmox VM identifier."
  value       = proxmox_virtual_environment_vm.app.vm_id
}

output "vm_name" {
  description = "VM name to inspect in Proxmox."
  value       = proxmox_virtual_environment_vm.app.name
}

output "network_note" {
  description = "DHCP is configured; check Proxmox/guest console or DHCP leases for its IPv4 before Ansible."
  value       = "Guest uses DHCP on ${var.network_bridge}; locate its IPv4 after first boot."
}
