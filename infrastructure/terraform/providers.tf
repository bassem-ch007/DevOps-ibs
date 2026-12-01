# Authentication and the API endpoint are supplied from operator environment:
# PROXMOX_VE_ENDPOINT=https://<tailscale-or-private-proxmox-host>:8006/
# PROXMOX_VE_API_TOKEN=<user@realm!token-id>=<token-secret>
# Do not put provider credentials in this Git repository.
provider "proxmox" {}
