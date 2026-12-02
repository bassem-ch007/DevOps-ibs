# Terraform — Proxmox Ubuntu VM provisioning (WSL admin machine)

**Status:** Terraform resource configuration committed and **not yet initialized, validated, planned or applied on your WSL machine**. The existing test of Proxmox API access and template `9000` was completed previously on your workstation and is **not** proof that this new configuration has been applied. Refer to [SPEC.md](SPEC.md), [CORRECTIONS.md](CORRECTIONS.md), [WSL_RUNBOOK.md](WSL_RUNBOOK.md).

## What is managed
One Ubuntu VM cloned from existing Proxmox template 9000, with Proxmox VM ID 200 by current sample settings, on node `lenovo-server`; cloud-init user `devops` and your **public** WSL SSH key, DHCP on verified `vmbr0`, disk on verified `local-lvm`. CPU 4 cores, memory 5120 MiB, disk 65 GiB are **proposals** only: check Proxmox host memory/storage and template boot disk before applying. No Docker/application resources are created by Terraform. Terraform runs on your WSL workstation, not on the guest.

## Files
- `versions.tf`: Terraform >=1.6, pinned BPG Proxmox provider 0.124.0. Commit `.terraform.lock.hcl` after first successful `terraform init` to pin dependency hashes.
- `providers.tf`: obtains `PROXMOX_VE_ENDPOINT` and `PROXMOX_VE_API_TOKEN` from WSL environment. No token inside Git.
- `variables.tf`: typed configuration and input validation.
- `main.tf`: cloud-init cloned VM, guest user SSH public key, DHCP, protected VM lifecycle.
- `outputs.tf`: VM identity and Ansible user. Guest IP output deliberately omitted until qemu-guest-agent status is known.
- `terraform.tfvars.example`: planning values; copy locally to `terraform.tfvars` (ignored by Git). Verify `boot_disk_interface` is actually `scsi0` from `qm config 9000`.
- `WSL_RUNBOOK.md`: actual operator commands and safety checks.

## Security and VM safety
Never commit `*.tfstate`, `*.tfvars`, `*.tfplan`, token, environment file or private SSH key. Terraform VM has `lifecycle.prevent_destroy=true`; do not edit this out merely to force a plan through. No VM reboot after updates without operator decision (`reboot_after_update=false`). `on_boot=false` prevents automatic startup after host reboot until capacity is verified; initial apply requests start. VM guest agent is **disabled by default** until `qemu-guest-agent` is confirmed installed and enabled inside template; do not risk 15-minute waits/failed shutdowns. If VM ID 200 already exists, investigate Terraform state/import instead of running apply against an unmanaged VM.

## Operational workflow
From a trusted WSL shell with the existing authorized Proxmox token:
```bash
cd ~/projects/DevOps-ibs/devops/infra/terraform  # adjust to your clone location
cp -n terraform.tfvars.example terraform.tfvars
terraform fmt -check
terraform init
terraform validate
terraform state list
terraform plan -out=devops.tfplan
terraform show devops.tfplan  # review before any apply
```
Only run `terraform apply devops.tfplan` after confirming VM ID 200 does not already exist unmanaged and the intended plan affects **only** the application VM. Do not publish state or a plan file (both may contain sensitive data). After provisioning, record the guest's DHCP address and verify `ssh devops@<guest-ip>`, then start [Ansible](../ansible/SPEC.md).

## Dependency handoff and academic caveat
Jenkins builds three existing Python Dockerfiles, publishes immutable full commit SHA images and later delegates Compose deployment to Ansible; Terraform must not be invoked on every application push. Frontend still has to meet academic containerization. The original course assignment names Vagrant; selected Terraform substitution needs academic approval or supplemental Vagrant deliverable.
