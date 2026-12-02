variable "proxmox_node" {
  description = "Actual Proxmox node name shown by pvesh/qm."
  type        = string
  validation {
    condition     = length(trimspace(var.proxmox_node)) > 0
    error_message = "proxmox_node must not be empty."
  }
}

variable "template_vm_id" {
  description = "Existing cloud-init-enabled Ubuntu TEMPLATE VM id."
  type        = number
  validation {
    condition     = var.template_vm_id >= 100 && floor(var.template_vm_id) == var.template_vm_id
    error_message = "template_vm_id must be an integer >= 100."
  }
}

variable "vm_id" {
  description = "Unique target guest VM ID. Must be different from template_vm_id."
  type        = number
  validation {
    condition     = var.vm_id >= 100 && floor(var.vm_id) == var.vm_id
    error_message = "vm_id must be an integer >= 100."
  }
}

variable "vm_name" {
  description = "Guest hostname/VM name."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?$", var.vm_name))
    error_message = "Use a lower-case DNS-style vm_name (letters, digits, hyphens)."
  }
}

variable "vm_cores" {
  description = "Virtual CPU cores for the guest; verify host headroom."
  type        = number
  validation {
    condition     = var.vm_cores >= 1 && var.vm_cores <= 8 && floor(var.vm_cores) == var.vm_cores
    error_message = "vm_cores must be an integer in [1,8]."
  }
}

variable "vm_memory_mib" {
  description = "Dedicated guest RAM in MiB; confirm host capacity before apply."
  type        = number
  validation {
    condition     = var.vm_memory_mib >= 1024 && floor(var.vm_memory_mib) == var.vm_memory_mib
    error_message = "vm_memory_mib must be an integer >= 1024."
  }
}

variable "vm_disk_gib" {
  description = "Boot disk size in GiB; cannot be smaller than template boot disk."
  type        = number
  validation {
    condition     = var.vm_disk_gib >= 16 && floor(var.vm_disk_gib) == var.vm_disk_gib
    error_message = "vm_disk_gib must be an integer >= 16."
  }
}

variable "disk_storage" {
  description = "Existing Proxmox datastore for the full cloned disk and cloud-init drive."
  type        = string
  validation {
    condition     = length(trimspace(var.disk_storage)) > 0
    error_message = "disk_storage must not be empty."
  }
}

variable "boot_disk_interface" {
  description = "Actual template boot disk interface (check qm config 9000), e.g. scsi0."
  type        = string
  default     = "scsi0"
  validation {
    condition     = can(regex("^(scsi|sata|virtio)[0-9]+$", var.boot_disk_interface))
    error_message = "boot_disk_interface must be scsiN, sataN, or virtioN."
  }
}

variable "network_bridge" {
  description = "Existing Proxmox bridge for guest networking."
  type        = string
  validation {
    condition     = length(trimspace(var.network_bridge)) > 0
    error_message = "network_bridge must not be empty."
  }
}

variable "guest_username" {
  description = "Cloud-init-created non-root Ubuntu account for Ansible SSH."
  type        = string
  default     = "devops"
  validation {
    condition     = can(regex("^[a-z_][a-z0-9_-]*$", var.guest_username))
    error_message = "guest_username must be a valid lowercase Linux account name."
  }
}

variable "ssh_public_key_path" {
  description = "Path on WSL operator workstation to existing PUBLIC SSH key only."
  type        = string
  validation {
    condition     = endswith(var.ssh_public_key_path, ".pub")
    error_message = "Only a .pub SSH public key path is accepted."
  }
}

variable "guest_agent_enabled" {
  description = "Enable only after qemu-guest-agent is installed and enabled INSIDE template 9000."
  type        = bool
  default     = false
}
