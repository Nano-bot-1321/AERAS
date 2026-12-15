import os
import sys
import subprocess
import argparse
from pathlib import Path

# Add project root to path
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from database.db import init_db, seed_resources


def is_running_under_streamlit():
    """Detect if the script is being executed by the `streamlit run` command."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_context
        return get_script_run_context() is not None
    except Exception:
        # Fallback check on argv or environment
        return "streamlit" in sys.argv[0] or any("streamlit" in arg for arg in sys.argv)


def run_option_1_dashboard():
    """Option 1: Launch the interactive Streamlit Dashboard."""
    print("\n[AERAS] Initializing database and starting Streamlit Dashboard...")
    init_db()
    seed_resources()

    dashboard_path = BASE_DIR / "frontend" / "dashboard.py"
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(dashboard_path),
        "--server.port=8501",
        "--server.headless=false"
    ]
    try:
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        print("\n[AERAS] Dashboard stopped.")


def run_option_2_backend():
    """Option 2: Launch the FastAPI REST API server."""
    print("\n[AERAS] Starting FastAPI Backend on http://127.0.0.1:8000 ...")
    init_db()
    seed_resources()

    import uvicorn
    try:
        uvicorn.run(
            "backend.main:app",
            host="127.0.0.1",
            port=8000,
            reload=True
        )
    except KeyboardInterrupt:
        print("\n[AERAS] Backend server stopped.")


def run_option_3_tests():
    """Option 3: Run comprehensive system diagnostics and tests."""
    print("\n" + "=" * 60)
    print("      AERAS SYSTEM DIAGNOSTICS & VERIFICATION (OPTION 2)")
    print("=" * 60)
    init_db()
    seed_resources()

    test_file = BASE_DIR / "tests" / "test_aeras.py"
    cmd = [sys.executable, "-m", "unittest", str(test_file)]
    subprocess.run(cmd)


def run_option_4_both():
    """Option 4: Launch both FastAPI Backend and Streamlit Dashboard concurrently."""
    print("\n[AERAS] Launching FastAPI Backend (Port 8000) and Streamlit (Port 8501)...")
    init_db()
    seed_resources()

    backend_proc = subprocess.Popen([
        sys.executable,
        "-m",
        "uvicorn",
        "backend.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000"
    ])

    dashboard_path = BASE_DIR / "frontend" / "dashboard.py"
    try:
        subprocess.run([
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(dashboard_path),
            "--server.port=8501",
            "--server.headless=false"
        ])
    except KeyboardInterrupt:
        print("\n[AERAS] Shutting down services...")
    finally:
        backend_proc.terminate()
        backend_proc.wait()


def main():
    # If run directly with `streamlit run app.py`, execute dashboard inline
    if is_running_under_streamlit():
        from frontend.dashboard import run_dashboard
        init_db()
        seed_resources()
        run_dashboard()
        return

    parser = argparse.ArgumentParser(description="AERAS Emergency Allocation Orchestrator")
    parser.add_argument(
        "option",
        nargs="?",
        default=None,
        help="Choose: 1 (Dashboard), 2 (Backend API), 3 (Run Tests), 4 (Run Both)"
    )
    args = parser.parse_args()

    # Pre-initialize database
    init_db()
    seed_resources()

    choice = args.option
    if not choice:
        print("=" * 60)
        print("   AERAS - ADAPTIVE EMERGENCY RESOURCE ALLOCATION SYSTEM   ")
        print("=" * 60)
        print(" Select an option to run:")
        print("  [1] Option 1: Run Streamlit Dashboard (UI & Spatial Maps)")
        print("  [2] Option 2: Run FastAPI Backend Server (REST API)")
        print("  [3] Option 3: Run System Diagnostics & Unit Tests")
        print("  [4] Option 4: Run Full Stack (Backend + Dashboard)")
        print("  [0] Exit")
        print("=" * 60)

        try:
            choice = input("Enter choice (1, 2, 3, 4, 0): ").strip()
        except (EOFError, KeyboardInterrupt):
            choice = "1"

    if choice == "1":
        run_option_1_dashboard()
    elif choice == "2":
        run_option_2_backend()
    elif choice == "3":
        run_option_3_tests()
    elif choice == "4":
        run_option_4_both()
    elif choice == "0":
        print("[AERAS] Exiting. Stay safe!")
    else:
        print(f"[AERAS] Unknown option '{choice}'. Defaulting to Option 1: Dashboard...")
        run_option_1_dashboard()


if __name__ == "__main__":
    main()