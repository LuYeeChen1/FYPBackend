import pyodbc
import logging
from contextlib import contextmanager
from typing import Optional
import time

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ==========================================
# Database Configuration
# ==========================================

# Database Configuration
DRIVER_NAME = 'ODBC Driver 18 for SQL Server'
# 必须和你 SSMS 里的名字一模一样
SERVER_NAME = r'LAPTOP-29H67T7T\SQLEXPRESS' 
DATABASE_NAME = 'FYP_Database_New'


def get_connection_string(db_name=DATABASE_NAME):
    """
    Generates the connection string dynamically.
    """
    return (
        f"DRIVER={{{DRIVER_NAME}}};"
        f"SERVER={SERVER_NAME};"
        f"DATABASE={db_name};"
        f"Trusted_Connection=yes;"
        f"TrustServerCertificate=yes;"  # Mandatory for Driver 18
        f"Encrypt=yes;"
        f"Connection Timeout=30;"
    )

# ==========================================
# Core Database Functions
# ==========================================

def ensure_database_exists():
    """
    Connects to the 'master' database to check if the target database exists.
    If not, it creates it automatically.
    """
    try:
        # Connect to system 'master' database
        master_conn_str = get_connection_string(db_name='master')
        # autocommit=True is required to run CREATE DATABASE
        with pyodbc.connect(master_conn_str, autocommit=True) as conn:
            cursor = conn.cursor()
            
            # Check if database exists
            cursor.execute(f"SELECT database_id FROM sys.databases WHERE Name = '{DATABASE_NAME}'")
            if not cursor.fetchone():
                logger.info(f"Database '{DATABASE_NAME}' does not exist. Creating it now...")
                cursor.execute(f"CREATE DATABASE {DATABASE_NAME}")
                logger.info(f"Database '{DATABASE_NAME}' created successfully!")
            else:
                logger.info(f"Database '{DATABASE_NAME}' already exists. Proceeding with connection.")
                
    except Exception as e:
        logger.error(f"Failed to ensure database existence: {str(e)}")
        # Fixed the SyntaxWarning here by using double backslash
        raise Exception(f"Could not connect to SQL Server instance. Please ensure the 'SQL Server (SQLEXPRESS)' service is RUNNING in services.msc. Error: {str(e)}")

def get_connection():
    """
    Get a connection to the target database.
    """
    try:
        conn_str = get_connection_string()
        connection = pyodbc.connect(conn_str)
        connection.autocommit = False  # Explicit transaction control
        return connection
    except pyodbc.Error as e:
        logger.error(f"Database connection failed: {str(e)}")
        raise Exception(f"Failed to connect to database: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error during database connection: {str(e)}")
        raise

@contextmanager
def get_db_context():
    """
    Context manager for database operations with automatic cleanup.
    """
    connection = None
    try:
        connection = get_connection()
        yield connection
    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"Database operation failed: {str(e)}")
        raise
    finally:
        if connection:
            try:
                connection.close()
            except Exception as e:
                logger.warning(f"Error closing database connection: {str(e)}")

def test_connection() -> bool:
    """
    Test database connectivity.
    """
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            return result is not None and result[0] == 1
    except Exception as e:
        logger.error(f"Database connection test failed: {str(e)}")
        return False

# ==========================================
# Table Creation Functions
# ==========================================

def create_user_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('Users', 'U') IS NULL
                BEGIN
                    CREATE TABLE Users (
                        full_name NVARCHAR(100) NULL,
                        email NVARCHAR(100) NOT NULL PRIMARY KEY,
                        password NVARCHAR(100) NULL,
                        user_role NVARCHAR(50) NULL
                            CONSTRAINT DF_UserRole DEFAULT 'job_seeker'
                    )
                END
            """)
            conn.commit()
            logger.info("Users table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating Users table: {str(e)}")
        raise

def create_job_postings_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('JobPostings', 'U') IS NULL
                BEGIN
                    CREATE TABLE JobPostings (
                        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        email NVARCHAR(100) NOT NULL,
                        company_name NVARCHAR(255) NULL,
                        company_description NVARCHAR(MAX) NULL,
                        job_title NVARCHAR(255) NULL,
                        job_description NVARCHAR(MAX) NULL,
                        skills_required NVARCHAR(255) NULL,
                        education_required NVARCHAR(255) NULL,
                        location NVARCHAR(255) NULL,
                        country NVARCHAR(255) NULL,
                        date_posted DATETIME NULL DEFAULT GETDATE(),
                        is_verified BIT NULL DEFAULT ((1)),
                        contact_number NVARCHAR(50) NULL,
                        company_link NVARCHAR(255) NULL,
                        other NVARCHAR(MAX) NULL,
                        mbti NVARCHAR(50) NULL,
                        mbti_filename NVARCHAR(255) NULL,
                        FOREIGN KEY (email) REFERENCES Users(email)
                    )
                END
            """)
            # Create Indexes
            cursor.execute("""
                IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='IX_JobPostings_Email')
                CREATE INDEX IX_JobPostings_Email ON JobPostings(email)
            """)
            cursor.execute("""
                IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='IX_JobPostings_DatePosted')
                CREATE INDEX IX_JobPostings_DatePosted ON JobPostings(date_posted DESC)
            """)
            cursor.execute("""
                IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name='IX_JobPostings_Location')
                CREATE INDEX IX_JobPostings_Location ON JobPostings(location)
            """)
            conn.commit()
            logger.info("JobPostings table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating JobPostings table: {str(e)}")
        raise

def create_portfolio_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('job_seeker_portfolio', 'U') IS NULL
                BEGIN
                    CREATE TABLE job_seeker_portfolio (
                        email NVARCHAR(100) NOT NULL PRIMARY KEY,
                        intro NVARCHAR(MAX) NULL,
                        education NVARCHAR(MAX) NULL,
                        experience NVARCHAR(MAX) NULL,
                        optional_experience NVARCHAR(MAX) NULL,
                        first_interest NVARCHAR(255) NULL,
                        second_interest NVARCHAR(255) NULL,
                        third_interest NVARCHAR(255) NULL,
                        other_info NVARCHAR(MAX) NULL,
                        skill_learned NVARCHAR(MAX) NULL,
                        submitted_at DATETIME NULL DEFAULT GETDATE(),
                        FOREIGN KEY (email) REFERENCES Users(email)
                    )
                END
            """)
            conn.commit()
            logger.info("job_seeker_portfolio table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating job_seeker_portfolio table: {str(e)}")
        raise

def create_courses_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('Courses', 'U') IS NULL
                BEGIN
                    CREATE TABLE Courses (
                        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        lecturer_email NVARCHAR(100) NOT NULL,
                        title NVARCHAR(255) NOT NULL,
                        description NVARCHAR(MAX) NULL,
                        time NVARCHAR(100) NULL,
                        created_at DATETIME NULL DEFAULT GETDATE(),
                        updated_at DATETIME NULL DEFAULT GETDATE(),
                        FOREIGN KEY (lecturer_email) REFERENCES Users(email)
                    )
                END
            """)
            conn.commit()
            logger.info("Courses table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating Courses table: {str(e)}")
        raise

def create_course_enrollments_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('CourseEnrollments', 'U') IS NULL
                BEGIN
                    CREATE TABLE CourseEnrollments (
                        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        course_id INT NOT NULL,
                        user_email NVARCHAR(100) NOT NULL,
                        enrolled_at DATETIME NULL DEFAULT GETDATE(),
                        status NVARCHAR(50) NULL DEFAULT 'pending',
                        decision_at DATETIME NULL,
                        FOREIGN KEY (course_id) REFERENCES Courses(id),
                        FOREIGN KEY (user_email) REFERENCES Users(email)
                    )
                END
            """)
            conn.commit()
            logger.info("CourseEnrollments table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating CourseEnrollments table: {str(e)}")
        raise

def create_job_applications_table():
    try:
        with get_db_context() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                IF OBJECT_ID('JobApplications', 'U') IS NULL
                BEGIN
                    CREATE TABLE JobApplications (
                        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
                        hr_email NVARCHAR(100) NOT NULL,
                        applicant_email NVARCHAR(100) NOT NULL,
                        job_title NVARCHAR(255) NOT NULL,
                        company_name NVARCHAR(255) NOT NULL,
                        jobseeker_status NVARCHAR(50) NULL DEFAULT 'submitted',
                        hr_status NVARCHAR(50) NULL DEFAULT 'pending',
                        applied_at DATETIME NULL DEFAULT GETDATE(),
                        updated_at DATETIME NULL DEFAULT GETDATE(),
                        FOREIGN KEY (hr_email) REFERENCES Users(email),
                        FOREIGN KEY (applicant_email) REFERENCES Users(email)
                    )
                END
            """)
            conn.commit()
            logger.info("JobApplications table created/verified successfully")
    except Exception as e:
        logger.error(f"Error creating JobApplications table: {str(e)}")
        raise

def initialize_database():
    """
    Initialize all database tables.
    """
    try:
        logger.info("Starting database initialization...")
        
        # 1. Ensure the Database exists
        ensure_database_exists()

        # 2. Test connection to the specific database
        if not test_connection():
            raise Exception("Database connection test failed after creation.")
        
        # 3. Create all tables in order
        create_user_table()
        create_job_postings_table()
        create_portfolio_table()
        create_courses_table()
        create_course_enrollments_table()
        create_job_applications_table()
        
        logger.info("Database initialization completed successfully!")
        return True
        
    except Exception as e:
        logger.error(f"Database initialization failed: {str(e)}")
        raise

# Main Execution Block
if __name__ == "__main__":
    try:
        initialize_database()
        print("Database initialization completed successfully!")
    except Exception as e:
        print(f"Database initialization failed: {str(e)}")