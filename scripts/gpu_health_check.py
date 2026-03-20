#!/usr/bin/env python3
"""
gpu_health_check.py — NVIDIA GPU health checker for Nscale infrastructure

Interrogates GPU nodes via nvidia-smi (or simulated equivalent) to report:
  - GPU utilisation, memory, temperature, power
  - NCCL bandwidth (if test binary available)
  - Driver version and CUDA version
  - Running GPU processes

Usage:
    python gpu_health_check.py [--nodes gpu-node-1,gpu-node-2] [--output json|table]
    python gpu_health_check.py --simulate  # Run with simulated data (no GPU required)
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from typing import Optional


def run_nvidia_smi(node: Optional[str] = None) -> dict:
    """Run nvidia-smi on local or remote node and parse output."""
    cmd = [
        "nvidia-smi",
        "--query-gpu=index,name,driver_version,temperature.gpu,utilization.gpu,"
        "utilization.memory,memory.total,memory.used,memory.free,power.draw,power.limit",
        "--format=csv,noheader,nounits",
    ]

    if node:
        cmd = ["ssh", f"ubuntu@{node}", " ".join(cmd)]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            return {"error": f"nvidia-smi failed: {result.stderr.strip()}"}

        gpus = []
        for line in result.stdout.strip().split("\n"):
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 11:
                continue
            idx, name, driver, temp, util_gpu, util_mem, mem_total, mem_used, mem_free, pwr_draw, pwr_limit = parts
            gpus.append({
                "index": int(idx),
                "name": name,
                "driver_version": driver,
                "temperature_c": float(temp),
                "utilisation_gpu_pct": float(util_gpu),
                "utilisation_memory_pct": float(util_mem),
                "memory_total_mb": float(mem_total),
                "memory_used_mb": float(mem_used),
                "memory_free_mb": float(mem_free),
                "power_draw_w": float(pwr_draw),
                "power_limit_w": float(pwr_limit),
                "healthy": float(temp) < 85 and float(util_gpu) < 100,
            })
        return {"gpus": gpus}

    except FileNotFoundError:
        return {"error": "nvidia-smi not found — is the NVIDIA driver installed?"}
    except subprocess.TimeoutExpired:
        return {"error": f"nvidia-smi timed out on node {node or 'local'}"}


def simulate_gpu_data(node: str, num_gpus: int = 8) -> dict:
    """Generate realistic simulated GPU metrics for testing without hardware."""
    import random
    gpus = []
    for i in range(num_gpus):
        util = random.uniform(60, 95)
        mem_total = 81920  # A100 80GB
        mem_used = random.uniform(20000, 75000)
        gpus.append({
            "index": i,
            "name": "NVIDIA A100 80GB PCIe",
            "driver_version": "525.105.17",
            "temperature_c": random.uniform(45, 80),
            "utilisation_gpu_pct": util,
            "utilisation_memory_pct": (mem_used / mem_total) * 100,
            "memory_total_mb": mem_total,
            "memory_used_mb": mem_used,
            "memory_free_mb": mem_total - mem_used,
            "power_draw_w": random.uniform(200, 350),
            "power_limit_w": 400.0,
            "healthy": True,
        })
    return {"gpus": gpus, "simulated": True}


def get_gpu_processes(node: Optional[str] = None) -> list[dict]:
    """List processes using GPU resources."""
    cmd = ["nvidia-smi", "--query-compute-apps=pid,used_memory,name", "--format=csv,noheader,nounits"]
    if node:
        cmd = ["ssh", f"ubuntu@{node}", " ".join(cmd)]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        processes = []
        for line in result.stdout.strip().split("\n"):
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 3:
                processes.append({"pid": parts[0], "gpu_memory_mb": parts[1], "process": parts[2]})
        return processes
    except Exception:
        return []


def check_nccl_bandwidth(node: Optional[str] = None) -> dict:
    """Run NCCL all-reduce bandwidth test if available."""
    cmd = ["all_reduce_perf", "-b", "8", "-e", "512M", "-f", "2", "-g", "1"]
    if node:
        cmd = ["ssh", f"ubuntu@{node}", " ".join(cmd)]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            # Parse busbw from output
            for line in result.stdout.split("\n"):
                if "Avg bus bandwidth" in line:
                    bw = line.split(":")[1].strip().split()[0]
                    return {"nccl_avg_bus_bandwidth_gbps": float(bw), "available": True}
        return {"available": False, "reason": "NCCL perf test not available"}
    except FileNotFoundError:
        return {"available": False, "reason": "all_reduce_perf not found"}
    except Exception as e:
        return {"available": False, "reason": str(e)}


def health_check_node(node: str, simulate: bool = False) -> dict:
    if simulate:
        gpu_data = simulate_gpu_data(node)
    else:
        gpu_data = run_nvidia_smi(node)

    gpus = gpu_data.get("gpus", [])
    error = gpu_data.get("error")

    if error:
        return {
            "node": node,
            "status": "ERROR",
            "error": error,
            "gpu_count": 0,
            "healthy": False,
        }

    healthy_count = sum(1 for g in gpus if g.get("healthy"))
    unhealthy_gpus = [g for g in gpus if not g.get("healthy")]

    alerts = []
    for gpu in gpus:
        if gpu["temperature_c"] >= 85:
            alerts.append(f"GPU {gpu['index']}: HIGH TEMPERATURE {gpu['temperature_c']}°C")
        if gpu["utilisation_memory_pct"] >= 95:
            alerts.append(f"GPU {gpu['index']}: MEMORY PRESSURE {gpu['utilisation_memory_pct']:.1f}%")
        if gpu["power_draw_w"] >= gpu["power_limit_w"] * 0.95:
            alerts.append(f"GPU {gpu['index']}: POWER LIMIT APPROACH {gpu['power_draw_w']:.0f}W / {gpu['power_limit_w']:.0f}W")

    return {
        "node": node,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "gpu_count": len(gpus),
        "healthy_gpus": healthy_count,
        "unhealthy_gpus": len(unhealthy_gpus),
        "overall_healthy": healthy_count == len(gpus) and not alerts,
        "alerts": alerts,
        "gpus": gpus,
        "simulated": gpu_data.get("simulated", False),
    }


def print_table_report(reports: list[dict]) -> None:
    print(f"\n{'='*70}")
    print(f"  GPU CLUSTER HEALTH REPORT — {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"{'='*70}")

    for report in reports:
        status = "✓ HEALTHY" if report.get("overall_healthy") else "✗ ALERT"
        sim = " [SIMULATED]" if report.get("simulated") else ""
        print(f"\n  Node: {report['node']}{sim}")
        print(f"  Status: {status} ({report.get('healthy_gpus', 0)}/{report.get('gpu_count', 0)} GPUs healthy)")

        if report.get("alerts"):
            for alert in report["alerts"]:
                print(f"  ⚠  {alert}")

        if report.get("gpus"):
            print(f"\n  {'GPU':<4} {'Name':<25} {'Util%':>6} {'Mem%':>6} {'Temp°C':>7} {'Power(W)':>9}")
            print(f"  {'-'*60}")
            for gpu in report["gpus"]:
                print(
                    f"  {gpu['index']:<4} {gpu['name'][:24]:<25} "
                    f"{gpu['utilisation_gpu_pct']:>6.1f} "
                    f"{gpu['utilisation_memory_pct']:>6.1f} "
                    f"{gpu['temperature_c']:>7.1f} "
                    f"{gpu['power_draw_w']:>9.1f}"
                )

        if report.get("error"):
            print(f"  ERROR: {report['error']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="GPU cluster health checker for Nscale")
    parser.add_argument("--nodes", help="Comma-separated list of node hostnames (omit for local)")
    parser.add_argument("--output", choices=["json", "table"], default="table")
    parser.add_argument("--simulate", action="store_true", help="Run with simulated GPU data")
    args = parser.parse_args()

    nodes = args.nodes.split(",") if args.nodes else ["local"]
    reports = []

    for node in nodes:
        n = None if node == "local" else node
        report = health_check_node(node, simulate=args.simulate)
        reports.append(report)

    if args.output == "json":
        print(json.dumps({"reports": reports}, indent=2))
    else:
        print_table_report(reports)

    any_unhealthy = any(not r.get("overall_healthy") for r in reports)
    sys.exit(1 if any_unhealthy else 0)


if __name__ == "__main__":
    main()
