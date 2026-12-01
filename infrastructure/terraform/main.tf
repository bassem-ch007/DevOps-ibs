# Terraform creates only the virtual machine. Ansible handles OS packages,
# Docker, Jenkins, Nagios, cloudflared and service credentials after SSH works.
resource "proxmox_virtual_environment_vm" "app" {
  name        = var.vm_name
  description = "DevOps-ibs Ubuntu single-VM host; Terraform managed; Ansible configured"
  node_name   = var.proxmox_node
  vm_id       = var.vm_id
  started     = true
  on_boot     = true
  tags        = ["devops-ibs", "terraform"]

  clone {
    vm_id = var.template_vm_id
  }

  cpu {
    cores   = var.vm_cores
    sockets = 1
    type    = "host"
  }

  memory {
    dedicated = var.vm_memory_mib
  }

  # The Ubuntu template should use a SCSI boot disk. Adjust interface only
  # after inspecting the source template's disk controller.
  disk {
    datastore_id = var.disk_storage
    interface    = "scsi0"
    size         = var.vm_disk_gib
    discard      = "on"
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

  operating_system {
    type = "l26"
  }

  # The template may not have a working guest agent yet. Disable its waiting
  # mechanism for this first phase. Install/start agent with Ansible later.
  agent {
    enabled = false
  }
}
