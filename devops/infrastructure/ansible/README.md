# Ansible — DevOps handoff

**Approved specification:** [SPEC.md](SPEC.md) · **Implementation corrections:** [CORRECTIONS.md](CORRECTIONS.md) · **Runtime/system integration:** [deployment/SYSTEM_SPEC.md](../../deployment/SYSTEM_SPEC.md).

**Status:** the detailed requirements are documented; actual Terraform/Ansible/Nagios implementation has not been validated. The following historical notes are retained for context.

---

# Ansible (DevOps branch)

Idempotent guest configuration after Terraform: accounts/SSH, Docker Engine/Compose, Jenkins/JCasC, Nagios, Cloudflare Tunnel, firewall, app directories and secure runtime variables. Keep Vault password outside Git; don't put decrypted secrets into pipeline logs or build layers. Jenkins may invoke reviewed Ansible deployment playbooks but must not gain Proxmox VM-destruction access.
