"""AuroraCAD Application Entry Point

Run this script using PowerShell to execute AuroraCAD and generate all documentation.
"""

import sys
import os
from pathlib import Path

# Add this directory to Python path
sys.path.insert(0, str(Path(__file__).parent))

def main():
    try:
        # Import and run AuroraCAD
        from aurora import main as aurora_main
        
        # Set command line arguments
        test_args = ['aurora.py', 'all']
        sys.argv = test_args
        
        aurora_main()
        
    except ImportError as e:
        print(f"Error importing AuroraCAD: {e}")
        print("Please ensure all dependencies are installed.")
        return 1
        
    except Exception as e:
        print(f"Error running AuroraCAD: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())
