variable "proxmox_node" {
  description = "Exact Proxmox cluster node name (check pvecm nodes or hostname)."
  type        = string
}

variable "template_vm_id" {
  description = "VMID of an EXISTING Ubuntu 24.04 cloud-init Proxmox template."
  type        = number
  validation {
    condition     = var.template_vm_id > 99 && var.template_vm_id < 1000000000
    error_message = "template_vm_id must be a valid Proxmox VM ID."
  }
}

variable "vm_id" {
  description = "VMID for the new application VM. Must not already exist."
  type        = number
  default     = 200
}

variable "vm_name" {
  description = "VM name (DNS-safe)."
  type        = string
  default     = "devops-ibs-app"
}

variable "vm_cores" {
  description = "Guest vCPU count."
  type        = number
  default     = 4
}

variable "vm_memory_mib" {
  description = "Dedicated guest memory in MiB."
  type        = number
  default     = 5120
}

variable "vm_disk_gib" {
  description = "System boot disk size in GiB. Must not be smaller than the source template disk."
  type        = number
  default     = 65
}

variable "disk_storage" {
  description = "Proxmox storage for VM disks and cloud-init."
  type        = string
  default     = "local-lvm"
}

variable "network_bridge" {
  description = "Proxmox bridge that connects the guest to the desired network."
  type        = string
  default     = "vmbr0"
}

variable "guest_username" {
  description = "Ubuntu admin username configured by cloud-init."
  type        = string
  default     = "devops"
}

variable "ssh_public_key_path" {
  description = "Absolute path on Terraform operator's machine to the SSH PUBLIC key."
  type        = string
}
