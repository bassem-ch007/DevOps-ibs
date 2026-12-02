# WSL operator supplies these values through the environment:
#   PROXMOX_VE_ENDPOINT=https://<proxmox-host>:8006/
#   PROXMOX_VE_API_TOKEN=<token-id>=<secret>
#
# Never include the API token or an insecure-TLS override in tracked Terraform.
# Configure a trusted Proxmox TLS certificate; any temporary insecure mode
# must be local, understood, and NEVER treated as production configuration.
provider "proxmox" {}
