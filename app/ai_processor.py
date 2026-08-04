import os
import json
import logging
from typing import Optional, Dict
from anthropic import Anthropic
from app.models import AIProcessedData, Category, Sentiment

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AIProcessor:
    def __init__(self):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            logger.warning("ANTHROPIC_API_KEY not found in environment variables")
        self.client = Anthropic(api_key=self.api_key) if self.api_key else None

    def _create_prompt(self, article_text: str) -> str:
        return f"""Analyze the following news article and return ONLY valid JSON with this exact structure:
{{
    "cleaned_title": "a concise, cleaned version of the article title",
    "summary": "a 2-3 sentence summary of the article",
    "category": "one of: politics, business, sports, technology, entertainment, world, other",
    "tags": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
    "sentiment": "one of: positive, negative, neutral"
}}

Article text:
{article_text}

Return ONLY the JSON, no additional text or explanation."""

    def process_article(self, article_text: str) -> Optional[AIProcessedData]:
        if not self.client:
            logger.error("Anthropic client not initialized")
            return None

        if not article_text or len(article_text) < 50:
            logger.error("Article text too short for processing")
            return None

        try:
            prompt = self._create_prompt(article_text)
            
            logger.info("Sending article to Claude API for processing")
            response = self.client.messages.create(
                model="claude-3-haiku-20240307",
                max_tokens=1000,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )
            
            # Extract the response text
            response_text = response.content[0].text
            logger.info(f"Received response from Claude: {response_text[:200]}...")
            
            # Parse JSON response
            try:
                # Try to extract JSON from the response (in case there's extra text)
                json_start = response_text.find("{")
                json_end = response_text.rfind("}") + 1
                
                if json_start != -1 and json_end > json_start:
                    json_str = response_text[json_start:json_end]
                    data = json.loads(json_str)
                else:
                    data = json.loads(response_text)
                
                # Validate and create AIProcessedData
                processed_data = AIProcessedData(
                    cleaned_title=data.get("cleaned_title", "")[:200],
                    summary=data.get("summary", "")[:500],
                    category=Category(data.get("category", "other")),
                    tags=data.get("tags", [])[:5],
                    sentiment=Sentiment(data.get("sentiment", "neutral"))
                )
                
                logger.info(f"Successfully processed article: {processed_data.cleaned_title[:50]}...")
                return processed_data
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                logger.error(f"Response text: {response_text}")
                return None
                
        except Exception as e:
            logger.error(f"Error processing article with Claude API: {e}")
            return None


# Global AI processor instance
ai_processor = AIProcessor()
