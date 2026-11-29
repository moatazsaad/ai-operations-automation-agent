# Makes `tests` a package so pytest and the test modules both import
# conftest as `tests.conftest`. Without this, pytest loads it as
# top-level `conftest` while `from tests.conftest import ...` loads a
# second copy, running its setup twice.
