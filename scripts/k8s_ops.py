#!/usr/bin/env python3
"""
k8s_ops.py — Kubernetes operations automation for GPU cluster management

Provides:
  - Node drain/cordon for maintenance windows
  - Pod eviction with graceful termination
  - GPU node labeling and taint management
  - Cluster health summary

Usage:
    python k8s_ops.py drain --node gpu-node-1 [--timeout 300] [--dry-run]
    python k8s_ops.py cordon --node gpu-node-1
    python k8s_ops.py uncordon --node gpu-node-1
    python k8s_ops.py evict-pods --node gpu-node-1 --namespace default
    python k8s_ops.py health --namespace gpu-workloads
"""

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone


def run_kubectl(args: list[str], capture: bool = True) -> tuple[int, str, str]:
    """Run kubectl command and return (returncode, stdout, stderr)."""
    cmd = ["kubectl"] + args
    if capture:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return result.returncode, result.stdout, result.stderr
    else:
        result = subprocess.run(cmd, timeout=60)
        return result.returncode, "", ""


def cordon_node(node: str, dry_run: bool = False) -> dict:
    """Mark node as unschedulable (cordon)."""
    action = "cordon"
    args = ["cordon", node]
    if dry_run:
        args += ["--dry-run=client"]

    rc, out, err = run_kubectl(args)
    return {
        "action": action,
        "node": node,
        "success": rc == 0,
        "dry_run": dry_run,
        "output": out.strip() or err.strip(),
    }


def uncordon_node(node: str, dry_run: bool = False) -> dict:
    """Mark node as schedulable (uncordon)."""
    args = ["uncordon", node]
    if dry_run:
        args += ["--dry-run=client"]

    rc, out, err = run_kubectl(args)
    return {
        "action": "uncordon",
        "node": node,
        "success": rc == 0,
        "dry_run": dry_run,
        "output": out.strip() or err.strip(),
    }


def drain_node(node: str, timeout: int = 300, dry_run: bool = False, namespace: str = None) -> dict:
    """
    Drain a node for maintenance:
    1. Cordon the node (prevent new scheduling)
    2. Evict all pods gracefully
    """
    results = []

    # Step 1: Cordon
    cordon_result = cordon_node(node, dry_run)
    results.append(cordon_result)

    if not cordon_result["success"] and not dry_run:
        return {"action": "drain", "node": node, "success": False, "steps": results}

    # Step 2: Drain
    drain_args = [
        "drain", node,
        "--ignore-daemonsets",
        "--delete-emptydir-data",
        f"--timeout={timeout}s",
        "--grace-period=30",
    ]
    if dry_run:
        drain_args += ["--dry-run=client"]

    print(f"[*] Draining node {node} (timeout: {timeout}s, dry-run: {dry_run})...")
    rc, out, err = run_kubectl(drain_args)

    drain_result = {
        "action": "drain",
        "node": node,
        "success": rc == 0,
        "dry_run": dry_run,
        "output": out.strip() or err.strip(),
    }
    results.append(drain_result)

    return {
        "action": "drain",
        "node": node,
        "success": all(r["success"] for r in results),
        "dry_run": dry_run,
        "steps": results,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def evict_pods(node: str, namespace: str = None, dry_run: bool = False) -> dict:
    """Evict all non-daemonset pods from a node."""
    # Get pods on the node
    get_args = ["get", "pods", "--all-namespaces", f"--field-selector=spec.nodeName={node}",
                "-o", "json"]
    rc, out, err = run_kubectl(get_args)

    if rc != 0:
        return {"action": "evict-pods", "node": node, "success": False, "error": err}

    pods_json = json.loads(out)
    pods = pods_json.get("items", [])

    # Filter out DaemonSet pods
    evictable = [
        p for p in pods
        if not any(
            ref.get("kind") == "DaemonSet"
            for ref in p.get("metadata", {}).get("ownerReferences", [])
        )
    ]

    if namespace:
        evictable = [p for p in evictable if p["metadata"]["namespace"] == namespace]

    evicted = []
    for pod in evictable:
        pod_name = pod["metadata"]["name"]
        pod_ns = pod["metadata"]["namespace"]
        evict_args = ["delete", "pod", pod_name, "-n", pod_ns, "--grace-period=30"]
        if dry_run:
            evict_args += ["--dry-run=client"]

        rc, out, err = run_kubectl(evict_args)
        evicted.append({
            "pod": pod_name,
            "namespace": pod_ns,
            "success": rc == 0,
            "output": out.strip() or err.strip(),
        })
        print(f"  {'[DRY-RUN] ' if dry_run else ''}Evicted {pod_ns}/{pod_name}: {'OK' if rc == 0 else 'FAIL'}")

    return {
        "action": "evict-pods",
        "node": node,
        "total_pods_found": len(pods),
        "evictable": len(evictable),
        "evicted": evicted,
        "success": all(p["success"] for p in evicted) if evicted else True,
        "dry_run": dry_run,
    }


def label_gpu_node(node: str, gpu_type: str = "nvidia-a100", dry_run: bool = False) -> dict:
    """Label a node with GPU type information."""
    labels = {
        "nvidia.com/gpu": "true",
        "gpu-type": gpu_type,
        "workload": "gpu-compute",
    }
    label_args = ["label", "node", node] + [f"{k}={v}" for k, v in labels.items()] + ["--overwrite"]
    if dry_run:
        label_args += ["--dry-run=client"]

    rc, out, err = run_kubectl(label_args)
    return {
        "action": "label-gpu-node",
        "node": node,
        "labels": labels,
        "success": rc == 0,
        "output": out.strip() or err.strip(),
    }


def cluster_health(namespace: str = None) -> dict:
    """Get overall cluster health summary."""
    ns_args = ["-n", namespace] if namespace else ["--all-namespaces"]

    # Get nodes
    rc, out, err = run_kubectl(["get", "nodes", "-o", "json"])
    nodes_data = json.loads(out) if rc == 0 else {"items": []}
    nodes = []
    for node in nodes_data.get("items", []):
        conditions = {c["type"]: c["status"] for c in node.get("status", {}).get("conditions", [])}
        ready = conditions.get("Ready") == "True"
        nodes.append({
            "name": node["metadata"]["name"],
            "ready": ready,
            "schedulable": not node["spec"].get("unschedulable", False),
            "gpu": node["metadata"].get("labels", {}).get("nvidia.com/gpu") == "true",
        })

    # Get pods with issues
    rc, out, err = run_kubectl(["get", "pods"] + ns_args + ["-o", "json"])
    pods_data = json.loads(out) if rc == 0 else {"items": []}
    problem_pods = []
    for pod in pods_data.get("items", []):
        phase = pod.get("status", {}).get("phase")
        if phase not in ("Running", "Succeeded", None):
            problem_pods.append({
                "name": pod["metadata"]["name"],
                "namespace": pod["metadata"]["namespace"],
                "phase": phase,
            })
        # Check for CrashLoopBackOff
        for cs in pod.get("status", {}).get("containerStatuses", []):
            waiting = cs.get("state", {}).get("waiting", {})
            if waiting.get("reason") in ("CrashLoopBackOff", "OOMKilled", "Error"):
                problem_pods.append({
                    "name": pod["metadata"]["name"],
                    "namespace": pod["metadata"]["namespace"],
                    "issue": waiting.get("reason"),
                })

    healthy_nodes = sum(1 for n in nodes if n["ready"])
    gpu_nodes = sum(1 for n in nodes if n["gpu"])

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "nodes": {
            "total": len(nodes),
            "healthy": healthy_nodes,
            "gpu_nodes": gpu_nodes,
            "detail": nodes,
        },
        "pods": {
            "problem_count": len(problem_pods),
            "problems": problem_pods,
        },
        "overall_healthy": healthy_nodes == len(nodes) and len(problem_pods) == 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Kubernetes GPU cluster operations")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # drain
    p_drain = subparsers.add_parser("drain", help="Drain a node for maintenance")
    p_drain.add_argument("--node", required=True)
    p_drain.add_argument("--timeout", type=int, default=300)
    p_drain.add_argument("--dry-run", action="store_true")

    # cordon
    p_cordon = subparsers.add_parser("cordon", help="Mark node as unschedulable")
    p_cordon.add_argument("--node", required=True)
    p_cordon.add_argument("--dry-run", action="store_true")

    # uncordon
    p_unc = subparsers.add_parser("uncordon", help="Mark node as schedulable")
    p_unc.add_argument("--node", required=True)
    p_unc.add_argument("--dry-run", action="store_true")

    # evict-pods
    p_evict = subparsers.add_parser("evict-pods", help="Evict pods from a node")
    p_evict.add_argument("--node", required=True)
    p_evict.add_argument("--namespace")
    p_evict.add_argument("--dry-run", action="store_true")

    # label
    p_label = subparsers.add_parser("label-gpu", help="Label node with GPU info")
    p_label.add_argument("--node", required=True)
    p_label.add_argument("--gpu-type", default="nvidia-a100")
    p_label.add_argument("--dry-run", action="store_true")

    # health
    p_health = subparsers.add_parser("health", help="Cluster health summary")
    p_health.add_argument("--namespace")

    args = parser.parse_args()

    if args.command == "drain":
        result = drain_node(args.node, args.timeout, args.dry_run)
    elif args.command == "cordon":
        result = cordon_node(args.node, args.dry_run)
    elif args.command == "uncordon":
        result = uncordon_node(args.node, args.dry_run)
    elif args.command == "evict-pods":
        result = evict_pods(args.node, args.namespace, args.dry_run)
    elif args.command == "label-gpu":
        result = label_gpu_node(args.node, args.gpu_type, args.dry_run)
    elif args.command == "health":
        result = cluster_health(args.namespace)

    print(json.dumps(result, indent=2))
    sys.exit(0 if result.get("success", result.get("overall_healthy", True)) else 1)


if __name__ == "__main__":
    main()
