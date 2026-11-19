import os
import tempfile

# Keep the module-level store out of the real data directory during tests.
os.environ.setdefault("PHANTOM_DATA_DIR", tempfile.mkdtemp(prefix="phantom-test-"))
