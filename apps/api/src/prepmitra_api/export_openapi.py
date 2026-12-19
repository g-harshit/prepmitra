"""Print the API's OpenAPI schema. The TypeScript client is generated from it.

Run with ``make api-client``.
"""

from __future__ import annotations

import json
import sys
import tempfile

from prepmitra_core.settings import Settings

from .main import create_app


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(
            _env_file=None,
            database_url="sqlite://",
            storage_backend="local",
            local_storage_dir=folder,
            ai_provider="none",
        )
        schema = create_app(settings, configure_db=False).openapi()
    json.dump(schema, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
