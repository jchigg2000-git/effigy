"""Root pytest setup, so a bare `pytest` from the repo root works.

`husk-api/tests/conftest.py` opts in to the `example` solution (HUSK_ENABLE_EXAMPLE=1,
see `app/solutions/_example.py`) before importing the app. pytest loads a subdirectory's
conftest only when it gets to that directory unless the directory is named on the command
line, and `evals/tests` collects first and imports the app, so with no arguments solution
discovery ran without the flag and `example` never registered. The flag is read once, at
import, so it has to be set before any test module is imported: here, in the first conftest
pytest loads. The two suites assert what they asserted before.
"""
import os

os.environ["HUSK_ENABLE_EXAMPLE"] = "1"
