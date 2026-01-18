import pandas as pd
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import joblib
import os
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class JobRecommendationEngine:
    def __init__(self):
        self.vectorizer = None
        self.job_vectors = None
        self.job_postings_df = None
        self.portfolio_df = None
        self.model_path = "job_recommendation_model.pkl"
        
    def load_data(self):
        """Load job postings and portfolio data"""
        try:
            self.job_postings_df = pd.read_csv("JobPostings.csv", header=None)
            self.job_postings_df.columns = [
                "id", "email", "company_name", "company_description", "job_title",
                "job_description", "skills_required", "education_required", "location",
                "country", "date_posted", "is_verified", "contact_number", "company_link",
                "other", "mbti", "mbti_filename"
            ]
            logger.info(f"Loaded {len(self.job_postings_df)} job postings")
            
            self.portfolio_df = pd.read_csv("Portfolio.csv", header=None)
            self.portfolio_df.columns = [
                "id", "email", "introduction", "education", "experience", "project",
                "skill_1", "skill_2", "skill_3", "extra_1", "availability", "timestamp"
            ]
            logger.info(f"Loaded {len(self.portfolio_df)} portfolios")
            
            return True
        except Exception as e:
            logger.error(f"Error loading data: {str(e)}")
            return False
    
    def preprocess_data(self):
        """Preprocess the data for recommendation engine"""
        try:
            self.job_postings_df['full_text'] = self.job_postings_df[
                ['job_title', 'job_description', 'skills_required']
            ].fillna('').agg(' '.join, axis=1)
            
            self.portfolio_df['full_text'] = self.portfolio_df[
                ['introduction', 'education', 'experience', 'skill_1', 'skill_2', 'skill_3']
            ].fillna('').agg(' '.join, axis=1)
            
            logger.info("Data preprocessing completed")
            return True
        except Exception as e:
            logger.error(f"Error preprocessing data: {str(e)}")
            return False
    
    def train_model(self):
        """Train the TF-IDF vectorizer and create job vectors"""
        try:
            self.vectorizer = TfidfVectorizer(
                max_features=5000,
                stop_words='english',
                ngram_range=(1, 2)
            )
            
            self.job_vectors = self.vectorizer.fit_transform(self.job_postings_df['full_text'])
            
            logger.info(f"Model trained with {self.job_vectors.shape[1]} features")
            return True
        except Exception as e:
            logger.error(f"Error training model: {str(e)}")
            return False
    
    def save_model(self):
        """Save the trained model"""
        try:
            model_data = {
                'vectorizer': self.vectorizer,
                'job_vectors': self.job_vectors,
                'job_postings_df': self.job_postings_df,
                'portfolio_df': self.portfolio_df,
                'trained_at': datetime.now().isoformat()
            }
            
            joblib.dump(model_data, self.model_path)
            logger.info(f"Model saved to {self.model_path}")
            return True
        except Exception as e:
            logger.error(f"Error saving model: {str(e)}")
            return False
    
    def load_model(self):
        """Load the trained model"""
        try:
            if os.path.exists(self.model_path):
                model_data = joblib.load(self.model_path)
                self.vectorizer = model_data['vectorizer']
                self.job_vectors = model_data['job_vectors']
                self.job_postings_df = model_data['job_postings_df']
                self.portfolio_df = model_data['portfolio_df']
                logger.info("Model loaded successfully")
                return True
            else:
                logger.warning("No saved model found")
                return False
        except Exception as e:
            logger.error(f"Error loading model: {str(e)}")
            return False
    
    ## Recommend jobs based on skills (did not use the path)
    def recommend_jobs_by_skills(self, skill_text, top_n=5):
        """Recommend jobs based on skills"""
        if not skill_text or not skill_text.strip():
            return []
        
        try:
            skill_vector = self.vectorizer.transform([skill_text])
            
            similarities = cosine_similarity(skill_vector, self.job_vectors).flatten()
            
            top_indices = similarities.argsort()[-top_n:][::-1]
            
            recommendations = []
            for idx in top_indices:
                if similarities[idx] > 0:
                    job = self.job_postings_df.iloc[idx]
                    recommendations.append({
                        'job_id': int(job['id']),
                        'job_title': job['job_title'],
                        'company_name': job['company_name'],
                        'location': job['location'],
                        'country': job['country'],
                        'skills_required': job['skills_required'],
                        'education_required': job['education_required'],
                        'job_description': job['job_description'],
                        'contact_number': job['contact_number'],
                        'company_link': job['company_link'],
                        'similarity_score': float(similarities[idx])
                    })
            
            return recommendations
        except Exception as e:
            logger.error(f"Error in job recommendation: {str(e)}")
            return []
    
    ## Recommend jobs based on portfolio (but fail)
    def recommend_jobs_by_portfolio(self, email, top_n=5):
        """Recommend jobs based on user's portfolio"""
        try:
            user_portfolio = self.portfolio_df[self.portfolio_df['email'] == email]
            
            if user_portfolio.empty:
                return []
            
            portfolio = user_portfolio.iloc[0]
            
            portfolio_text = ' '.join([
                str(portfolio['introduction']),
                str(portfolio['education']),
                str(portfolio['experience']),
                str(portfolio['skill_1']),
                str(portfolio['skill_2']),
                str(portfolio['skill_3'])
            ])
            
            return self.recommend_jobs_by_skills(portfolio_text, top_n)
        except Exception as e:
            logger.error(f"Error in portfolio-based recommendation: {str(e)}")
            return []
    
    def get_job_details(self, job_id):
        """Get detailed information about a specific job"""
        try:
            job = self.job_postings_df[self.job_postings_df['id'] == job_id]
            if not job.empty:
                return job.iloc[0].to_dict()
            return None
        except Exception as e:
            logger.error(f"Error getting job details: {str(e)}")
            return None

def train_and_save_model():
    """Main function to train and save the model"""
    engine = JobRecommendationEngine()
    
    if not engine.load_data():
        logger.error("Failed to load data")
        return False
    
    if not engine.preprocess_data():
        logger.error("Failed to preprocess data")
        return False
    
    if not engine.train_model():
        logger.error("Failed to train model")
        return False
    
    if not engine.save_model():
        logger.error("Failed to save model")
        return False
    
    logger.info("Model training completed successfully")
    return True

if __name__ == "__main__":
    train_and_save_model()
