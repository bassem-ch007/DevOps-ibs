# Phase 1: Terraform — Ubuntu VM on Proxmox

**Work branch:** `devops`. This module is infrastructure as code, **not applied to the server**. It creates a single Ubuntu VM by cloning an existing Ubuntu 24.04 LTS cloud-init VM template. It deliberately does not create a second disk or manage runtime databases, Docker Compose, Jenkins, Cloudflare Tunnel or Nagios; that is Ansible's responsibility in the next phase.

## Architecture / responsibility

```mermaid
flowchart LR
  L[Admin laptop over Tailscale] -->|Terraform and Proxmox API 8006| P[Proxmox VE]
  P -->|Clone prepared template| VM[VM 200: Ubuntu 24.04]
  VM -->|Cloud-init SSH key + DHCP| SSH[SSH-ready guest]
  L -->|Ansible later| SSH
  SSH --> D[Docker / Jenkins / Nagios]
```

VM settings default to 4 vCPU, 5120 MiB RAM, 65 GiB disk on `local-lvm`, `vmbr0` VirtIO NIC, DHCP, Ubuntu admin user `devops`, and VMID `200`. These are initial proposals based on the known 7.5 GiB Proxmox host, **not** verified VM values. Do not apply if they conflict with actual Proxmox configuration or memory availability.

## Prerequisites and preflight — do before applying

1. From the Proxmox shell or web UI, verify exact **node name**, free VMID `200`, `local-lvm` capacity, that `vmbr0` is operational, and available RAM. Confirm the host is reachable over Tailscale from the operator laptop. Do not send the API token to chat.
2. **Prepare a reusable Ubuntu Server 24.04 cloud-init template** in Proxmox first; set a unique source VMID (example `9000` is only a placeholder). Install `cloud-init`, configure VirtIO SCSI boot disk and `scsihw` appropriately, and verify the guest cloud-init drive exists. Do not clone a non-cloud-init installation.
3. Confirm the template's boot disk is `scsi0` and no larger than requested `vm_disk_gib` (65 GiB); verify template CPU/disk/network properties before the first `plan`. `qemu-guest-agent` is optional during initial deployment; the provider has `agent.enabled=false` so it does not wait for an agent that is missing. Install the agent with Ansible and enable the VM's guest-agent setting later after the agent is running.
4. Create a restricted Proxmox API token able to clone/create/configure the target guest and use the selected storage, but not broadly modify unrelated resources. Set `PROXMOX_VE_ENDPOINT` and `PROXMOX_VE_API_TOKEN` in the **operator's local shell**; provider picks these up. Prefer valid TLS certificates; do not disable verification globally.
5. Ensure SSH **public** key exists on the operator laptop. The path in `terraform.tfvars` must be a local public-key path, never the private key.

## Files

- `versions.tf`: Terraform and provider version constraint.
- `providers.tf`: reads Proxmox API endpoint/token from operator environment.
- `variables.tf`: input variables, configurable VM settings.
- `main.tf`: VM clone, CPU/RAM/disk/NIC and cloud-init user/SSH.
- `outputs.tf`: resulting VM ID/name and DHCP note.
- `terraform.tfvars.example`: placeholders to copy locally.

## Run from an authorized laptop or admin workstation

```bash
cd infrastructure/terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars: real node, template VMID and SSH public key path.
export PROXMOX_VE_ENDPOINT='https://YOUR-PRIVATE-PROXMOX-HOST:8006/'
export PROXMOX_VE_API_TOKEN='YOUR-REAL-TOKEN'
terraform init
terraform fmt -check
terraform validate
terraform plan -out=tfplan
# Inspect plan: only new guest VM and expected disk. Apply ONLY after review.
terraform apply tfplan
terraform output
```

These commands are **documentation**, not executed. `terraform init/validate` needs internet access to download the Terraform provider. `terraform plan` needs access to Proxmox. The example strings are not real access credentials.

### Important safety and resource notes

- A Terraform state file contains infrastructure metadata and can include sensitive values. Keep it out of Git, restrict file access and encrypt stored copies. `*.tfstate`, `*.tfvars`, `*.tfplan` are ignored by the repository's existing `.gitignore`.
- VM replacements and `terraform destroy` are destructive. Inspect plans; Terraform is not a data backup mechanism. The app design uses one system disk only.
- No VM exists just because code was committed; the `apply` step performs provisioning later when authorized and connected.
- Proxmox VE is not the OS hosting containers. Never install the project Docker Engine or Jenkins on the Proxmox host.
- Proxmox VMID, node name, source template ID, private guest IP and real API endpoint were **not established from live host inspection in this step**. They must be checked before running `plan`.
- No Vagrant files are created; the academic brief explicitly mentions Vagrant, so the Terraform substitution needs professor approval.

## How this connects to Ansible

Once the VM boots with working SSH access, Ansible will configure the guest (Docker/Compose, application dependencies, Jenkins, Nagios, cloudflared, firewall, credentials). We will use the verified guest IPv4 address to generate the initial Ansible inventory. Avoid adding the entire runtime bootstrapping script inside Terraform.

Reference documentation: https://bpg.sh/docs/resources/virtual_environment_vm/ and https://bpg.sh/docs/guides/clone-vm/ .
