"""Compare fresh calculations to the frozen paper snapshot."""
import pandas as pd
import numpy as np
from .paths import REFERENCE


def compare(dest, kind="outputs"):
    base = REFERENCE / kind
    files = sorted(base.rglob("*.csv"))
    assert len(files) == (13 if kind == "outputs" else 6)
    for path in files:
        a = pd.read_csv(path)
        b = pd.read_csv(dest / path.relative_to(base))
        if path.name == "text_statistics.csv":
            pd.testing.assert_series_equal(a.iloc[:, 0], b.iloc[:, 0])
            assert len(a) == len(b)
            for left, right in zip(a.Value, b.Value):
                if left != right:
                    np.testing.assert_allclose(float(left), float(right), atol=1e-7)
        else:
            pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-7, atol=1e-8)
    print("Matched", len(files), "files in", kind)
