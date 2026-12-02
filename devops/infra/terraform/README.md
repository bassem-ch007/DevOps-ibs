# Terraform — Proxmox VE

**Infrastructure:** Terraform `1.17.2` · `bpg/proxmox` `0.124.0` · Proxmox VE REST API

Proxmox exposes an HTTPS REST API on port `8006`. Terraform uses the **BPG Proxmox provider** to interact with that API and create or manage virtual machines. Proxmox does not include a native Terraform API.

## Architecture

```text
Terraform (lenovo-server)
    │ HTTPS / API token / TLS certificate
    ▼
Proxmox VE REST API :8006
    │ Clone Ubuntu cloud-init template 9000
    ▼
VM 200 — devops-ibs-app
    │ Cloud-init: SSH public key for devops
    ▼
SSH / Ansible from lenovo-server
```

## Terraform files

| File | Responsibility |
| --- | --- |
| `versions.tf` | Terraform version and provider constraints |
| `providers.tf` | Proxmox provider configuration |
| `variables.tf` | Declared VM configuration inputs |
| `terraform.tfvars.example` | Example VM settings (non-sensitive) |
| `terraform.tfvars` | Active VM settings (not committed) |
| `main.tf` | VM resource: clone, compute, storage, network, cloud-init |
| `outputs.tf` | VM identifiers and SSH username |
| `ubuntu-admin.pub` | SSH public key injected through cloud-init |
| `.proxmox.env.example` | Empty environment-variable template |
| `.proxmox.env` | Active API endpoint, token and TLS trust settings (not committed) |
| `.terraform.lock.hcl` | Locked provider versions and checksums |
| `terraform.tfstate` | State of Terraform-managed resources (not committed) |

## Authentication

| Channel | Credential or trust | Purpose |
| --- | --- | --- |
| Terraform → Proxmox REST API | `PROXMOX_VE_API_TOKEN` | API authentication and VM management |
| Terraform → Proxmox REST API | `SSL_CERT_FILE` → Proxmox CA PEM | Verify HTTPS certificate |
| Proxmox → Ubuntu VM | `/root/.ssh/ansible-devops-ibs` (private key) | SSH and Ansible |
| VM cloud-init | `ubuntu-admin.pub` (public key) | Authorize `devops` access |

**API token and SSH keys serve different purposes.** The token authorizes VM management through Proxmox; the SSH key authorizes login to the guest. The CA PEM validates TLS and is not a secret credential.

## VM 200

| Property | Value |
| --- | --- |
| Proxmox node | `lenovo-server` |
| Template | `9000` — Ubuntu 24.04 cloud-init |
| VM ID / name | `200` / `devops-ibs-app` |
| CPU / RAM | 4 vCPUs / 4608 MiB |
| Disk | 65 GiB, `local-lvm` |
| Network | `vmbr0`, DHCP |
| Guest user | `devops` |
| SSH controller | Proxmox host / Ansible key |
