output "vm_id" {
  description = "Proxmox VM identifier for read-only checks and Ansible inventory handoff."
  value       = proxmox_virtual_environment_vm.app.vm_id
}

output "vm_name" {
  description = "Created VM name."
  value       = proxmox_virtual_environment_vm.app.name
}

output "proxmox_node" {
  description = "Proxmox node hosting the VM."
  value       = proxmox_virtual_environment_vm.app.node_name
}

output "ansible_ssh_user" {
  description = "Cloud-init SSH user to configure via Ansible."
  value       = var.guest_username
}

# Intentionally do not assume guest IP without a confirmed, running guest
# agent. Read the DHCP lease / guest interface after initial provisioning.
