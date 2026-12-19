---
stack: python
extensions: .py
---

# Python Rules (Auto-Triggered on `.py`)

1. **Isolated Virtual Environment**: Execute all Python scripts and tests inside `.venv` (`python -m pytest` or `python -m unittest`), never polluting global site-packages.
2. **Explicit Error Handling & Types**: Avoid silent `except Exception: pass` on control paths; annotate public functions with explicit type hints and concise docstrings.
3. **Cross-Platform Safety**: Always specify `encoding="utf-8"` on file I/O and use `pathlib.Path` rather than hardcoded OS separators.
4. **Testing & Coverage**: Verify >=80% test coverage with isolated `tmp_path` / `tempfile.TemporaryDirectory` fixtures and zero external network dependencies in unit tests.
