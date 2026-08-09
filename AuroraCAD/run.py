"""AuroraCAD Application Entry Point

Run this script using PowerShell to execute AuroraCAD and generate all documentation.
"""

"""AuroraCAD Application Entry Point

Run this script using PowerShell to execute AuroraCAD and generate all documentation.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.log import get_logger

log = get_logger(__name__)


def main():
    try:
        from aurora import main as aurora_main

        sys.argv = ["aurora.py", "all"]
        aurora_main()

    except ImportError as e:
        log.error("Error importing AuroraCAD: %s", e)
        log.error("Please ensure all dependencies are installed.")
        return 1

    except Exception as e:
        log.error("Error running AuroraCAD: %s", e, exc_info=True)
        return 1

    return 0


if __name__ == "__main__":
    exit(main())
