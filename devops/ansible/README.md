# Ansible controller and playbooks

Ansible runs on the **Proxmox host** (<code>lenovo-server</code>), not on WSL or inside the application VM. It connects over SSH to Ubuntu VM 200, inventory alias <code>vmdevops</code>. The controller has a Python virtual environment and a local encrypted Vault. This documentation reflects the checked-in roles and the deployment used in December 2026.

## Access and activate

From WSL:

~~~bash
ssh lenovo-remoteserver
~~~

Once on Proxmox:

~~~bash
source /opt/devops-ibs/ansible-venv/bin/activate
cd /opt/devops-ibs/ansible
ansible --version
ansible-inventory --graph
ansible app_servers -m ping
~~~

If the SSH alias is missing locally, configure it to reach the Proxmox host over Tailscale using the appropriate identity. The inventory then targets <code>vmdevops</code> (<code>192.168.1.18</code>, user <code>devops</code>, VM Python 3.12) with the controller's separate SSH private key.

## What each playbook does

| Playbook | Roles | Outcome | Typical use |
|---|---|---|---|
| <code>provision.yml</code> | <code>base</code>, <code>docker</code> | Installs Ubuntu prerequisites, Docker Engine, Compose plugin and daemon log rotation; starts Docker | First provisioning / rebuilding guest |
| <code>configure.yml</code> | <code>app_config</code> | Validates Vault credentials, creates protected runtime directory and renders <code>.env</code> | Initial setup, config changes |
| <code>deploy.yml</code> | <code>app_deploy</code> | Validates choice, resolves selected SHA, copies Compose and bootstrap SQL, pulls images and reconciles selected services | Every manual backend release |
| <code>maintenance.yml</code> | <code>app_maintenance</code> | Status, restart all three app containers, or redeploy previous SHA | Operations |
| <code>cloudflare.yml</code> | <code>cloudflared</code> | Runs a Compose-managed tunnel connector under the <code>public</code> profile | Alternative to existing standalone tunnel |

**Production caveat:** The current deployed tunnel uses a separate bootstrap container attached to <code>devops-ibs_edge</code>. Do not launch <code>cloudflare.yml</code> without intentionally migrating the tunnel arrangement; it could create a second connector.

## Vault and environment handling

~~~bash
# Confirm encrypted file marker, without printing credentials.
head -n 1 /opt/devops-ibs/secrets/vault.yml

# Syntax-check configure (Vault must be supplied even for this check).
ansible-playbook configure.yml --syntax-check \
  --vault-password-file /opt/devops-ibs/secrets/ansible-vault.pass

# Render VM runtime configuration from encrypted values.
ansible-playbook configure.yml \
  --vault-password-file /opt/devops-ibs/secrets/ansible-vault.pass

# Verify guest .env permissions without displaying contents.
ansible app_servers -b -m command \
  -a 'stat -c "%a %U:%G %n" /opt/devops-ibs/runtime/.env'
~~~

The runtime <code>.env</code> is root-owned, mode 0600. The current <code>app_config</code> role preserves previously selected <code>IMAGE_TAG</code> and per-service image tags when refreshing credentials, rather than resetting deployments. Never commit production <code>.env</code>, Vault passwords, unencrypted secrets or Terraform state.

## Select a release: independent service tags

~~~bash
# Gateway only: query Docker Hub and resolve latest to a full SHA tag.
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=latest"

# Gateway only: exact, repeatable version.
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=8d8f5e80db7124947502e2898798e6bfc4c686ae"

# All backend services: each receives its selected SHA.
ansible-playbook deploy.yml \
  -e "deploy_service=all image_tag=latest"
~~~

The role supports <code>deploy_service=all|gateway|transcriber|renderer</code>, and <code>image_tag=latest</code> or a **full lowercase 40-character Git SHA**. For <code>latest</code>, the controller calls Docker Hub's public tag listing, filters exact SHA-format tags, and chooses the one with the newest <code>last_updated</code> timestamp. It fails closed if the listing is unavailable, empty or paginated past the first 100 tags; use an explicit SHA instead. The resolved SHA is written to <code>GATEWAY_IMAGE_TAG</code>, <code>TRANSCRIBER_IMAGE_TAG</code> or <code>RENDERER_IMAGE_TAG</code> in the VM <code>.env</code>. There is **no Docker image tagged latest** in the intended backend release flow.

Docker Compose uses the per-service version when present; <code>IMAGE_TAG</code> remains the legacy fallback for services not explicitly pinned. The role pulls and reconciles only the selected application services (unless <code>all</code> was selected), keeps unrelated containers, and asserts all five backend services are running. The role does **not** execute Alembic migrations.

## Inspect the running VM

~~~bash
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose ps'

ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose images gateway'

ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose logs --tail=30 gateway'

# Validation only: do not print the fully interpolated config (contains secrets).
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose --env-file .env config --quiet'
~~~

**Ansible ad-hoc command output may show CHANGED even for an inspection using the shell module**; that alone does not imply the remote state was modified.

## Maintenance and rollback

~~~bash
ansible-playbook maintenance.yml -e "maintenance_action=status"

# Restart all three application containers (not a version upgrade).
ansible-playbook maintenance.yml -e "maintenance_action=restart"

# Preferred targeted rollback: restore Gateway only.
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=094dad929901988a24c68641ab4e3b38d1ed01b8"
~~~

The <code>maintenance_action=rollback</code> role includes the deployment role and can act on a selected service if <code>deploy_service</code> is provided. A rollback changes container images, **not database schema**, data or external email messages. The application currently has no automatic rollback tied to health/CORS tests in its playbook.

## Common errors

- <code>Attempting to decrypt but no vault secrets found</code>: supply <code>--vault-password-file</code> when checking or running <code>configure.yml</code>.
- <code>ansible: command not found</code> from WSL: SSH to Proxmox and activate the controller venv.
- DSA CryptographyDeprecationWarning: emitted by the installed Ansible Python dependency; it is not by itself a failed task.
- <code>latest</code> lookup failure: Docker Hub API must be reachable from Proxmox and must expose a complete page. Pin a known full SHA to avoid ambiguity.
- Vault was refreshed but container settings did not update: re-run the affected deployment playbook; Compose must recreate the selected service for new environment values to take effect.

See [release checklist](../../docs/operations/RELEASES.md), [troubleshooting](../../docs/operations/TROUBLESHOOTING.md), and [Compose layout](../deployment/README.md).
