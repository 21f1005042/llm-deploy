import os
import json
import logging
from typing import List, Dict, Any, Optional
import requests

logger = logging.getLogger(__name__)

class LLMClient:
    def __init__(self):
        self.api_key = os.environ.get('AIPIPE_KEY')
        self.api_url = "https://aipipe.org/openrouter/v1/chat/completions"
        
        if not self.api_key:
            logger.error("❌ AIPIPE_API_KEY environment variable is required")
            raise ValueError("AIPIPE_API_KEY environment variable is required")
        
        self.model = "openai/gpt-4o-mini"
        logger.info(f"🤖 AIPipe LLM Client initialized with model: {self.model}")
    
    async def generate_app_code(self, brief: str, checks: List[str], 
                              attachments: List[str] = None,
                              existing_repo: str = None) -> Dict[str, str]:
        """Generate application code using AIPipe with OpenRouter"""
        
        prompt = self._build_prompt(brief, checks, attachments, existing_repo)
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/llm-code-deployment",
                "X-Title": "LLM Code Deployment"
            }
            
            payload = {
                "model": self.model,
                "messages": [
                    {
                        "role": "system",
                        "content": """You are an expert web developer. Generate complete, working web applications based on user requirements. 
                        Return ONLY valid JSON format with exactly these 5 files: README.md, index.html, style.css, script.js, LICENSE.
                        Ensure the code is production-ready, well-documented, and follows best practices."""
                    },
                    {
                        "role": "user", 
                        "content": prompt
                    }
                ],
                "max_tokens": 4000,
                "temperature": 0.7,
                "stream": False
            }
            
            logger.info("🤖 Sending request to AIPipe OpenRouter API...")
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=60
            )
            
            logger.info(f"🤖 AIPipe API Response status: {response.status_code}")
            
            if response.status_code == 200:
                result = response.json()
                logger.info("✅ Received successful response from AIPipe API")
                
                if 'choices' in result and len(result['choices']) > 0:
                    generated_text = result['choices'][0]['message']['content']
                    logger.info(f"🤖 Generated text length: {len(generated_text)} characters")
                    
                    # Parse generated code
                    code_files = self._parse_generated_code(generated_text)
                    return code_files
                else:
                    logger.error("❌ Unexpected API response format - no choices in response")
                    raise Exception("AIPipe API returned unexpected response format")
                    
            elif response.status_code == 401:
                logger.error("❌ AIPipe authentication failed")
                raise Exception("AIPipe authentication failed - check AIPIPE_API_KEY")
                
            elif response.status_code == 429:
                logger.error("❌ AIPipe rate limit exceeded")
                raise Exception("AIPipe rate limit exceeded - try again later")
                
            else:
                logger.error(f"❌ AIPipe API returned {response.status_code}")
                raise Exception(f"AIPipe API error: {response.status_code} - {response.text}")
                
        except requests.exceptions.Timeout:
            logger.error("❌ AIPipe API timeout")
            raise Exception("AIPipe API request timed out")
            
        except Exception as e:
            logger.error(f"❌ AIPipe generation failed: {str(e)}")
            raise
    
    def _build_prompt(self, brief: str, checks: List[str], 
                     attachments: List[str] = None,
                     existing_repo: str = None) -> str:
        """Build prompt for code generation"""
        
        context = "NEW APPLICATION"
        if existing_repo:
            context = f"UPDATE EXISTING APPLICATION: {existing_repo}"
        
        prompt = f"""Create a complete, functional web application based on these requirements:

APPLICATION BRIEF: {brief}

REQUIREMENTS:
{chr(10).join(f"- {check}" for check in checks)}

CONTEXT: {context}

Generate the following files as a valid JSON object. Return ONLY the JSON, no additional text or markdown:

{{
  "README.md": "Complete README with setup instructions, description, and usage guide",
  "index.html": "Main HTML file with proper structure, meta tags, and semantic HTML",
  "style.css": "CSS file with modern styling, responsive design, and good UX",
  "script.js": "JavaScript file with clean, working functionality",
  "LICENSE": "Full MIT License text"
}}

CRITICAL REQUIREMENTS:
- Return ONLY valid JSON, no other text
- All code must be complete and runnable
- Use modern web standards
- Ensure responsive design
- Include proper error handling
- Follow best practices
- Make it visually appealing

Return valid JSON only:"""
        
        return prompt
    
    def _parse_generated_code(self, generated_text: str) -> Dict[str, str]:
        """Parse generated text into code files"""
        try:
            # Clean the response - remove any markdown code blocks
            logger.info(generated_text)
            cleaned_text = generated_text.strip()
            if '```json' in cleaned_text:
                cleaned_text = cleaned_text.split('```json')[1].split('```')[0].strip()
            elif '```' in cleaned_text:
                cleaned_text = cleaned_text.split('```')[1].split('```')[0].strip()
            
            # Parse JSON
            code_files = json.loads(cleaned_text)
            logger.info("✅ Successfully parsed generated code from AIPipe")
            logger.info(f"📁 Generated files: {list(code_files.keys())}")
            
            return code_files
            
        except Exception as e:
            logger.error(f"❌ Could not parse generated JSON from AIPipe: {e}")
            raise Exception(f"Failed to parse AIPipe response: {str(e)}")