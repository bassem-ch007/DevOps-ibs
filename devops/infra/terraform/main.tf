# One disposable-to-recreate *configuration* but protected against accidental
# Terraform destroy/replacement. Terraform runs on the Proxmox host outside the guest.
#
# Prerequisites:
# - Template var.template_vm_id is already an Ubuntu cloud-init template.
# - Existing boot disk interface matches boot_disk_interface.
# - Proxmox API credentials are provided by the operator's environment.
# - The selected RAM/disk/bridge are confirmed on the Proxmox host.

resource "proxmox_virtual_environment_vm" "app" {
  name        = var.vm_name
  description = "DevOps-ibs application VM; managed by Terraform from Proxmox"
  node_name   = var.proxmox_node
  vm_id       = var.vm_id

  # On a small host, do not power-on automatically after Proxmox host reboot
  # until the operator has confirmed the runtime resource budget.
  on_boot = false
  started = true

  clone {
    vm_id        = var.template_vm_id
    datastore_id = var.disk_storage
    full         = true
  }

  cpu {
    cores   = var.vm_cores
    sockets = 1
    type    = "host"
  }

  memory {
    dedicated = var.vm_memory_mib
    floating  = 0
  }

  disk {
    interface    = var.boot_disk_interface
    datastore_id = var.disk_storage
    size         = var.vm_disk_gib
  }

  network_device {
    bridge = var.network_bridge
    model  = "virtio"
  }

  initialization {
    datastore_id = var.disk_storage

    ip_config {
      ipv4 {
        address = "dhcp"
      }
    }

    user_account {
      username = var.guest_username
      keys     = [trimspace(file(pathexpand(var.ssh_public_key_path)))]
    }
  }

  # Disabled unless the template actually runs qemu-guest-agent. Enabling the
  # Proxmox agent without the guest service can make VM operations hang.
  agent {
    enabled = var.guest_agent_enabled
  }

  # Terraform must not destroy a real guest or silently reboot it as part of
  # an otherwise routine CI/CD or configuration change.
  reboot_after_update = false

  lifecycle {
    prevent_destroy = true

    precondition {
      condition     = var.vm_id != var.template_vm_id
      error_message = "The target VM ID must differ from the template VM ID."
    }
  }
}
