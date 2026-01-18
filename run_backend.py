"""
Simple script to run the AI Job Recommendation System Backend
"""

import subprocess
import sys
import time

def run_backend():
    print("=" * 50)
    print("  AI Job Recommendation System Backend")
    print("=" * 50)
    print()
    print("Starting server on port 8001...")
    print("Server will be available at:")
    print("- API: http://localhost:8001")
    print("- Documentation: http://localhost:8001/docs")
    print("- Health Check: http://localhost:8001/health")
    print()
    print("Press Ctrl+C to stop the server")
    print("=" * 50)
    print()

    while True:
        try:
            subprocess.run([
                sys.executable, "-m", "uvicorn", 
                "main:app", 
                "--reload", 
                "--host", "0.0.0.0", 
                "--port", "8001"
            ], check=True)
        except KeyboardInterrupt:
            print("\n\nServer stopped by user. Exiting...")
            break
        except subprocess.CalledProcessError as e:
            print(f"\nServer crashed with error: {e}")
            print("Restarting in 5 seconds...")
            time.sleep(5)
        except Exception as e:
            print(f"\nUnexpected error: {e}")
            print("Restarting in 5 seconds...")
            time.sleep(5)

if __name__ == "__main__":
    run_backend() 