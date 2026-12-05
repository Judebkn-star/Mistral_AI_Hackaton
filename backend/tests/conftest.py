import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Keep tests offline and isolated from production credentials in .env
for _k in ("CLICKHOUSE_HOST", "MISTRAL_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
    os.environ[_k] = ""
