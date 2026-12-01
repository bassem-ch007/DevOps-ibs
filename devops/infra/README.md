# Infrastructure — Terraform, Ansible and Nagios
This directory holds infrastructure automation only. Canonical service startup configuration lives in [../deployment/](../deployment/README.md).

| Workstream | Full specification | Corrections and gaps |
|---|---|---|
| Proxmox VM lifecycle — Terraform | [terraform/SPEC.md](terraform/SPEC.md) | [terraform/CORRECTIONS.md](terraform/CORRECTIONS.md) |
| Ubuntu configuration and deployment — Ansible/Vault | [ansible/SPEC.md](ansible/SPEC.md) | [ansible/CORRECTIONS.md](ansible/CORRECTIONS.md) |
| Independent operational health — Nagios | [monitoring/SPEC.md](monitoring/SPEC.md) | [monitoring/CORRECTIONS.md](monitoring/CORRECTIONS.md) |

Terraform must run **outside** the managed Ubuntu guest; Ansible configures that guest; Jenkins handles Git commit SHA image builds/push/deployment; Nagios reports issues without changing job states. Preserve secrets outside Git and test resource usage on the constrained Lenovo Proxmox host. `terraform.tfvars.example` is a sample, **not** a provisioning implementation or validated production size.
