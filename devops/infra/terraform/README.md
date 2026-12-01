# Terraform — Proxmox VM as code (DevOps)
**Source of truth:** [SPEC.md](SPEC.md) · **Implementation tasks:** [CORRECTIONS.md](CORRECTIONS.md) · **Deployment handoff:** [../../deployment/SYSTEM_SPEC.md](../../deployment/SYSTEM_SPEC.md).

## Purpose and isolation
Terraform provisions **one Ubuntu Server guest** via the Proxmox API on the existing Lenovo hypervisor. It does not install or launch Docker containers, create SQL tables, manage Gmail, or modify Gateway/Transcriber/Renderer source. Those are separate Ansible/Compose and application-owner tasks.

## Planned inputs from tracked example
[terraform.tfvars.example](terraform.tfvars.example) lists `proxmox_node="lenovo-server"`, `template_vm_id=9000`, `vm_id=200`, `vm_name="devops-ibs-app"`, `vm_cores=4`, `vm_memory_mib=5120`, `vm_disk_gib=65`, `disk_storage="local-lvm"`, `network_bridge="vmbr0"`, `guest_username="devops"`, `ssh_public_key_path="~/.ssh/id_ed25519.pub"`. **Example values only**. Check `qm config 9000`, VM ID availability, datastore/bridge, host free RAM/storage, Tailscale reachability and actual SSH key path before planning. Host resources may be too small for a 5 GiB guest plus Jenkins/Nagios; do not assume adequacy.

## Intended repo contents still to implement
`versions.tf` with pinned Proxmox provider and Terraform requirement; `providers.tf` for API configuration via environment/secret; `variables.tf` with types and validation; `main.tf` for VM clone/cloud-init/storage/network; `outputs.tf` for guest IP/SSH handoff; `terraform.tfvars.example` remains illustrative. **These .tf files are NOT in main yet**; this README is not a claim of provisioning.

## Safe operator commands (after .tf implementation)
Run on a Tailscale-connected admin machine, **not inside the VM being provisioned**:
```bash
cd devops/infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars   # edit local, ignored values
terraform fmt -check
terraform init
terraform validate
terraform plan -out=devops.tfplan
# Review the plan and verify it targets only the intended Proxmox VM.
terraform apply devops.tfplan
```
Use least-privilege Proxmox API token from a secure local environment; never commit provider credentials, `terraform.tfvars`, `.tfstate` or plan file. Store state safely and review every destruction/recreation. Cloud-init creates SSH access for Ansible, not application secrets. Record resource consumption and a no-change follow-up plan.

## Next owner handoff
After the Ubuntu VM boots, export private guest connection information to [Ansible](../ansible/SPEC.md) and run idempotent OS/Docker setup, then Jenkins SHA-tagged deployment via [CI/CD](../../deployment/CICD.md). Academic Vagrant requirement remains a **separate unresolved compliance issue**, despite approved Terraform approach.
