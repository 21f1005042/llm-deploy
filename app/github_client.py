import os
import logging
from github import Github, GithubException
from typing import Tuple
import asyncio
import requests
import time

logger = logging.getLogger(__name__)

class GitHubClient:
    def __init__(self):
        self.token = os.environ.get('GITHUB_PAT')
        if not self.token:
            logger.error("❌ GITHUB_TOKEN environment variable is required")
            raise ValueError("GITHUB_TOKEN environment variable is required")
        
        try:
            self.github = Github(self.token)
            self.user = self.github.get_user()
            logger.info(f"✅ GitHub client initialized for: {self.user.login}")
        except GithubException as e:
            logger.error(f"❌ GitHub authentication failed: {e}")
            raise
    
    async def create_repository(self, name: str, code: dict, description: str = "") -> Tuple[str, str]:
        """Create repository with GitHub Pages setup"""
        try:
            logger.info(f"🐙 Creating repository: {name}")
            
            # Create the repository
            repo = self.user.create_repo(
                name=name,
                description=description[:300],
                auto_init=False,
                private=False
            )
            
            logger.info(f"✅ Repository created: {repo.html_url}")
            
            # Add all files
            for filename, content in code.items():
                repo.create_file(filename, f"Add {filename}", content, branch="main")
                logger.info(f"📄 Added: {filename}")
            
            # Enable GitHub Pages using direct API
            pages_url = await self._enable_github_pages(repo, name)
            
            logger.info(f"🌐 Pages URL: {pages_url}")
            
            return repo.html_url, pages_url
            
        except GithubException as e:
            logger.error(f"❌ GitHub error: {e}")
            raise Exception(f"Failed to create repository: {str(e)}")
    
    async def _enable_github_pages(self, repo, repo_name: str) -> str:
        """Enable GitHub Pages using direct GitHub API"""
        pages_url = f"https://{self.user.login}.github.io/{repo_name}"
        
        try:
            logger.info("🌐 Enabling GitHub Pages via API...")
            
            # GitHub API endpoint for Pages
            url = f"https://api.github.com/repos/{self.user.login}/{repo_name}/pages"
            
            payload = {
                "source": {
                    "branch": "main",
                    "path": "/"
                }
            }
            
            headers = {
                "Authorization": f"token {self.token}",
                "Accept": "application/vnd.github.v3+json",
                "Content-Type": "application/json"
            }
            
            # Make the API request to enable Pages
            response = requests.post(url, json=payload, headers=headers)
            
            if response.status_code == 201:
                logger.info("✅ GitHub Pages enabled successfully via API!")
            elif response.status_code == 409:
                logger.info("ℹ️  GitHub Pages already enabled")
            else:
                logger.warning(f"⚠️  GitHub Pages API returned {response.status_code}")
            
            return pages_url
            
        except Exception as e:
            logger.warning(f"⚠️  GitHub Pages setup note: {str(e)}")
            return pages_url
    
    async def update_repository(self, name: str, code: dict) -> Tuple[str, str]:
        """Update repository files"""
        try:
            repo = self.github.get_repo(f"{self.user.login}/{name}")
            
            for filename, content in code.items():
                try:
                    # Update existing file
                    existing_file = repo.get_contents(filename, ref="main")
                    repo.update_file(filename, f"Update {filename}", content, existing_file.sha, branch="main")
                    logger.info(f"📄 Updated: {filename}")
                except:
                    # Create new file
                    repo.create_file(filename, f"Add {filename}", content, branch="main")
                    logger.info(f"📄 Created: {filename}")
            
            return repo.html_url, f"https://{self.user.login}.github.io/{name}"
            
        except GithubException as e:
            logger.error(f"❌ Update error: {e}")
            raise
    
    async def get_latest_commit(self, repo_name: str) -> str:
        """Get latest commit SHA"""
        try:
            repo = self.github.get_repo(f"{self.user.login}/{repo_name}")
            branch = repo.get_branch("main")
            return branch.commit.sha[:8]
        except:
            return "unknown"