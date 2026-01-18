from fastapi import HTTPException, status
from connect_db import get_connection
import re
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

class LoginService:
    def login_user(self, email: str, password: str) -> dict:
        """
        Authenticate user with email and password
        
        Args:
            email (str): User's email address
            password (str): User's password
            
        Returns:
            dict: User information and authentication status
            
        Raises:
            HTTPException: If authentication fails or other errors occur
        """
        try:
            # Input validation
            if not email or not password:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Email and password are required"
                )
            
            # Validate email format
            if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid email format"
                )
            
            # Validate password length
            if len(password) < 6:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password must be at least 6 characters long"
                )
            
            with get_connection() as conn:
                cursor = conn.cursor()
                
                # Get user information
                cursor.execute("""
                    SELECT full_name, user_role, email 
                    FROM Users 
                    WHERE email = ? AND password = ?
                """, (email, password))
                
                user = cursor.fetchone()

                if not user:
                    logger.warning(f"Failed login attempt for email: {email}")
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Invalid email or password. Please check your credentials and try again."
                    )

                full_name, user_role, user_email = user
                
                # Log successful login
                logger.info(f"Successful login for user: {email} (Role: {user_role})")
                
                # Return enhanced user information
                return {
                    "success": True,
                    "message": f"Welcome back, {full_name}!",
                    "email": user_email,
                    "full_name": full_name,
                    "user_role": user_role,
                    "login_time": datetime.now().isoformat(),
                    "session_info": {
                        "user_id": user_email,
                        "role": user_role,
                        "authenticated": True
                    }
                }

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Login error for {email}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Login service is temporarily unavailable. Please try again later."
            )
    
    def validate_user_session(self, email: str) -> dict:
        """
        Validate if a user session is still valid
        
        Args:
            email (str): User's email address
            
        Returns:
            dict: User session validation result
        """
        try:
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT full_name, user_role 
                    FROM Users 
                    WHERE email = ?
                """, (email,))
                
                user = cursor.fetchone()
                
                if not user:
                    return {
                        "valid": False,
                        "message": "User not found"
                    }
                
                full_name, user_role = user
                
                return {
                    "valid": True,
                    "user_info": {
                        "email": email,
                        "full_name": full_name,
                        "user_role": user_role
                    },
                    "message": "Session is valid"
                }
                
        except Exception as e:
            logger.error(f"Session validation error for {email}: {str(e)}")
            return {
                "valid": False,
                "message": "Session validation failed"
            }
    
    def get_user_profile(self, email: str) -> dict:
        """
        Get user profile information
        
        Args:
            email (str): User's email address
            
        Returns:
            dict: User profile information
        """
        try:
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT full_name, user_role, email 
                    FROM Users 
                    WHERE email = ?
                """, (email,))
                
                user = cursor.fetchone()
                
                if not user:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="User not found"
                    )
                
                full_name, user_role, user_email = user
                
                return {
                    "success": True,
                    "profile": {
                        "email": user_email,
                        "full_name": full_name,
                        "user_role": user_role,
                        "last_updated": datetime.now().isoformat()
                    }
                }
                
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error getting user profile for {email}: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve user profile"
            )

