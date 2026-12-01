# Terraform — source gaps and work items
Current merged tree: `devops/infrastructure/terraform/README.md` and tfvars sample/description; no .tf resource implementation at static audit.
| ID | Required change | Proof |
|---|---|---|
| TF-01 | Create pinned provider/versions, variables, validation, Ubuntu VM resource and outputs | terraform validate / reviewed plan |
| TF-02 | Define cloud-init SSH key, guest agent, CPU/RAM/disk and bridge for actual Proxmox environment | VM boots; SSH works |
| TF-03 | Keep state/provider credentials out of repo, use reviewed safe state workflow | .gitignore/secret scan |
| TF-04 | Resolve resource capacity (~7.5GiB host reported); do not assume VM sizing fits | Before/after memory/CPU/disk data |
| TF-05 | Academic Vagrant requirement contradicts Q30 Terraform selection; record instructor approval or additional deliverable | Approval / compliant demo |
| TF-06 | Ensure Ansible inventory receives VM address and Terraform does not manage Docker app config | Terraform/Ansible handoff demonstration |
No modifications to current Proxmox are implied by this document.
