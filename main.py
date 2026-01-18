from fastapi import FastAPI, HTTPException, Form, UploadFile, File, Body, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, EmailStr, field_validator
from connect_db import get_connection, create_user_table, create_job_postings_table, create_portfolio_table, create_courses_table, create_course_enrollments_table, create_job_applications_table
from login import LoginService
from register import RegisterService
from typing import Optional, List
import os
import logging
from datetime import datetime
import re
from generate_resume_pdf import generate_resume_pdf
import pandas as pd
import pickle
from sklearn.metrics.pairwise import cosine_similarity
from fastapi import APIRouter
from sentence_transformers import SentenceTransformer, util
import numpy as np

# --------------------------------------------------
# Logging Configuration
# --------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# --------------------------------------------------
# FastAPI App Instance
# --------------------------------------------------
app = FastAPI(
    title="AI Job Recommendation System API",
    description="A modern job recommendation system with user authentication and job management",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# --------------------------------------------------
# CORS (allow any origin for demo – tighten in prod)
# --------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------------------------------
# Service Layer Instances
# --------------------------------------------------
login_service = LoginService()
register_service = RegisterService()

# --------------------------------------------------
# Initialise Tables (Users & JobPostings + helpers)
# --------------------------------------------------
try:
    create_user_table()
    create_job_postings_table()
    create_portfolio_table()
    create_courses_table()
    create_course_enrollments_table()
    create_job_applications_table()
    logger.info("All database tables initialized successfully")
except Exception as e:
    logger.error(f"Failed to initialize database tables: {e}")


# --------------------------------------------------
# Pydantic Schemas
# --------------------------------------------------
class JobPost(BaseModel):
    email: EmailStr
    company_name: str
    company_description: str
    job_title: str
    job_description: str
    skills_required: str
    education_required: str
    location: str
    country: str
    contact_number: str
    company_link: Optional[str] = None
    other: Optional[str] = None
    mbti_filename: Optional[str] = None

    # Required‑field validator
    @field_validator('company_name', 'job_title', 'location', 'country')
    @classmethod
    def _required(cls, v):
        if not v or not v.strip():
            raise ValueError('This field is required and cannot be empty')
        return v.strip()

    # Phone validator (E.164 relaxed)
    @field_validator('contact_number')
    @classmethod
    def _phone(cls, v):
        phone_pattern = re.compile(r'^[+]?\d{6,16}$')
        stripped = re.sub(r'[\s\-()]+', '', v)
        if not phone_pattern.match(stripped):
            raise ValueError('Invalid phone number format')
        return v

    # URL validator
    @field_validator('company_link')
    @classmethod
    def _url(cls, v):
        if v and not v.startswith(('http://', 'https://')):
            raise ValueError('URL must start with http:// or https://')
        return v


class PortfolioData(BaseModel):
    email: EmailStr
    intro: str
    education: str
    experience: str
    optionalExperience: Optional[str] = None
    firstInterest: Optional[str] = None
    secondInterest: Optional[str] = None
    thirdInterest: Optional[str] = None
    otherInfo: Optional[str] = None
    skill_learned: Optional[str] = None


class HRProfileData(BaseModel):
    user_email: EmailStr
    company_name: str
    contact_info: Optional[str] = None
    description: Optional[str] = None

# --------------------------------------------------
# Helper: Check HR role
# --------------------------------------------------

def is_hr_user(email: str) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_role FROM Users WHERE email = ?", (email,))
        row = cursor.fetchone()
        return bool(row and row[0] == 'human_resource')

# --------------------------------------------------
# Portfolio Endpoints
# --------------------------------------------------

@app.post(
    "/portfolio",
    response_model=dict,
    summary="Submit Portfolio",
    description="Submit or update a job‑seeker portfolio",
)
async def upload_portfolio(
    email: str = Form(...),
    intro: str = Form(...),
    education: str = Form(...),
    experience: str = Form(...),
    optionalExperience: str = Form(None),
    firstInterest: str = Form(None),
    secondInterest: str = Form(None),
    thirdInterest: str = Form(None),
    otherInfo: str = Form(None),
    skill_learned: str = Form(None),
):
    try:
        logger.info("Portfolio submission attempt: %s", email)

        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            raise HTTPException(status_code=400, detail="Invalid email format")

        with get_connection() as conn:
            cursor = conn.cursor()

            # Upsert
            cursor.execute("SELECT email FROM job_seeker_portfolio WHERE email = ?", (email,))
            if cursor.fetchone():
                cursor.execute(
                    """
                    UPDATE job_seeker_portfolio SET
                        intro            = ?,
                        education        = ?,
                        experience       = ?,
                        optional_experience = ?,
                        first_interest   = ?,
                        second_interest  = ?,
                        third_interest   = ?,
                        other_info       = ?,
                        skill_learned    = ?,
                        submitted_at     = GETDATE()
                    WHERE email = ?
                    """,
                    (
                        intro,
                        education,
                        experience,
                        optionalExperience,
                        firstInterest,
                        secondInterest,
                        thirdInterest,
                        otherInfo,
                        skill_learned,
                        email,
                    ),
                )
            else:
                cursor.execute(
                    """
                INSERT INTO job_seeker_portfolio (
                    email, intro, education, experience, optional_experience,
                        first_interest, second_interest, third_interest, other_info, skill_learned
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        email,
                        intro,
                        education,
                        experience,
                        optionalExperience,
                        firstInterest,
                        secondInterest,
                        thirdInterest,
                        otherInfo,
                        skill_learned,
                    ),
                )

            # Also create a synthetic JobPosting row for recommendation training
            cursor.execute(
                """
                INSERT INTO JobPostings (
                    email, company_name, company_description, job_title, job_description,
                    skills_required, education_required, location, country, date_posted,
                    is_verified, contact_number, company_link, other, mbti, mbti_filename
                ) VALUES (?, '', '', ?, ?, ?, ?, '', '', GETDATE(), 1, '', '', '', '', '')
                """,
                (
                    email,
                    firstInterest or '',
                    intro or '',
                    skill_learned or '',
                    education or '',
                ),
            )

            conn.commit()

        return {"success": True, "message": "Portfolio submitted successfully."}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Portfolio error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to submit portfolio")


@app.get("/portfolio", response_model=dict)
async def get_portfolio(email: str):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM job_seeker_portfolio WHERE email = ?", (email,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "portfolio": None}
            data = dict(zip([c[0] for c in cursor.description], row))
            return {"success": True, "portfolio": data}
    except Exception as e:
        logger.error("Fetch portfolio error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to fetch portfolio")

@app.get("/get_portfolio", response_model=dict, summary="Get Job Seeker Portfolio")
async def get_portfolio(email: str = Query(...)):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM job_seeker_portfolio WHERE email = ?", (email,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "portfolio": None}
            data = dict(zip([c[0] for c in cursor.description], row))
            return {"success": True, "portfolio": data}
    except Exception as e:
        logger.error("Fetch portfolio error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to fetch portfolio")

# --------------------------------------------------
# Authentication Endpoints
# --------------------------------------------------

@app.post("/login", response_model=dict, summary="User Login")
async def login(email: str = Form(...), password: str = Form(...)):
    try:
        logger.info("Login attempt: %s", email)
        return login_service.login_user(email, password)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Login error: %s", e)
        raise HTTPException(status_code=500, detail="Login failed. Please try again.")


@app.post("/register", response_model=dict, summary="User Registration")
async def register(
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    user_role: str = Form(...),
):
    try:
        normalized = user_role.lower().replace(' ', '_')
        if normalized not in {"job_seeker", "human_resource", "lecturer"}:
            raise HTTPException(status_code=400, detail="Invalid user role")
        return register_service.register_user(full_name, email, password, normalized)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Registration error: %s", e)
        raise HTTPException(status_code=500, detail="Registration failed. Please try again.")

# --------------------------------------------------
# HR Job Posting Endpoint
# --------------------------------------------------

@app.post("/post_job", response_model=dict, summary="Post New Job (HR only)")
async def post_job(
    email: str = Form(...),
    company_name: str = Form(...),
    company_description: str = Form(...),
    job_title: str = Form(...),
    job_description: str = Form(...),
    skills_required: str = Form(...),
    education_required: str = Form(...),
    location: str = Form(...),
    country: str = Form(...),
    contact_number: str = Form(...),
    company_link: str = Form(None),
    other: str = Form(None),
    mbti_file: UploadFile = File(None),
):
    try:
        if not is_hr_user(email):
            raise HTTPException(status_code=403, detail="Only HR users can post jobs.")

        mbti_filename = None
        if mbti_file and mbti_file.filename:
            base_dir = os.path.dirname(os.path.abspath(__file__))  # This line was over-indented
            uploads_dir = os.path.join(base_dir, 'uploads')
            os.makedirs(uploads_dir, exist_ok=True)
            mbti_filename = mbti_file.filename
            with open(os.path.join(uploads_dir, mbti_filename), 'wb') as f:
                f.write(await mbti_file.read())


        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO JobPostings (
                    email, company_name, company_description, job_title, job_description,
                    skills_required, education_required, location, country,
                    contact_number, company_link, other, mbti_filename
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    email,
                    company_name,
                    company_description,
                    job_title,
                    job_description,
                    skills_required,
                    education_required,
                    location,
                    country,
                    contact_number,
                    company_link,
                    other,
                    mbti_filename,
                ),
            )
            conn.commit()

        return {
            "success": True,
            "message": "Job posted successfully!",
            "job_title": job_title,
            "company_name": company_name,
            "mbti_filename": mbti_filename,
            "timestamp": datetime.now().isoformat(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Post job error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to post job")

@app.post("/edit_job", response_model=dict, summary="Edit Job Posting (HR only)")
async def edit_job(
    job_id: int = Form(...),
    company_name: str = Form(...),
    company_description: str = Form(...),
    job_title: str = Form(...),
    job_description: str = Form(...),
    skills_required: str = Form(...),
    education_required: str = Form(...),
    location: str = Form(...),
    country: str = Form(...),
    contact_number: str = Form(...),
    company_link: str = Form(None),
    other: str = Form(None)
):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE JobPostings SET
                    company_name = ?,
                    company_description = ?,
                    job_title = ?,
                    job_description = ?,
                    skills_required = ?,
                    education_required = ?,
                    location = ?,
                    country = ?,
                    contact_number = ?,
                    company_link = ?,
                    other = ?,
                    updated_at = GETDATE()
                WHERE id = ?
            """, (
                company_name, company_description, job_title, job_description, skills_required,
                education_required, location, country, contact_number, company_link, other, job_id
            ))
            conn.commit()
            return {"success": True, "message": "Job updated successfully."}
    except Exception as e:
        import logging
        logging.error(f"Error editing job: {e}")
        raise HTTPException(status_code=500, detail="Failed to edit job.")

# --------------------------------------------------
# Job Dashboard
# --------------------------------------------------

@app.get("/jobDashboardData", response_model=List[dict], summary="Get Job Listings")
async def get_jobs(jobseeker_email: str = Query(None)):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT jp.id, jp.email, jp.company_name, jp.company_description, jp.job_title, jp.job_description,
                       jp.skills_required, jp.education_required, jp.location, jp.country, jp.date_posted,
                       jp.is_verified, jp.contact_number, jp.company_link, jp.other
                FROM JobPostings jp
                JOIN Users u ON jp.email = u.email
                WHERE u.user_role = 'human_resource'
                ORDER BY jp.date_posted DESC
                """
            )
            jobs = cursor.fetchall()
            columns = [col[0] for col in cursor.description]
            job_list = []
            for job in jobs:
                job_dict = dict(zip(columns, job))
                has_applied = False
                if jobseeker_email:
                    # Check if this user has already applied for this job (by job_title, company_name, applicant_email)
                    cursor.execute(
                        "SELECT 1 FROM JobApplications WHERE applicant_email = ? AND job_title = ? AND company_name = ?",
                        (jobseeker_email, job_dict['job_title'], job_dict['company_name'])
                    )
                    if cursor.fetchone():
                        has_applied = True
                job_dict['has_applied'] = has_applied
                job_list.append(job_dict)
            return job_list
    except Exception as e:
        logger.error(f"Error fetching job listings: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch job listings")

# --------------------------------------------------
# AI Job Recommendation Endpoint
# --------------------------------------------------

@app.post("/jobRecommend", response_model=dict, summary="AI Job Recommendations")
async def recommend_jobs(user_input: dict = Body(...)):
    try:
        from train_job_model import JobRecommendationEngine
        engine = JobRecommendationEngine()

        # Load model if exists, else train
        if not engine.load_model():
            logger.info("Training new model – none cached")
            engine.load_data()
            engine.preprocess_data()
            engine.train_model()
            engine.save_model()

        # Build query string
        job_title = user_input.get("job_title", "")
        skills = user_input.get("skills", "")
        education = user_input.get("education", "")
        combined = " ".join(filter(None, [job_title, skills, education])).strip()

        if not combined:
            return {
                "query": user_input,
                "recommendations": [],
                "message": "Please provide job title, skills, or education information.",
            }

        recommendations = engine.recommend_jobs_by_skills(combined, top_n=10)
        return {
            "query": user_input,
            "recommendations": recommendations,
            "message": f"Found {len(recommendations)} recommendations",
        }

    except Exception as e:
        logger.error("Recommendation error: %s", e)
        raise HTTPException(status_code=500, detail=f"Failed to generate recommendations: {e}")


@app.post("/courseRecommend", response_model=dict, summary="Course Recommendations based on Skill Gaps")
async def recommend_courses(user_input: dict = Body(...)):
    try:
        job_skills = user_input.get("job_skills", "").lower().split(',')
        user_skills = user_input.get("user_skills", "").lower().split(',')
        
        # Clean and normalize skills
        job_skills = [skill.strip() for skill in job_skills if skill.strip()]
        user_skills = [skill.strip() for skill in user_skills if skill.strip()]
        
        # Find missing skills
        missing_skills = [skill for skill in job_skills if skill not in user_skills]
        
        # Count how many job postings require each missing skill
        skill_counts = {}
        with get_connection() as conn:
            cursor = conn.cursor()
            for skill in missing_skills:
                cursor.execute("SELECT COUNT(*) FROM JobPostings WHERE skills_required LIKE ?", (f"%{skill}%",))
                count = cursor.fetchone()[0]
                skill_counts[skill] = count
        max_count = max(skill_counts.values(), default=1)
        
        # Generate course recommendations for missing skills
        course_recommendations = []
        for skill in missing_skills:
            popularity = skill_counts.get(skill, 0)
            similarity_score = popularity / max_count if max_count > 0 else 0.0
            course_recommendations.append({
                "skill": skill,
                "course_title": f"Learn {skill.title()}",
                "course_description": f"Master {skill.title()} programming language",
                "duration": "8-12 weeks",
                "difficulty": "Beginner to Intermediate",
                "similarity_score": similarity_score
            })
        # Sort by similarity_score descending
        course_recommendations.sort(key=lambda x: x["similarity_score"], reverse=True)
        return {
            "missing_skills": missing_skills,
            "course_recommendations": course_recommendations,
            "message": f"Found {len(missing_skills)} skills to learn"
        }
    except Exception as e:
        logger.error(f"Course recommendation error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate course recommendations")

# --------------------------------------------------
# Health Check
# --------------------------------------------------

@app.get("/health", response_model=dict)
async def health_check():
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return {"status": "healthy", "timestamp": datetime.now().isoformat()}
    except Exception as e:
        logger.error("Health check failed: %s", e)
        raise HTTPException(status_code=503, detail="Service unavailable")

# --------------------------------------------------
# Generic Error Handlers
# --------------------------------------------------

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": True, "message": exc.detail, "timestamp": datetime.now().isoformat()},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": True, "message": "Unexpected error", "timestamp": datetime.now().isoformat()},
    )

# --------------------------------------------------
# Utility Endpoints (search, HR views, delete, matching)
# --------------------------------------------------

@app.get("/searchJobTitles", summary="Search Job Titles with Skill Recommendations")
async def search_job_titles(query: str):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT job_title, skills_required
                FROM JobPostings
                WHERE job_title LIKE ?
                GROUP BY job_title, skills_required
                """,
                (f"%{query}%",),
            )
            rows = cursor.fetchall()
            results = [
                {
                    "job_title": row[0],
                    "recommended_skills": [s.strip() for s in row[1].split(',') if s.strip()] if row[1] else [],
                }
                for row in rows
            ]
        return {"success": True, "results": results}
    except Exception as e:
        logger.error("Search job titles error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to search job titles.")


@app.get("/user", response_model=dict)
async def get_user(email: str):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT full_name FROM Users WHERE email = ?", (email,))
            row = cursor.fetchone()
            if not row:
                return {"success": False, "full_name": None}
            return {"success": True, "full_name": row[0]}
    except Exception as e:
        logger.error("Fetch user error: %s", e)
        raise HTTPException(status_code=500, detail="Failed to fetch user")


@app.patch("/user", response_model=dict)
async def update_user_profile(data: dict = Body(...)):
    email = data.get("email")
    full_name = data.get("full_name")
    if not email or not full_name:
        raise HTTPException(status_code=400, detail="Email and full_name are required.")
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            # Try with full schema first
            try:
                cursor.execute("SELECT email FROM [User].[dbo].[Users] WHERE email = ?", (email,))
                user = cursor.fetchone()
                if not user:
                    raise HTTPException(status_code=404, detail=f"User not found: {email}")
                cursor.execute("UPDATE [User].[dbo].[Users] SET full_name = ? WHERE email = ?", (full_name, email))
                conn.commit()
            except Exception as e1:
                # Fallback to just Users table
                try:
                    cursor.execute("SELECT email FROM Users WHERE email = ?", (email,))
                    user = cursor.fetchone()
                    if not user:
                        raise HTTPException(status_code=404, detail=f"User not found: {email}")
                    cursor.execute("UPDATE Users SET full_name = ? WHERE email = ?", (full_name, email))
                    conn.commit()
                except Exception as e2:
                    import traceback
                    logger.error(f"Error updating user profile for {email}: {str(e1)}; fallback: {str(e2)}\n{traceback.format_exc()}")
                    return JSONResponse(status_code=500, content={"success": False, "detail": f"Failed to update profile: {str(e1)}; fallback: {str(e2)}"})
        return {"success": True, "message": "Profile updated successfully."}
    except HTTPException as he:
        return JSONResponse(status_code=he.status_code, content={"success": False, "detail": he.detail})
    except Exception as e:
        import traceback
        logger.error(f"Error updating user profile for {email}: {str(e)}\n{traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"success": False, "detail": f"Failed to update profile: {str(e)}"})

@app.get("/test_db", response_model=dict)
async def test_db():
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT TOP 1 * FROM [User].[dbo].[Users]")
            row = cursor.fetchone()
            return {"success": True, "row": str(row)}
    except Exception as e1:
        try:
            with get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT TOP 1 * FROM Users")
                row = cursor.fetchone()
                return {"success": True, "row": str(row)}
        except Exception as e2:
            return {"success": False, "detail": f"[User].[dbo].[Users] error: {str(e1)}; Users error: {str(e2)}"}


@app.get("/hr/jobs", response_model=list)
async def get_hr_jobs(email: str):
        with get_connection() as conn:
            cursor = conn.cursor()
        cursor.execute("SELECT * FROM JobPostings WHERE email = ?", (email,))
        return [dict(zip([c[0] for c in cursor.description], row)) for row in cursor.fetchall()]


@app.delete("/delete_job", response_model=dict)
async def delete_job(job_id: int):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM JobPostings WHERE id = ?", (job_id,))
        conn.commit()
    return {"success": True}



# Load embedding model only once
model = SentenceTransformer("all-MiniLM-L6-v2")

@app.get("/candidateMatching", response_model=list)
async def candidate_matching(job_id: int):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT skills_required FROM JobPostings WHERE id = ?", (job_id,))
        job = cursor.fetchone()
        if not job:
            return []

        job_text = job[0] or ""
        job_embedding = model.encode(job_text, convert_to_tensor=True)

        cursor.execute("SELECT email, skill_learned, education, experience FROM job_seeker_portfolio")
        candidates = []

        for email, skill_learned, education, experience in cursor.fetchall():
            if not skill_learned:
                continue

            # Generate embedding for candidate's skill text
            candidate_text = skill_learned or ""
            candidate_embedding = model.encode(candidate_text, convert_to_tensor=True)

            # Cosine similarity
            similarity = float(util.cos_sim(job_embedding, candidate_embedding)[0][0])

            # Get full name
            cursor.execute("SELECT full_name FROM Users WHERE email = ?", (email,))
            full_name_row = cursor.fetchone()
            full_name = full_name_row[0] if full_name_row else email

            candidates.append({
                "email": email,
                "full_name": full_name,
                "skill_learned": skill_learned,
                "education": education,
                "experience": experience,
                "similarity_score": round(similarity, 3),
            })

        candidates.sort(key=lambda c: -c["similarity_score"])
        return candidates

@app.post("/apply_job", response_model=dict, summary="Apply for a Job")
async def apply_job(
    jobseeker_email: str = Form(...),
    job_title: str = Form(...),
    company_name: str = Form(...),
    hr_email: str = Form(None),
    job_id: int = Form(None)
):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()

            # If job_id is provided, fetch job details
            if job_id is not None:
                cursor.execute("SELECT email, job_title, company_name FROM JobPostings WHERE id = ?", (job_id,))
                job_posting = cursor.fetchone()
                if not job_posting:
                    raise HTTPException(status_code=404, detail="Job posting not found")
                db_hr_email, db_job_title, db_company_name = job_posting
                hr_email = hr_email or db_hr_email
                job_title = job_title or db_job_title
                company_name = company_name or db_company_name

            # Check if applicant exists
            cursor.execute("SELECT email FROM Users WHERE email = ?", (jobseeker_email,))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Applicant (jobseeker) not found")
            # Check if HR exists
            cursor.execute("SELECT email FROM Users WHERE email = ?", (hr_email,))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="HR user not found")

            # Check for duplicate application (by applicant, HR, job title, and company)
            cursor.execute(
                "SELECT id FROM JobApplications WHERE applicant_email = ? AND hr_email = ? AND job_title = ? AND company_name = ?",
                (jobseeker_email, hr_email, job_title, company_name)
            )
            if cursor.fetchone():
                raise HTTPException(status_code=409, detail="You have already applied for this job.")

            # Insert into JobApplications (no job_id/job_posting_id)
            cursor.execute(
                """
                INSERT INTO JobApplications (
                    applicant_email, hr_email, job_title, company_name, jobseeker_status, hr_status
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (jobseeker_email, hr_email, job_title, company_name, 'submitted', 'pending')
            )
            conn.commit()

        return {"success": True, "message": "Applied successfully!"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error applying for job: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to apply for job: {e}")

@app.get("/job_applications", response_model=list, summary="Get Job Applications")
async def get_job_applications(hr_email: str = None, jobseeker_email: str = None):
    try:
        query = """
            SELECT
                id,
                applicant_email,
                hr_email,
                job_title,
                company_name,
                jobseeker_status,
                hr_status,
                applied_at,
                updated_at
            FROM JobApplications
        """
        params = []
        conditions = []

        if hr_email:
            conditions.append("hr_email = ?")
            params.append(hr_email)
        if jobseeker_email:
            conditions.append("applicant_email = ?")
            params.append(jobseeker_email)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            columns = [column[0] for column in cursor.description]
            return [dict(zip(columns, row)) for row in rows]
    except Exception as e:
        logger.error(f"Error fetching job applications: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch job applications")

@app.patch("/update_application_status", response_model=dict, summary="Update Application Status")
async def update_application_status(
    application_id: int = Body(...),
    jobseeker_status: str = Body(None),
    hr_status: str = Body(None)
):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            if jobseeker_status:
                cursor.execute("UPDATE JobApplications SET jobseeker_status = ?, updated_at = GETDATE() WHERE id = ?", (jobseeker_status, application_id))
            if hr_status:
                cursor.execute("UPDATE JobApplications SET hr_status = ?, updated_at = GETDATE() WHERE id = ?", (hr_status, application_id))
            conn.commit()
            return {"success": True}
    except Exception as e:
        import logging
        logging.error(f"Error updating application status: {e}")
        raise HTTPException(status_code=500, detail="Failed to update application status.")

@app.post("/create_course", response_model=dict, summary="Create a new course (Lecturer only)")
async def create_course(
    lecturer_email: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    time: str = Form(None)
):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT user_role FROM Users WHERE email = ?", (lecturer_email,))
            row = cursor.fetchone()
            if not row or row[0] != "lecturer":
                raise HTTPException(status_code=403, detail="Only lecturers can create courses.")
            # Only insert columns that exist
            cursor.execute(
                "INSERT INTO Courses (lecturer_email, title, description, time) VALUES (?, ?, ?, ?)",
                (lecturer_email, title, description, time)
            )
            conn.commit()
        return {"success": True, "message": "Course created successfully."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create course: {str(e)}")


@app.get("/courses", response_model=dict, summary="List all courses or filter by lecturer")
async def list_courses(lecturer_email: str = Query(None)):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            if lecturer_email:
                cursor.execute("SELECT * FROM Courses WHERE lecturer_email = ?", (lecturer_email,))
            else:
                cursor.execute("SELECT * FROM Courses")
            rows = cursor.fetchall()
            columns = [col[0] for col in cursor.description]
            courses = [dict(zip(columns, row)) for row in rows]
        return {"success": True, "courses": courses}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch courses: {str(e)}")


@app.post("/edit_course", response_model=dict, summary="Edit an existing course (Lecturer only)")
async def edit_course(
    course_id: int = Form(...),
    lecturer_email: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    time: str = Form(None)
):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            # Only allow the lecturer who created the course to edit
            cursor.execute("SELECT lecturer_email FROM Courses WHERE id = ?", (course_id,))
            row = cursor.fetchone()
            if not row or row[0] != lecturer_email:
                raise HTTPException(status_code=403, detail="You can only edit your own courses.")
            cursor.execute("""
                UPDATE Courses
                SET title = ?, description = ?, time = ?, updated_at = GETDATE()
                WHERE id = ?
            """, (title, description, time, course_id))
            conn.commit()
        return {"success": True, "message": "Course updated successfully."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update course: {str(e)}")

@app.delete("/delete_course", response_model=dict)
async def delete_course(course_id: int):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM Courses WHERE id = ?", (course_id,))
            conn.commit()
        return {"success": True, "message": "Course deleted successfully."}
    except Exception as e:
        import traceback
        logger.error(f"Error deleting course {course_id}: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to delete course: {str(e)}")


# --------------------------------------------------
# Resume Endpoints
# --------------------------------------------------

# --------------------------------------------------
# Uvicorn Entrypoint (only when run directly)
# --------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)

@app.post("/join_course", response_model=dict)
async def join_course(course_id: int = Body(...), user_email: str = Body(...)):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            # Prevent duplicate applications
            cursor.execute("SELECT id FROM CourseEnrollments WHERE course_id = ? AND user_email = ?", (course_id, user_email))
            if cursor.fetchone():
                return {"success": False, "detail": "You have already applied for this course."}
            cursor.execute(
                "INSERT INTO CourseEnrollments (course_id, user_email) VALUES (?, ?)",
                (course_id, user_email)
            )
            conn.commit()
        return {"success": True}
    except Exception as e:
        return {"success": False, "detail": str(e)}

@app.get("/course_enrollments", response_model=dict)
async def course_enrollments(lecturer_email: str = None, user_email: str = None):
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            if lecturer_email:
                # Existing logic for lecturers
                cursor.execute("SELECT id, title FROM Courses WHERE lecturer_email = ?", (lecturer_email,))
                courses = cursor.fetchall()
                result = []
                for course_id, title in courses:
                    cursor.execute(
                        "SELECT id, user_email, status FROM CourseEnrollments WHERE course_id = ?",
                        (course_id,)
                    )
                    applicants = [
                        {"id": row[0], "user_email": row[1], "status": row[2]}
                        for row in cursor.fetchall()
                    ]
                    result.append({"id": course_id, "title": title, "applicants": applicants})
                return {"success": True, "courses": result}
            elif user_email:
                # New logic for job seekers
                cursor.execute("SELECT course_id FROM CourseEnrollments WHERE user_email = ?", (user_email,))
                joined = [row[0] for row in cursor.fetchall()]
                return {"success": True, "joined_courses": joined}
            else:
                return {"success": False, "detail": "No filter provided."}
    except Exception as e:
        return {"success": False, "detail": str(e)}

@app.patch("/course_enrollment_decision", response_model=dict)
async def course_enrollment_decision(enrollment_id: int = Body(...), status: str = Body(...)):
    try:
        if status not in {"accepted", "rejected"}:
            return {"success": False, "detail": "Invalid status"}
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE CourseEnrollments SET status = ?, decision_at = GETDATE() WHERE id = ?",
                (status, enrollment_id)
            )
            conn.commit()
        return {"success": True}
    except Exception as e:
        return {"success": False, "detail": str(e)}
