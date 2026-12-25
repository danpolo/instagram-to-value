# Instagram-to-Value agent instructions

## Tests
- Run the whole suite from the repository root with the project's virtualenv: `python -m pytest -q`. Give no paths: naming `tests/` leaves out the tests in `scripts/`.
- It runs in three parallel workers. Add `-n 0` for one process (debugger, a single file).
- Tests skip the wait for the disk to confirm each write (`conftest.py`). Product code does not. Mark a test about surviving a power cut `@pytest.mark.durable`.
