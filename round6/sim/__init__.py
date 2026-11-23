"""Round 6 simulator. Live sessions run numpy single-threaded (OMP/OPENBLAS/MKL... = 1); so do we, before numpy loads:
multithreaded BLAS in parallel workers made calls ~10x slower and timings unrepresentative."""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")
