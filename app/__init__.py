"""
LLM Code Deployment Application
Automated web application deployment using AI and GitHub Pages
"""

__version__ = "1.0.0"
__author__ = "LLM Code Deployment Team"
__description__ = "Automated web application deployment using AI"

from app.main import app
from app.models import BuildRequest, RevisionRequest, EvaluationResponse

__all__ = ['app', 'BuildRequest', 'RevisionRequest', 'EvaluationResponse']