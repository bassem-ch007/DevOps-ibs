# Ansible — implementation corrections
At current source audit `devops/infrastructure/ansible` contains only README, no complete inventory/playbooks/roles.
| ID | Work | Verification |
|---|---|---|
| AN-01 | Build inventory, base VM/Docker/Compose setup and idempotent roles | ansible-playbook --check and actual run |
| AN-02 | Add Ansible Vault encrypted secret handling, protected runtime env, no-log tasks | No plaintext credentials |
| AN-03 | Configure canonical devops/deployment/compose.yaml with three identical SHA tags | Pull/up, ps, inspect image tag |
| AN-04 | Install/configure Nagios integration, read-only DB views/user and RabbitMQ management private access | Nagios checks pass |
| AN-05 | Create safe fresh Postgres init SQL mount and only run it on empty data volumes; no Alembic boot command | Fresh startup/unchanged subsequent restart |
| AN-06 | Test pipeline_work cross-service read/write with current service identities; fix only on proven failure | Functional file access |
| AN-07 | Ensure no role attempts to manage Terraform resources, app auth internals or automatic stale-job recovery | Code review |
| AN-08 | Implement rollback/redacted deployment audit and avoid losing persistent volumes | Controlled redeploy evidence |
