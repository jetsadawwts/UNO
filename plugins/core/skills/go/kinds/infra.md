# kind: infra

- Only local targets: the profile's `## Infra` → `Local clusters` and local compose services. For anything shared or in production, write the exact commands for the owner in your report, in order, with how to undo each.
- No secret in a file: secret references, CI secret variables or env vars. Never read or print kubeconfig, tfstate, tfvars or registry credentials.
- Pin versions of images, charts, providers and actions. A new one is a dependency: it must be in the plan.
- Least privilege: not root, resource limits, no `latest`, no privileged pods.
- Check with what the project has: `docker compose config`, `docker build`, `hadolint`, `kubeconform`, `helm lint`, `helm template`, `terraform fmt -check`, `terraform validate`. Say what was not available. Commit.
