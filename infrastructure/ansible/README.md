# Ansible (DevOps branch)

Idempotent guest configuration after Terraform: accounts/SSH, Docker Engine/Compose, Jenkins/JCasC, Nagios, Cloudflare Tunnel, firewall, app directories and secure runtime variables. Keep Vault password outside Git; don't put decrypted secrets into pipeline logs or build layers. Jenkins may invoke reviewed Ansible deployment playbooks but must not gain Proxmox VM-destruction access.
