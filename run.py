"""Stable, location-independent entry point used by the Codex stdio registration."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
if __name__ == "__main__":
    if len(sys.argv) == 1:
        from flexsim_mcp.server import mcp

        mcp.run(transport="stdio")
    else:
        from flexsim_mcp.launcher import main

        sys.exit(main())
