# Release operations — CI, CD, verification and rollback

This is the **manual release runbook** for the deployment as implemented on 2026-12-04. Backend and frontend have **separate GitHub Actions workflows**. The GitHub workflow builds images or frontend assets; the Proxmox Ansible controller deploys backend images when explicitly invoked.

## The two paths

~~~mermaid
flowchart TB
  subgraph CI[GitHub Actions - manual triggers]
    M[main branch] --> BT[Backend CI: select gateway, transcriber, renderer or all]
    BT --> UT[Tests]
    UT --> IMG[Docker Hub: service + immutable full Git SHA]
    M --> FT[Frontend Workflow]
    FT --> FB[npm ci, lint, Vite build]
    FB --> FW[Cloudflare Worker static assets]
  end
  subgraph CD[Backend CD - operator on Proxmox]
    OP[Operator syncs controller files] --> AN[Ansible deploy.yml]
    AN --> RES[Resolve latest requested SHA or use explicit SHA]
    RES --> DC[VM 200: Compose pull and targeted up]
    DC --> VERIFY[Health, CORS and browser validation]
  end
  IMG --> RES
  VERIFY -->|failure| RB[Manual Ansible deploy previous SHA]
~~~

### Backend CI, manually triggered

Source: [.github/workflows/ci-backend.yml](../../.github/workflows/ci-backend.yml). The <code>workflow_dispatch</code> input <code>service</code> accepts <code>gateway</code>, <code>transcriber</code>, <code>renderer</code> or <code>all</code>. Tests must succeed before the publish job starts; publishing is limited to the <code>main</code> ref. The selected service images are built and pushed to Docker Hub **once per SHA**, with names of the form <code>bassem00/devops-ibs-gateway:FULL_GIT_SHA</code>. CI does **not** publish a mutable <code>:latest</code> tag and does **not** connect to the Proxmox server.

Run through GitHub Actions UI, or from authenticated GitHub CLI on WSL:

~~~bash
gh workflow run ci-backend.yml \
  --repo bassem-ch007/DevOps-ibs \
  --ref main \
  -f service=gateway

gh run list --repo bassem-ch007/DevOps-ibs --workflow ci-backend.yml --limit 5
~~~

### Backend CD, manually triggered

The VM is <code>devops-ibs-app</code> (Proxmox VM 200), with Docker and the canonical [Compose project](../../devops/deployment/README.md). The Ansible controller is the Proxmox host, not the WSL machine. Only an operator with appropriate SSH access and the private Vault file can perform production CD.

**Step 1 — synchronize the checked-in automation files to the Proxmox controller.** Use your local clone in WSL. This does not include credentials:

~~~bash
cd ~/projects/DevOps-ibs
git pull --ff-only origin main

KEY="$HOME/.ssh/wsl-to-lenovo-server"
HOST="root@100.83.192.109"

scp -i "$KEY" devops/deployment/compose.yaml \
  "$HOST:/opt/devops-ibs/deployment/compose.yaml"
rsync -av -e "ssh -i $KEY" devops/ansible/group_vars/ \
  "$HOST:/opt/devops-ibs/ansible/group_vars/"
rsync -av -e "ssh -i $KEY" devops/ansible/roles/app_deploy/ \
  "$HOST:/opt/devops-ibs/ansible/roles/app_deploy/"
rsync -av -e "ssh -i $KEY" devops/ansible/roles/app_config/ \
  "$HOST:/opt/devops-ibs/ansible/roles/app_config/"
~~~

The controller also needs the approved Gateway bootstrap schema at <code>/opt/devops-ibs/db-init/01_gateway_schema.sql</code> for the current deploy role. **Do not overwrite it from an unrelated branch or run database migration automatically.**

**Step 2 — on Proxmox, enable Ansible and check connectivity:**

~~~bash
ssh lenovo-remoteserver  # run this from WSL first
source /opt/devops-ibs/ansible-venv/bin/activate
cd /opt/devops-ibs/ansible
ansible app_servers -m ping

ansible-playbook configure.yml --syntax-check \
  --vault-password-file /opt/devops-ibs/secrets/ansible-vault.pass
ansible-playbook deploy.yml --syntax-check
~~~

**Step 3 — update configuration if needed, then deploy only Gateway:**

~~~bash
ansible-playbook configure.yml \
  --vault-password-file /opt/devops-ibs/secrets/ansible-vault.pass

# Resolve latest to newest published Gateway full SHA (does not pull Docker :latest).
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=latest"

# Alternative: pin the known Gateway CORS release SHA.
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=8d8f5e80db7124947502e2898798e6bfc4c686ae"
~~~

The Ansible role uses the Docker Hub tags API, requires SHA-only names, sorts by the remote tag <code>last_updated</code> field and stores the resolved full SHA in the selected service's VM environment. It fails rather than guessing if the API is unavailable or the tag listing is incomplete. It then pulls/reconciles only the selected service. The workers stay on their existing versions. The <code>all</code> option updates all app services, and infra dependencies are only included for an all-stack deployment.

**Step 4 — verify with operational evidence:**

~~~bash
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose ps'
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose images gateway'

curl -fsS https://api.lithoapp.online/health/ready

for origin in \
  https://app.lithoapp.online https://lithoapp.online https://www.lithoapp.online
do
  curl -fsS -D - -o /dev/null \
    -X OPTIONS https://api.lithoapp.online/auth/login \
    -H "Origin: $origin" \
    -H "Access-Control-Request-Method: POST" \
    -H "Access-Control-Request-Headers: content-type,x-csrf-token" \
    | grep -i '^access-control-allow-origin:'
done
~~~

CORS responses confirm allowed browser origins, **not** that cookies/login, file processing, Groq and Gmail succeed end to end. Verify actual login and one authorized job in the browser separately.

### Targeted rollback

~~~bash
ansible-playbook deploy.yml \
  -e "deploy_service=gateway image_tag=094dad929901988a24c68641ab4e3b38d1ed01b8"
~~~

This pins/recreates only the Gateway image. No database rollback is performed; email already sent cannot be retracted. The listed SHA is the previously verified release from December 2, not an evergreen universal rollback target. Record the release in service before each new deployment. For schema-affecting releases, plan data compatibility and backups independently.

## Frontend: separate Cloudflare deployment

Source: [.github/workflows/deploy-frontend.yml](../../.github/workflows/deploy-frontend.yml). Manual <code>workflow_dispatch</code>, with Node 22, <code>npm ci</code>, lint, Vite build, Wrangler v4 deploy to the existing <code>lithoapp-frontend</code> Worker and a public HTTPS smoke check. It uses the repository variable <code>VITE_API_URL=https://api.lithoapp.online</code>. The custom domains are managed externally in Cloudflare and are not rewritten by the workflow. Frontend deployment does not invoke Ansible or modify VM containers.

~~~bash
gh workflow run deploy-frontend.yml \
  --repo bassem-ch007/DevOps-ibs \
  --ref main
~~~

## What is verified and what is not

**Observed on 2026-12-03:** successful Ansible Gateway-only deployment; running Gateway image <code>8d8f5e80db7124947502e2898798e6bfc4c686ae</code>, Docker health reported healthy, public <code>/health/ready</code> returned HTTP 200 with database and broker ready, and preflight from all three frontend origins returned the corresponding <code>Access-Control-Allow-Origin</code>.

**Not established by those checks:** production SMTP delivery for every job, browser cookie success on all origins, automated deployment on commit, Nagios alerts, a schema migration workflow, or automated rollback. Keep the claims separate in demonstrations and reports.

See [Ansible](../../devops/ansible/README.md), [Compose](../../devops/deployment/README.md), and [Troubleshooting](TROUBLESHOOTING.md).
