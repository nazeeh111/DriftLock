"""Adaptations from three public projects. See licenses/ for sources and terms."""

import math

import numpy as np


def rotation(axis: str, theta: float) -> np.ndarray:
    """QLOOM verify.gate_matrix, restricted to single-qubit rotations (Apache-2.0)."""
    pauli = {
        "x": np.array([[0, 1], [1, 0]]),
        "y": np.array([[0, -1j], [1j, 0]]),
        "z": np.diag([1, -1]),
    }
    return np.cos(theta / 2) * np.eye(2) - 1j * np.sin(theta / 2) * pauli[axis]


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """QubitGuard statistics.wilson, with explicit count annotations (MIT)."""
    if n <= 0 or k < 0 or k > n:
        raise ValueError("Invalid binomial counts")
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (0.0 if k == 0 else max(0.0, mid - half)), (1.0 if k == n else min(1.0, mid + half))


def local_information(covariance, vectors, variances, seconds):
    """InstrumentZero design.acquisition EIG mode for linearized shot means (MIT).

    A local design diagnostic, distinct from the discrete predictive information
    used to schedule measurements.
    """
    h, cov = np.asarray(vectors), np.asarray(covariance)
    if np.any(np.asarray(seconds) <= 0) or np.any(np.asarray(variances) <= 0):
        raise ValueError("Variances and costs must be positive")
    predictive = np.einsum("ij,jk,ik->i", h, cov, h)
    return 0.5 * np.log1p(np.maximum(predictive, 0) / variances) / np.asarray(seconds)
