"""Run the reviewed A11 entry points with a vLLM 0.11 numeric device mask."""

from __future__ import annotations

import ctypes
from ctypes.util import find_library
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import UUID

SCRIPT = Path(__file__).resolve()
ENTRY_POINTS = ("local_b0", "a11_grid", "a11_logiqa")
GPU_PHASES = ("generation", "evaluation")


def checkout(directory, variable):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(directory), *args], text=True).strip()

    head = git("rev-parse", "HEAD")
    if head != os.environ[variable] or git("status", "--porcelain", "--untracked-files=all"):
        raise RuntimeError("Checkout and declared commit must agree, with a clean worktree")
    return head


def device_uuid(index):
    return subprocess.check_output(
        ["nvidia-smi", "-i", str(index), "--query-gpu=uuid", "--format=csv,noheader"], text=True
    ).strip()


def bind_numeric_device(index, expected):
    if index not in (0, 1) or expected != device_uuid(index):
        raise ValueError("Unexpected physical A800 device")
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    os.environ["CUDA_VISIBLE_DEVICES"] = str(index)
    cuda = ctypes.CDLL(find_library("cuda") or "libcuda.so.1")

    def check(code):
        if code != 0:
            raise RuntimeError(f"CUDA device identity query failed with status {code}")

    check(cuda.cuInit(0))
    count = ctypes.c_int()
    device = ctypes.c_int()
    binary_uuid = (ctypes.c_ubyte * 16)()
    check(cuda.cuDeviceGetCount(ctypes.byref(count)))
    if count.value != 1:
        raise ValueError("The worker must see exactly one GPU")
    check(cuda.cuDeviceGet(ctypes.byref(device), 0))
    check(cuda.cuDeviceGetUuid_v2(ctypes.byref(binary_uuid), device))
    actual = "GPU-" + str(UUID(bytes=bytes(binary_uuid)))
    if actual.lower() != expected.lower():
        raise ValueError("CUDA ordinal and NVML physical device differ")
    return actual


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--probe":
        index = int(sys.argv[2])
        actual = bind_numeric_device(index, device_uuid(index))
        print(json.dumps({"physical_index": index, "cuda_uuid": actual, "nvml_uuid": device_uuid(index)}))
        return
    if len(sys.argv) >= 5 and sys.argv[1] == "--worker":
        index, expected = int(sys.argv[2]), sys.argv[3]
        if os.environ.get("CUDA_VISIBLE_DEVICES") != expected:
            raise ValueError("Original launcher did not bind the expected GPU UUID")
        bind_numeric_device(index, expected)
        command = sys.argv[4:]
        os.execv(command[0], command)

    if len(sys.argv) < 3 or sys.argv[1] not in ENTRY_POINTS or sys.argv[2] not in ("eval", "infer"):
        raise SystemExit("Choose local_b0 eval, a11_grid eval, or a11_logiqa infer")
    name, *args = sys.argv[1:]
    if (name == "a11_logiqa") != (args[0] == "infer"):
        raise ValueError("Entry point and phase disagree")
    science = checkout(Path.cwd(), "P012_CODE_COMMIT")
    transport = checkout(SCRIPT.parent, "P012_TRANSPORT_COMMIT")
    # All scientific modules are imported from the original clean checkout.
    sys.path.insert(0, str(Path.cwd()))
    from experiments.p012 import local_b0

    original = local_b0.launch

    def launch(work, phase, command, device, role):
        if phase not in GPU_PHASES:
            raise ValueError("This transport handles generation only")
        expected = device_uuid(device)
        proof = {
            "scientific_git_head": science,
            "transport_git_head": transport,
            "transport_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
            "physical_index": device,
            "expected_gpu_uuid": expected,
            "cuda_device_order": "PCI_BUS_ID",
            "worker_cuda_visible_devices": str(device),
            "original_worker_argv": command,
        }
        local_b0.save(work / "TRANSPORT.json", proof)
        # Keep the original phase timer, UUID-based memory sampler and child
        # environment cleanup. Only the worker's CUDA visibility syntax changes.
        original(
            work,
            phase,
            [sys.executable, str(SCRIPT), "--worker", str(device), expected, *command],
            device,
            role,
        )

    local_b0.launch = launch
    entry = importlib.import_module("experiments.p012." + name)
    sys.argv = [entry.__file__, *args]
    entry.main()


if __name__ == "__main__":
    main()
