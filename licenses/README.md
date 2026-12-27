# Component provenance

The workbench adapts three small components in `src/driftlock/reuse.py`. The
original copyright and license for QLOOM appear in the root LICENSE. The MIT
notices for the other two projects are included in this directory.

* [QLOOM](https://github.com/nazeeh111/QLOOM/blob/e4d7d015633a88d2e6b31023cbd9d8f14d452667/src/qloom/verify.py) provides the Pauli rotation branch of `gate_matrix`. The target gate and the design objective use the same sign and half-angle convention. The adaptation removes circuit machinery.
* [QubitGuard](https://github.com/nazeeh111/QubitGuard/blob/619220d2324b4df3938edbdd8754291a7aacad36/src/qubitguard/statistics.py) provides the Wilson binomial interval for diagnostic counts. The adaptation adds type annotations. Its shot interval describes the bright fraction under a constant probability approximation. The benchmark separately resamples trajectories.
* [InstrumentZero](https://github.com/nazeeh111/InstrumentZero/blob/bb0537817b978e71c353265ccea5f13ff0eaa459/src/instrumentzero/design.py) provides the Gaussian information-per-second calculation in `acquisition`. It now accepts local probe gradients and shot variances. The diagnosis reports this approximation alongside the discrete predictive calculation used by the controller.

The transmon model, synthetic paths, controller, generated response tables and
evaluation code are specific to this project. No checkpoints, hardware captures,
third-party notebooks or Python environments are distributed.
