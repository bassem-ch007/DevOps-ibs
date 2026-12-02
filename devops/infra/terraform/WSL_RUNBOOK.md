# Terraform — WSL operator runbook (no secrets in Git)
**Operator:** WSL2 on the admin workstation. **Target:** existing Proxmox `lenovo-server`, template `9000`; the proposed application VM is `200`. **This file is a procedure, not proof that the commands ran.**

## 1. Verify the existing environment without changing Proxmox
On WSL:
```bash
terraform version
git status --short
cd ~/projects/DevOps-ibs  # replace with the actual cloned repository path
git pull --ff-only
cd devops/infra/terraform
```
On the Proxmox host via your **existing working SSH/Tailscale connection**:
```bash
qm config 9000
qm list
pvesm status
free -h
df -h
ip -br addr show vmbr0
```
Check `qm config 9000` shows `template: 1`, a cloud-init drive, the actual boot disk interface and size, and whether the guest agent is actually installed inside the template (Proxmox `agent: 1` alone does not mean the guest package is running). Check target VM ID **200 is free**, that 5 GiB guest RAM leaves Proxmox host headroom, disk space is available on `local-lvm`, and DHCP/bridge are correct. **Do not reboot or change the Proxmox host as part of this preflight.**

## 2. Preserve and use the Proxmox API token safely
Reuse the token previously confirmed working. There is **no need to create a new token**. Provider `bpg/proxmox` uses:
```bash
# Set your *actual* reachable endpoint and token, never paste a secret into chat.
export PROXMOX_VE_ENDPOINT='https://<your-proxmox-host>:8006/'
read -rsp 'Proxmox API token (not echoed): ' PROXMOX_VE_API_TOKEN; echo
export PROXMOX_VE_API_TOKEN
```
The read command keeps the token out of shell history and it remains only in the current shell. Use existing trusted TLS certificates. Avoid setting `PROXMOX_VE_INSECURE=true` as a permanent solution; fix certificate trust where possible. Do not put token in `terraform.tfvars` or `providers.tf`.

**Optional persistent storage (only if you explicitly need it):** an owner-readable `0600` file under `~/.config/devops-ibs/` in the WSL Linux filesystem, **outside the repo and Windows-mounted drives**. It contains plaintext and therefore has real exposure; a credential manager or fresh session variable is preferable. Never sync or share this credential file. Use different least-privilege credentials for Jenkins later.

## 3. Prepare local configuration
```bash
cd ~/projects/DevOps-ibs/devops/infra/terraform
cp -n terraform.tfvars.example terraform.tfvars
chmod 600 terraform.tfvars
# Examine actual boot disk from qm config 9000.
# Edit terraform.tfvars if the host resources, VM ID, bridge, disk size
# or key path differ. Do not paste an API token in it.
test -f ~/.ssh/id_ed25519.pub && head -c 12 ~/.ssh/id_ed25519.pub && echo '...'
```
Ensure the value of `ssh_public_key_path` points to a real public key **inside WSL**. If VM 200 already exists from your previous test, do **not** proceed with an unmanaged create. Check `terraform state list`, confirm ownership, and evaluate a provider import or a clean, documented VM teardown separately.

## 4. Init, validate, plan — non-destructive
```bash
terraform fmt
terraform init
terraform validate
terraform state list
terraform plan -out=devops.tfplan
terraform show devops.tfplan
```
Provider version is pinned by `versions.tf`; `terraform init` generates `.terraform.lock.hcl`: review and commit that **non-secret** lock file with normal Git workflow. The state and plan remain private. If validation fails due to the provider schema, fix Terraform HCL without modifying colleague application sources.

## 5. Reviewed apply (only after plan approval)
```bash
terraform apply devops.tfplan
terraform output
```
This creates a VM and changes Proxmox. **Do not apply unless planned operations are expected**; protection against destroy is enabled. Confirm guest boot and DHCP IP from Proxmox GUI/DHCP records; QEMU agent address output is intentionally not presumed. Verify you can SSH with the `devops` user and that cloud-init completed:
```bash
ssh devops@<guest-ip> 'cloud-init status --wait && hostname && uname -a'
```
Later, Ansible installs Docker Engine/Compose and runtime configuration in this guest; Jenkins does not create/erase VM for every commit.

## 6. Safety after provisioning
- Keep local Terraform **state persistent and backed up securely** on WSL. Losing state risks accidental duplicate creation or dangerous import/destruction decisions.
- Before every infrastructure edit run `terraform plan`; never blindly `terraform destroy` on a VM with PostgreSQL/RabbitMQ volumes.
- For app release, keep Terraform untouched: Jenkins unit tests/builds SHA-tagged images, pushes Docker Hub, Ansible pulls/launches canonical `devops/deployment/compose.yaml`. Manual acceptance includes actual Groq/Gmail, RabbitMQ recovery and Nagios.
