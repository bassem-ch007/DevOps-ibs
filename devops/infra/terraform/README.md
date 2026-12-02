# Terraform — Proxmox VM

Proxmox VE exposes an HTTPS REST API (port 8006). It does **not** have a built-in "Terraform API": Terraform uses the community `bpg/proxmox` provider to call that API and manage VM resources. Terraform runs on the **Proxmox host** (`lenovo-server`), not inside the VM.

```text
Terraform CLI (on lenovo-server)
  ├─ *.tf + terraform.tfvars: desired VM configuration
  ├─ .proxmox.env: API endpoint, API token, CA trust
  │      └── HTTPS → Proxmox REST API → clone/create/update VM 200
  └─ ubuntu-admin.pub: SSH public key → cloud-init → devops user
                                               ↑
                                   SSH from Proxmox (Ansible private key)
```

## Files

| File | Role | In Git? |
| --- | --- | --- |
| `versions.tf` | Terraform and `bpg/proxmox` version constraints | Yes |
| `providers.tf` | Proxmox provider declaration; reads API settings from environment | Yes |
| `variables.tf` | Input variable definitions and validation | Yes |
| `terraform.tfvars.example` | Non-secret, editable VM settings template | Yes |
| `terraform.tfvars` | Actual VM ID, template, CPU, RAM, storage, bridge, username, public-key path | **No** |
| `main.tf` | Clone, disk, networking, cloud-init and VM lifecycle | Yes |
| `outputs.tf` | VM ID, name, node and SSH username | Yes |
| `ubuntu-admin.pub` | VM login **public** key used by cloud-init; local operator file | Not required |
| `.proxmox.env.example` | Credential environment **placeholders only** | Yes |
| `.proxmox.env` | Real API token, endpoint and trusted CA path | **No** |
| `.terraform.lock.hcl` | Provider versions and checksums | Yes (recommended) |
| `.terraform/`, `*.tfstate`, `*.tfplan` | Installed provider, state and saved plans | **No** |

## Authentication and trust

| Connection | Authentication / trust | Purpose |
| --- | --- | --- |
| Terraform → Proxmox API | `PROXMOX_VE_API_TOKEN`; TLS trust via `SSL_CERT_FILE` | Create and manage VMs |
| Proxmox → Ubuntu VM | SSH private key `/root/.ssh/ansible-devops-ibs` matching the VM's authorized public key | SSH / Ansible access |

The Proxmox CA file (`/etc/pve/pve-root-ca.pem`) is a **certificate authority**, not a password or an API token. Terraform presents the API token for authentication while HTTPS verifies the API server certificate.

## Local setup on lenovo-server

```bash
cd /opt/devops-ibs/terraform
cp terraform.tfvars.example terraform.tfvars
cp .proxmox.env.example .proxmox.env
chmod 600 terraform.tfvars .proxmox.env
# Edit placeholders locally; never paste real credentials into Git.
# Copy the *public* SSH key (never the private key):
cp /root/.ssh/ansible-devops-ibs.pub ubuntu-admin.pub
source .proxmox.env
terraform init
terraform validate
terraform plan
```

The existing VM is **200** and is protected from accidental destruction by `prevent_destroy`. Review the plan carefully before any `apply`. A new VM needs its own unique VM ID and its own Terraform resource/state strategy: changing `vm_id` in this configuration attempts to replace the existing managed resource, not add a second VM. Cloud-init SSH settings are intended primarily for first boot; changing them later does not guarantee an existing guest's `authorized_keys` is updated.

Keep credentials and Terraform state on the controller, protected with root-only access. Do not copy WSL private keys to Proxmox.
