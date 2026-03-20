# Nscale GPU Infrastructure Operations POC

A production-oriented operations toolkit demonstrating Linux-at-scale infrastructure support for GPU cloud environments — including NVIDIA GPU cluster monitoring, Kubernetes operations automation, Ansible-driven Linux fleet management, and Prometheus/Grafana observability.

Built to demonstrate capabilities directly relevant to Nscale's Senior Infrastructure Support Engineer role.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    GPU Compute Cluster                          │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │  Kubernetes Cluster (GPU-enabled node groups)            │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │   │
│  │  │  GPU Node 1  │  │  GPU Node 2  │  │  CPU Node    │  │   │
│  │  │  (NVIDIA A100│  │  (NVIDIA A100│  │  (Control    │  │   │
│  │  │   8x GPUs)   │  │   8x GPUs)   │  │   Plane)     │  │   │
│  │  └──────┬───────┘  └──────┬───────┘  └──────────────┘  │   │
│  └─────────┼─────────────────┼──────────────────────────────┘  │
│            │                 │                                  │
│  ┌─────────▼─────────────────▼──────────────────────────────┐  │
│  │           Prometheus + Grafana Observability              │  │
│  │   GPU metrics (NVIDIA DCGM) + Node metrics + K8s metrics  │  │
│  └────────────────────────────────────────────────────────────┘ │
│                                                                 │
│  Ansible Fleet Management ──► Linux config, GPU drivers, SRE   │
└─────────────────────────────────────────────────────────────────┘
```

## Components

| Component | Tool | Purpose |
|-----------|------|---------|
| GPU Monitoring | NVIDIA DCGM Exporter + Prometheus | Per-GPU metrics: utilisation, memory, NCCL, temperature |
| Kubernetes Ops | kubectl + Python scripts | Health checks, pod eviction, node drain/cordon automation |
| Linux Fleet Mgmt | Ansible | GPU driver install, systemd, OS diagnostics |
| Observability | Prometheus + Grafana | Cluster-wide dashboards, SLO tracking, alerting |
| Incident Triage | Python scripts | Automated log correlation, nvidia-smi interrogation |
| Runbook Automation | Bash + Python | On-call procedures, escalation playbooks |

## Project Structure

```
nscale-gpu-infra-ops-poc/
├── scripts/
│   ├── gpu_health_check.py      # GPU utilisation, memory, NCCL diagnostics
│   ├── k8s_ops.py               # Pod eviction, node drain/cordon automation
│   └── incident_triage.py       # Correlated incident investigation
├── ansible/
│   ├── playbooks/
│   │   ├── gpu_driver_install.yml    # NVIDIA driver + CUDA installation
│   │   ├── linux_hardening.yml       # OS hardening, systemd config
│   │   └── diagnostic_collect.yml    # Automated OS-level diagnostics
│   └── inventory/
│       └── gpu_nodes.yml             # Inventory for GPU compute nodes
├── kubernetes/
│   ├── gpu_workload.yaml        # GPU-enabled deployment with limits
│   ├── dcgm_exporter.yaml       # NVIDIA DCGM metrics exporter
│   └── node_labeling.yaml       # GPU node labels and taints
├── monitoring/
│   ├── prometheus.yml           # Scrape config for GPU + K8s metrics
│   ├── alert_rules.yml          # GPU, node, and K8s alert rules
│   └── dashboards/
│       └── gpu_cluster.json     # Grafana dashboard for GPU cluster health
├── .gitignore
└── README.md
```

## Key Capabilities Demonstrated

### 1. NVIDIA GPU Monitoring
- DCGM Exporter Prometheus integration for per-GPU metrics
- GPU utilisation, memory pressure, temperature, and power alerts
- NCCL throughput tracking for distributed training jobs
- `nvidia-smi` automation for driver/process interrogation

### 2. Kubernetes GPU Operations
- GPU workload deployment with `nvidia.com/gpu` resource limits
- Node drain/cordon automation for maintenance
- Pod eviction scripts with graceful termination
- GPU node labeling and taint management

### 3. Ansible Linux Fleet Management
- NVIDIA driver installation and validation
- systemd service configuration and health checks
- Automated OS-level diagnostic collection (logs, dmesg, network state)
- Idempotent playbooks safe for repeated execution

### 4. SRE-Style Incident Response
- Structured incident triage scripts with correlated log analysis
- Runbook automation for common failure patterns
- Prometheus alert rules with escalation paths
- Post-incident data collection automation

## Quick Start

```bash
# Check GPU health across cluster
python scripts/gpu_health_check.py --nodes gpu-node-1,gpu-node-2

# Drain a node for maintenance
python scripts/k8s_ops.py drain --node gpu-node-1 --timeout 300

# Install GPU drivers via Ansible
ansible-playbook -i ansible/inventory/gpu_nodes.yml \
  ansible/playbooks/gpu_driver_install.yml

# Deploy DCGM exporter for GPU metrics
kubectl apply -f kubernetes/dcgm_exporter.yaml

# Collect diagnostics for incident triage
python scripts/incident_triage.py --node gpu-node-1 --lookback 60
```

## Relevance to Nscale

This POC directly demonstrates the skills required for Nscale's Senior Infrastructure Support Engineer role:

- **Linux systems engineering at scale:** Ansible fleet management, systemd troubleshooting, kernel-level diagnostic scripts
- **Kubernetes:** GPU workload operations, node management, health automation
- **GPU platforms (NVIDIA):** DCGM exporter integration, nvidia-smi automation, NCCL throughput monitoring
- **Observability and incident response:** Prometheus GPU alert rules, Grafana dashboards, structured triage scripts
- **SRE-style operations:** Runbook automation, on-call diagnostic tooling, post-incident collection
- **Automation:** Python and Ansible scripts covering all common operational scenarios

## Author

Ram Gopal Reddy Basireddy
Infrastructure / DevOps Engineer
[LinkedIn](https://www.linkedin.com/in/ram-ba-29b110261/) | [GitHub](https://github.com/ramagopalb)
