"""
Cognify — Application Entry Point
Starts the FastAPI server with Uvicorn.
"""

import uvicorn
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from backend.config import HOST, PORT, PUBLIC


def main():
    """Start the Cognify server."""
    print()
    print("  ====================================")
    print("     C O G N I F Y")
    print("     AI Research Paper Explorer")
    print("  ====================================")
    print()
    print(f"  [*] Cognify - AI Research Paper Explorer")
    print(f"  [*] Starting server at http://{HOST}:{PORT}")
    print(f"  [*] Dashboard: http://{HOST}:{PORT}")
    print()

    # Ensure data directories exist
    os.makedirs(os.path.join(os.path.dirname(__file__), "data", "uploads"), exist_ok=True)

    uvicorn.run(
        "backend.main:app",
        host=HOST,
        port=PORT,
        reload=not PUBLIC,
        log_level="info",
    )


if __name__ == "__main__":
    main()
