import numpy as np
import pandas as pd

from app.drift import build_reference, compute_drift, overall_status, psi
from training.generate_data import generate


def test_psi_identical_is_zero():
    p = np.array([0.1] * 10)
    assert psi(p, p) < 1e-9


def test_no_drift_on_same_distribution():
    ref = build_reference(generate(5000, seed=1))
    res = compute_drift(ref, generate(1000, seed=2))
    assert overall_status(res) == "ok"


def test_drift_detected_on_shifted_data():
    ref = build_reference(generate(5000, seed=1))
    res = compute_drift(ref, generate(1000, seed=2, drift=True))
    assert res["fpg"]["status"] == "alert" and overall_status(res) == "alert"


def test_insufficient_samples_not_judged():
    ref = build_reference(generate(2000, seed=1))
    res = compute_drift(ref, generate(1000, seed=2).head(10))
    assert all(v["status"] == "insufficient" for v in res.values())