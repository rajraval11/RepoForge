"""Print the real keyword parameters of the APIs listed in app/services/sandbox_env.API_KEYWORDS, as installed in the
sandbox image. Run INSIDE the image (network disabled):
  docker run --rm --network none --read-only --entrypoint python -v <this dir>:/v:ro reproforge-sandbox:latest /v/sandbox_signatures.py
"""
import inspect
import json

import hypothesis
import numpy
from hypothesis import settings, strategies as st
from hypothesis.extra import numpy as hnp

apis = {"arrays": hnp.arrays, "array_shapes": hnp.array_shapes, "floats": st.floats, "integers": st.integers,
        "lists": st.lists, "assert_allclose": numpy.testing.assert_allclose, "settings": settings.__init__}
out = {"hypothesis": hypothesis.__version__, "numpy": numpy.__version__}
for name, fn in apis.items():
    params = inspect.signature(fn).parameters
    out[name] = sorted(p for p, v in params.items() if p != "self" and v.kind not in (v.VAR_POSITIONAL, v.VAR_KEYWORD))
print(json.dumps(out))
