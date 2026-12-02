# Terraform — Proxmox VM provisioning specification
**Owner:** DevOps | **Status:** initial Terraform .tf implementation committed (provider 0.124.0, Ubuntu template clone, VM settings); WSL init/validate/plan/apply and live Proxmox verification still pending. Related: [CORRECTIONS.md](CORRECTIONS.md), [Ansible](../ansible/SPEC.md), [deployment](../../deployment/SYSTEM_SPEC.md).
## Scope
Provision exactly one Ubuntu VM via Proxmox API hosted on existing Lenovo Proxmox node. Terraform owns VM existence and infrastructure settings only (cloud-init image, VM ID/name, CPU/RAM/disk/network, SSH public key, guest agent), not Docker service installation, PostgreSQL schema or application deployment. Ansible configures inside guest after VM creation. Jenkins triggers reviewed release deployment rather than duplicating VM resource ownership.
## Existing planning inputs (not confirmed production values)
Prior repo notes propose Proxmox node `lenovo-server`, VM ID 200, Ubuntu, 4 vCPU, ~5GiB RAM, ~65GiB disk; these are examples requiring resource measurement, not verified capacity. Host may have only 7.5GiB RAM at inspection; leave enough headroom for Proxmox and monitoring. Confirm Proxmox bridge, datastore/local-lvm, image/template and guest agent, SSH, gateway, Tailscale route.
## Current implementation and outstanding verification
The tracked files are `versions.tf`, `providers.tf`, `variables.tf`, `main.tf`, `outputs.tf`, and `terraform.tfvars.example`. The guest-agent toggle defaults **off** until template 9000 guest agent is confirmed running; DHCP address is obtained separately. The resource has `prevent_destroy` and does not permit unattended VM reboots. Follow [WSL runbook](WSL_RUNBOOK.md) before any apply.

## Required verification
Version-pinned Terraform/provider; typed variables and tfvars example; VM/cloud-init resource definition; remote/local safe state approach with .gitignore, outputs for private VM IP/SSH/inventory handoff. Obtain least-privilege Proxmox token from Vault/CI, never commit token/state files. Run `terraform init`, `fmt`, `validate`, reviewed `plan`, then controlled apply from an admin environment **outside the VM** over Tailscale. Ensure plan is reversible and VM deletion requires conscious review.
## Academic conflict
The academic brief explicitly requires Vagrant; approved Q30 chooses Terraform. Instructor approval or a separate Vagrant demonstration is still unresolved. Do not silently claim compliance.
## Acceptance
Provide actual .tf, redacted plan/apply output, created VM SSH reachability and resources, guest cloud-init complete, Proxmox host resource budget, idempotent plan afterward; then hand over target to Ansible.
