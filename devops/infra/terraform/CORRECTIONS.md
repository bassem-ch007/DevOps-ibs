# Terraform — source gaps and work items
Updated 2026-12-02: initial .tf files are now present. The following require actual WSL/provider and Proxmox runtime verification, not just documentation.
| ID | Required change | Proof |
|---|---|---|
| TF-01 | **HCL implementation committed** with provider =0.124.0, VM resource/variables/outputs; run `terraform init`, `fmt`, `validate` and reviewed plan on WSL | WSL command output pending |
| TF-02 | **Cloud-init/clone config committed**, but template 9000 boot disk, SSH key, DHCP, capacity and guest-agent availability must be verified before apply | VM boot, cloud-init/SSH output pending |
| TF-03 | Keep state/provider credentials out of repo, use reviewed safe state workflow | .gitignore/secret scan |
| TF-04 | Resolve resource capacity (~7.5GiB host reported); do not assume VM sizing fits | Before/after memory/CPU/disk data |
| TF-05 | Academic Vagrant requirement contradicts Q30 Terraform selection; record instructor approval or additional deliverable | Approval / compliant demo |
| TF-06 | Ensure Ansible inventory receives VM address and Terraform does not manage Docker app config | Terraform/Ansible handoff demonstration |
No modifications to current Proxmox are implied by this document.
