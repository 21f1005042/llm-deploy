from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
import asyncio
import os
import sys
from typing import List, Optional, Dict, Any
import uuid
import logging
import time

# Add the app directory to Python path
sys.path.append('/app')

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Import application modules
from app.models import BuildRequest, EvaluationResponse, RevisionRequest
from app.llm_client import LLMClient
from app.github_client import GitHubClient
from app.evaluation_client import EvaluationClient
from app.utils import verify_secret, save_attachments

# Initialize FastAPI app
app = FastAPI(
    title="LLM Code Deployment",
    description="Automatically generate and deploy web applications using AI",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Mount static files and templates
app.mount("/static", StaticFiles(directory="/app/static"), name="static")
templates = Jinja2Templates(directory="/app/templates")

# Initialize clients
llm_client = LLMClient()
github_client = GitHubClient()
evaluation_client = EvaluationClient()

# In-memory storage for task tracking
task_store = {}

class HealthResponse(BaseModel):
    status: str
    version: str

@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Root endpoint with HTML interface"""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return HealthResponse(status="healthy", version="1.0.0")

@app.post("/api/deploy")
async def deploy_app(request: BuildRequest, background_tasks: BackgroundTasks):
    """Handle initial app deployment request - IMMEDIATE 200 RESPONSE"""
    try:
        logger.info(f"📥 Received deployment request for task: {request.task}")
        
        # Verify secret
        if not verify_secret(request.email, request.secret):
            logger.warning(f"❌ Invalid secret for email: {request.email}")
            raise HTTPException(status_code=401, detail="Invalid secret")
        
        # Generate task ID
        task_id = f"{request.task}-{request.round}"
        
        # Immediately store task as processing
        task_store[task_id] = {
            "request": request.dict(),
            "status": "processing",
            "created_at": time.time(),
            "last_updated": time.time()
        }
        
        logger.info(f"🔧 Starting background processing for: {task_id}")
        
        # Process in background - this runs after the response is sent
        background_tasks.add_task(process_build_request, request, task_id)
        
        # IMMEDIATE 200 RESPONSE - don't wait for background processing
        return JSONResponse(
            status_code=200,
            content={
                "status": "accepted", 
                "task_id": task_id,
                "message": "Deployment request accepted and processing in background"
            }
        )
        
    except Exception as e:
        logger.error(f"🚨 Deployment error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/revise")
async def revise_app(request: RevisionRequest, background_tasks: BackgroundTasks):
    """Handle app revision request - IMMEDIATE 200 RESPONSE"""
    try:
        # Verify secret
        if not verify_secret(request.email, request.secret):
            raise HTTPException(status_code=401, detail="Invalid secret")
        
        # Check if round 1 exists
        round1_task_id = f"{request.task}-1"
        if round1_task_id not in task_store:
            raise HTTPException(status_code=404, detail="Original task not found")
        
        # Generate task ID
        task_id = f"{request.task}-{request.round}"
        
        # Immediately store task as processing
        task_store[task_id] = {
            "request": request.dict(),
            "status": "processing",
            "created_at": time.time(),
            "last_updated": time.time()
        }
        
        logger.info(f"🔧 Starting background processing for revision: {task_id}")
        
        # Process in background
        background_tasks.add_task(process_revision_request, request, task_id)
        
        # IMMEDIATE 200 RESPONSE
        return JSONResponse(
            status_code=200,
            content={
                "status": "accepted", 
                "task_id": task_id,
                "message": "Revision request accepted and processing in background"
            }
        )
        
    except Exception as e:
        logger.error(f"Revision error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

async def process_build_request(request: BuildRequest, task_id: str):
    """Background process for build request - completes full workflow"""
    try:
        logger.info(f"🛠️ Starting background processing for task: {task_id}")
        
        # Step 1: Generate code using AIPipe
        logger.info(f"🤖 Generating code for task: {request.task}")
        generated_code = await llm_client.generate_app_code(
            brief=request.brief,
            checks=request.checks,
            attachments=save_attachments(request.attachments)
        )
        
        logger.info(f"📁 Code generated successfully: {list(generated_code.keys())}")
        
        # Step 2: Create GitHub repository
        repo_name = f"{request.task}-{uuid.uuid4().hex[:8]}"
        logger.info(f"🐙 Creating GitHub repository: {repo_name}")
        
        repo_url, pages_url = await github_client.create_repository(
            name=repo_name,
            code=generated_code,
            description=f"Generated app for: {request.brief[:100]}..."
        )
        
        logger.info(f"✅ Repository created: {repo_url}")
        logger.info(f"🌐 Pages URL: {pages_url}")
        
        # Step 3: Get commit SHA
        commit_sha = await github_client.get_latest_commit(repo_name)
        logger.info(f"🔑 Commit SHA: {commit_sha}")
        
        # Step 4: Prepare evaluation response
        eval_response = EvaluationResponse(
            email=request.email,
            task=request.task,
            round=request.round,
            nonce=request.nonce,
            repo_url=repo_url,
            commit_sha=commit_sha,
            pages_url=pages_url
        )
        
        # Step 5: Send POST to evaluation_url (this is the final step)
        logger.info(f"📤 Sending evaluation POST to: {request.evaluation_url}")
        success = await evaluation_client.submit_evaluation(
            eval_response, request.evaluation_url
        )
        
        if success:
            task_store[task_id]["status"] = "completed"
            task_store[task_id]["last_updated"] = time.time()
            task_store[task_id]["repo_url"] = repo_url
            task_store[task_id]["pages_url"] = pages_url
            task_store[task_id]["commit_sha"] = commit_sha
            
            logger.info(f"✅ Successfully completed task: {task_id}")
            logger.info(f"📬 Evaluation POST sent successfully to: {request.evaluation_url}")
        else:
            task_store[task_id]["status"] = "evaluation_failed"
            task_store[task_id]["last_updated"] = time.time()
            logger.error(f"❌ Failed to send evaluation POST for task: {task_id}")
            
    except Exception as e:
        task_store[task_id]["status"] = "failed"
        task_store[task_id]["last_updated"] = time.time()
        task_store[task_id]["error"] = str(e)
        logger.error(f"💥 Background process failed for {task_id}: {str(e)}")

async def process_revision_request(request: RevisionRequest, task_id: str):
    """Background process for revision request - completes full workflow"""
    try:
        logger.info(f"🛠️ Starting background processing for revision: {task_id}")
        
        # Get original repo info from round 1
        round1_task_id = f"{request.task}-1"
        if round1_task_id not in task_store:
            raise Exception("Original task not found")
        
        original_repo_url = task_store[round1_task_id].get("repo_url", "")
        if not original_repo_url:
            raise Exception("Original repository URL not found")
        
        # Extract repo name from URL
        repo_name = original_repo_url.split("/")[-1]
        
        # Step 1: Generate updated code using AIPipe
        logger.info(f"🤖 Generating revision code for task: {request.task}")
        updated_code = await llm_client.generate_app_code(
            brief=request.brief,
            checks=request.checks,
            attachments=save_attachments(request.attachments),
            existing_repo=repo_name
        )
        
        logger.info(f"📁 Revision code generated: {list(updated_code.keys())}")
        
        # Step 2: Update GitHub repository
        repo_url, pages_url = await github_client.update_repository(
            name=repo_name,
            code=updated_code
        )
        
        logger.info(f"✅ Repository updated: {repo_url}")
        
        # Step 3: Get latest commit SHA
        commit_sha = await github_client.get_latest_commit(repo_name)
        logger.info(f"🔑 New commit SHA: {commit_sha}")
        
        # Step 4: Prepare evaluation response
        eval_response = EvaluationResponse(
            email=request.email,
            task=request.task,
            round=request.round,
            nonce=request.nonce,
            repo_url=repo_url,
            commit_sha=commit_sha,
            pages_url=pages_url
        )
        
        # Step 5: Send POST to evaluation_url (final step)
        logger.info(f"📤 Sending evaluation POST to: {request.evaluation_url}")
        success = await evaluation_client.submit_evaluation(
            eval_response, request.evaluation_url
        )
        
        if success:
            task_store[task_id]["status"] = "completed"
            task_store[task_id]["last_updated"] = time.time()
            task_store[task_id]["repo_url"] = repo_url
            task_store[task_id]["pages_url"] = pages_url
            task_store[task_id]["commit_sha"] = commit_sha
            
            logger.info(f"✅ Successfully completed revision: {task_id}")
            logger.info(f"📬 Evaluation POST sent successfully to: {request.evaluation_url}")
        else:
            task_store[task_id]["status"] = "evaluation_failed"
            task_store[task_id]["last_updated"] = time.time()
            logger.error(f"❌ Failed to send evaluation POST for revision: {task_id}")
            
    except Exception as e:
        task_store[task_id]["status"] = "failed"
        task_store[task_id]["last_updated"] = time.time()
        task_store[task_id]["error"] = str(e)
        logger.error(f"💥 Background revision process failed for {task_id}: {str(e)}")

@app.get("/api/status/{task_id}")
async def get_task_status(task_id: str):
    """Get status of a task"""
    if task_id not in task_store:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task_data = task_store[task_id]
    response_data = {
        "task_id": task_id,
        "status": task_data["status"],
        "created_at": task_data["created_at"],
        "last_updated": task_data["last_updated"]
    }
    
    # Add additional data if available
    if task_data["status"] == "completed":
        response_data.update({
            "repo_url": task_data.get("repo_url"),
            "pages_url": task_data.get("pages_url"),
            "commit_sha": task_data.get("commit_sha")
        })
    elif task_data["status"] == "failed":
        response_data["error"] = task_data.get("error", "Unknown error")
    
    return response_data

@app.get("/api/tasks")
async def list_tasks():
    """List all tasks"""
    return {
        "total_tasks": len(task_store),
        "tasks": {
            task_id: {
                "status": data["status"],
                "created_at": data["created_at"],
                "last_updated": data["last_updated"]
            }
            for task_id, data in task_store.items()
        }
    }