import os
import re
import logging
from fastapi import HTTPException, status
from connect_db import get_connection
from datetime import datetime

logger = logging.getLogger(__name__)

class RegisterService:
    """
    Service class for user registration functionality
    """
    
    def __init__(self):
        self.min_password_length = 6
        self.max_name_length = 100
        self.max_email_length = 100

    def validate_email(self, email: str) -> bool:
        """
        Validate email format and uniqueness
        
        Args:
            email (str): Email address to validate
            
        Returns:
            bool: True if email is valid and unique
        """
        # Check email format
        email_pattern = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        if not email_pattern.match(email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email format. Please enter a valid email address."
            )
        
        # Check email length
        if len(email) > self.max_email_length:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Email address is too long. Maximum length is {self.max_email_length} characters."
            )
        
        return True

    def validate_password(self, password: str) -> bool:
        """
        Validate password strength
        
        Args:
            password (str): Password to validate
            
        Returns:
            bool: True if password meets requirements
        """
        if len(password) < self.min_password_length:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Password must be at least {self.min_password_length} characters long."
            )
        
        # Check for at least one letter and one number
        if not re.search(r'[A-Za-z]', password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one letter."
            )
        
        if not re.search(r'\d', password):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password must contain at least one number."
            )
        
        return True

    def validate_full_name(self, full_name: str) -> bool:
        """
        Validate full name format
        
        Args:
            full_name (str): Full name to validate
            
        Returns:
            bool: True if name is valid
        """
        if not full_name or not full_name.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Full name is required and cannot be empty."
            )
        
        if len(full_name.strip()) > self.max_name_length:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Full name is too long. Maximum length is {self.max_name_length} characters."
            )
        
        # Check for valid characters (letters, spaces, hyphens, apostrophes)
        if not re.match(r"^[a-zA-Z\s\-']+$", full_name.strip()):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Full name can only contain letters, spaces, hyphens, and apostrophes."
            )
        
        return True

    def validate_user_role(self, user_role: str) -> bool:
        """
        Validate user role
        
        Args:
            user_role (str): User role to validate
            
        Returns:
            bool: True if role is valid
        """
        valid_roles = ["job_seeker", "human_resource", "lecturer"]
        if user_role not in valid_roles:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid user role. Must be one of: {', '.join(valid_roles)}"
            )
        
        return True

    def register_user(
        self,
        full_name: str,
        email: str,
        password: str,
        user_role: str = "job_seeker"
    ) -> dict:
        """
        Register a new user account
        
        Args:
            full_name (str): User's full name
            email (str): User's email address
            password (str): User's password
            user_role (str): User role (default: job_seeker)
            
        Returns:
            dict: Registration result with user information
            
        Raises:
            HTTPException: If registration fails or validation errors occur
        """
        try:
            logger.info(f"Registration attempt for email: {email}")
            
            # Input validation
            self.validate_full_name(full_name)
            self.validate_email(email)
            self.validate_password(password)
            self.validate_user_role(user_role)
            
            # Clean input data
            clean_full_name = full_name.strip()
            clean_email = email.lower().strip()
            
            with get_connection() as conn:
                cursor = conn.cursor()

                # Check if the email already exists
                cursor.execute("SELECT email FROM Users WHERE email = ?", (clean_email,))
                existing_user = cursor.fetchone()
                
                if existing_user:
                    logger.warning(f"Registration failed - Email already exists: {clean_email}")
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="An account with this email address already exists. Please use a different email or try logging in."
                    )

                # Insert new user
                cursor.execute("""
                    INSERT INTO Users (
                        full_name, email, password, user_role
                    ) VALUES (?, ?, ?, ?)
                """, (
                    clean_full_name, clean_email, password, user_role
                ))

                conn.commit()
                
                logger.info(f"User registered successfully: {clean_email} (Role: {user_role})")
                
                # Return enhanced registration response
                return {
                    "success": True,
                    "message": f"Account created successfully! Welcome to the AI Job Recommendation System, {clean_full_name}!",
                    "user_info": {
                        "email": clean_email,
                        "full_name": clean_full_name,
                        "user_role": user_role,
                        "registration_time": datetime.now().isoformat()
                    },
                    "next_steps": {
                        "job_seeker": "You can now log in and create your portfolio for personalized job recommendations.",
                        "human_resource": "You can now log in and post job opportunities for job seekers."
                    }.get(user_role, "You can now log in to access the system.")
                }
                
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Registration error for {email}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Registration failed. Please try again later. If the problem persists, contact support."
            )

    def check_email_availability(self, email: str) -> dict:
        """
        Check if an email address is available for registration
        
        Args:
            email (str): Email address to check
            
        Returns:
            dict: Availability status
        """
        try:
            self.validate_email(email)
            clean_email = email.lower().strip()
            
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT email FROM Users WHERE email = ?", (clean_email,))
                existing_user = cursor.fetchone()
                
                return {
                    "available": existing_user is None,
                    "email": clean_email,
                    "message": "Email is available" if existing_user is None else "Email is already registered"
                }
                
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Email availability check error for {email}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to check email availability"
            )

    def get_registration_stats(self) -> dict:
        """
        Get registration statistics
        
        Returns:
            dict: Registration statistics
        """
        try:
            with get_connection() as conn:
                cursor = conn.cursor()
                
                # Get total users
                cursor.execute("SELECT COUNT(*) FROM Users")
                total_users_result = cursor.fetchone()
                total_users = total_users_result[0] if total_users_result else 0
                
                # Get users by role
                cursor.execute("""
                    SELECT user_role, COUNT(*) 
                    FROM Users 
                    GROUP BY user_role
                """)
                role_results = cursor.fetchall()
                role_stats = {}
                for role, count in role_results:
                    role_stats[str(role)] = count
                
                return {
                    "success": True,
                    "statistics": {
                        "total_users": total_users,
                        "job_seekers": role_stats.get("job_seeker", 0),
                        "human_resources": role_stats.get("human_resource", 0),
                        "last_updated": datetime.now().isoformat()
                    }
                }
                
        except Exception as e:
            logger.error(f"Error getting registration stats: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve registration statistics"
            )
