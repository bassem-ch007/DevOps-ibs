# Terraform (DevOps branch)

Provision one Ubuntu Server VM on Proxmox using cloud-init: CPU/RAM, system disk on local-lvm, network attached to verified Proxmox bridge, SSH public key and guest agent. Run Terraform from a Tailscale-connected admin environment **outside** the guest being recreated. Use least-privilege Proxmox API credentials, version pins and reviewed plans. No credentials or `*.tfstate` committed. Terraform substitution for academic Vagrant requires instructor approval.
