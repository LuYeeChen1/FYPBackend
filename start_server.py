"""
AI Job Recommendation System - Server Startup Script

This script provides an easy way to start the FastAPI server with proper configuration
and error handling.
"""

import os
import sys
import logging
import uvicorn
from pathlib import Path

# Add the current directory to Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def setup_logging():
    """Setup logging configuration"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('server.log'),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger(__name__)

def check_dependencies():
    """Check if all required dependencies are installed"""
    required_packages = [
        'fastapi',
        'uvicorn',
        'pyodbc',
        'pandas',
        'numpy',
        'sklearn',
        'joblib',
        'pydantic'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print(f"Missing required packages: {', '.join(missing_packages)}")
        print("Please install them using: pip install -r requirements.txt")
        return False
    
    print("All required packages are installed")
    return True

def check_database_connection():
    """Check database connectivity"""
    try:
        from connect_db import test_connection, initialize_database
        logger = logging.getLogger(__name__)
        
        print("Testing database connection...")
        if test_connection():
            print("Database connection successful")
            
            print("Initializing database tables...")
            initialize_database()
            print("Database initialization completed")
            return True
        else:
            print("Database connection failed")
            return False
            
    except Exception as e:
        print(f"Database error: {str(e)}")
        return False

def main():
    """Main startup function"""
    print("Starting AI Job Recommendation System Backend...")
    print("=" * 60)
    
    # Setup logging
    logger = setup_logging()
    logger.info("Starting server initialization...")
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Check database connection
    if not check_database_connection():
        print("\nDatabase connection failed. Please check your SQL Server configuration.")
        print("Make sure SQL Server is running and the connection details in connect_db.py are correct.")
        sys.exit(1)
    
# Server configuration
    host = os.getenv("API_HOST", "0.0.0.0")
    # 重点：修改这里为 8001
    port = int(os.getenv("API_PORT", 8001)) 
    reload = os.getenv("ENVIRONMENT", "development") == "development"
    
    print(f"\nServer Configuration:")
    print(f"   Host: {host}")
    print(f"   Port: {port}")
    print(f"   Reload: {reload}")
    print(f"   Environment: {os.getenv('ENVIRONMENT', 'development')}")
    
    print(f"\nAPI Documentation will be available at:")
    print(f"   Swagger UI: http://localhost:{port}/docs")
    print(f"   ReDoc: http://localhost:{port}/redoc")
    
    print(f"\nHealth Check: http://localhost:{port}/health")
    
    print("\n" + "=" * 60)
    print("Starting server...")
    print("Press Ctrl+C to stop the server")
    print("=" * 60)
    
    try:
        # Start the server
        uvicorn.run(
            "main:app",
            host=host,
            port=port,
            reload=reload,
            log_level="info",
            access_log=True
        )
    except KeyboardInterrupt:
        print("\n\nServer stopped by user")
        logger.info("Server stopped by user")
    except Exception as e:
        print(f"\nServer error: {str(e)}")
        logger.error(f"Server error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main() 