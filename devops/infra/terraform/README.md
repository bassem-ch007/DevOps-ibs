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


## How this fits the implemented release flow

Terraform is **infrastructure provisioning**, not application CD. The Proxmox host is the controller; the <code>bpg/proxmox</code> provider calls the HTTPS API to clone the pre-existing Ubuntu cloud-init template into VM 200. Terraform state, API token and local credentials must stay out of Git.

~~~mermaid
flowchart LR
  TF[Terraform on Proxmox] --> API[Proxmox REST API :8006]
  API --> VM[Ubuntu VM 200]
  AN[Ansible on Proxmox] -->|SSH as devops| VM
  VM --> DC[Docker Compose services]
~~~

The resource in [main.tf](main.tf) has <code>prevent_destroy = true</code>, <code>reboot_after_update = false</code> and <code>on_boot = false</code>; do not assume it can be safely destroyed/recreated by a deployment. Infrastructure changes require explicit review and a <code>terraform plan</code>; no GitHub Actions workflow currently runs Terraform. On the existing VM, use [Ansible](../../ansible/README.md) for guest configuration and [release operations](../../../docs/operations/RELEASES.md) for targeted container deployment.

**Read-only checks from the Terraform working directory (after local credentials are set):**

~~~bash
terraform version
terraform validate
terraform plan
~~~

Do not run <code>terraform apply</code> as a routine Gateway image update. The VM settings shown above are the Terraform configuration baseline; inspect the Proxmox console or state before making live-hardware claims.
