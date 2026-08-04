from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class Category(str, Enum):
    POLITICS = "politics"
    BUSINESS = "business"
    SPORTS = "sports"
    TECHNOLOGY = "technology"
    ENTERTAINMENT = "entertainment"
    WORLD = "world"
    OTHER = "other"


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class ScrapeRequest(BaseModel):
    url: str = Field(..., description="URL to scrape articles from")


class ArticleData(BaseModel):
    title: str
    article_text: str
    published_date: Optional[str] = None
    author: Optional[str] = None
    source_url: str


class AIProcessedData(BaseModel):
    cleaned_title: str
    summary: str
    category: Category
    tags: List[str]
    sentiment: Sentiment


class ArticleResponse(BaseModel):
    id: str
    source_url: str
    scraped_at: datetime
    raw_title: str
    raw_text: str
    cleaned_title: Optional[str] = None
    summary: Optional[str] = None
    category: Optional[str] = None
    tags: Optional[List[str]] = None
    sentiment: Optional[str] = None
    published_date: Optional[str] = None


class ScrapeTriggerResponse(BaseModel):
    new_articles_saved: int
    message: str


class StatsResponse(BaseModel):
    total_articles: int
    articles_today: int
    category_breakdown: dict
    sentiment_breakdown: dict
