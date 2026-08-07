import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from app.models import (
    ScrapeRequest,
    ArticleResponse,
    ScrapeTriggerResponse,
    StatsResponse,
)
from app.scraper import NewsScraper
from app.ai_processor import ai_processor
from app.db import mongodb
from app.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global scheduler
    logger.info("Starting up application")
    
    # Connect to MongoDB
    if not mongodb.connect():
        logger.error("Failed to connect to MongoDB")
    
    # Start scheduler
    scheduler = start_scheduler()
    
    yield
    
    # Shutdown
    logger.info("Shutting down application")
    if scheduler:
        stop_scheduler(scheduler)
    mongodb.disconnect()


app = FastAPI(
    title="News Scraping API",
    description="API for scraping news articles with local NLP preprocessing",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/scrape/trigger", response_model=ScrapeTriggerResponse)
async def trigger_scrape(request: ScrapeRequest):
    """
    Trigger scraping of articles from a URL.
    Scrapes articles, processes them with NLP, and saves to MongoDB.
    """
    try:
        logger.info(f"Triggering scrape for URL: {request.url}")
        
        scraper = NewsScraper()
        articles = scraper.scrape_articles(request.url)
        
        if not articles:
            return ScrapeTriggerResponse(
                new_articles_saved=0,
                message="No articles found or scraping failed"
            )
        
        logger.info(f"Scraped {len(articles)} articles")
        
        new_articles_count = 0
        
        for article in articles:
            article_text = article.get("article_text")
            article_title = article.get("title", "")
            
            # NLP processing
            if article_text:
                processed_data = ai_processor.process_article(article_text, article_title)
                
                if processed_data:
                    article.update({
                        "raw_title": article.get("title"),
                        "raw_text": article.get("article_text"),
                        "cleaned_title": processed_data.cleaned_title,
                        "summary": processed_data.summary,
                        "category": processed_data.category.value,
                        "tags": processed_data.tags,
                        "sentiment": processed_data.sentiment.value,
                    })
                else:
                    article.update({
                        "raw_title": article.get("title"),
                        "raw_text": article.get("article_text"),
                    })
            else:
                article.update({
                    "raw_title": article.get("title"),
                    "raw_text": article.get("article_text"),
                })
            
            # Save to MongoDB
            is_new = mongodb.upsert_article(article)
            if is_new:
                new_articles_count += 1
        
        logger.info(f"Scrape completed. New articles saved: {new_articles_count}")
        
        return ScrapeTriggerResponse(
            new_articles_saved=new_articles_count,
            message=f"Successfully scraped {len(articles)} articles, {new_articles_count} new"
        )
        
    except Exception as e:
        logger.error(f"Error in scrape trigger: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/articles", response_model=list[ArticleResponse])
async def get_articles(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(10, ge=1, le=100, description="Number of articles per page"),
    category: str = Query(None, description="Filter by category")
):
    """
    Get paginated list of articles.
    Optionally filter by category.
    """
    try:
        articles, total = mongodb.get_articles(page=page, limit=limit, category=category)
        
        logger.info(f"Retrieved {len(articles)} articles (page {page}, limit {limit})")
        
        return articles
        
    except Exception as e:
        logger.error(f"Error fetching articles: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/articles/{article_id}", response_model=ArticleResponse)
async def get_article(article_id: str):
    """
    Get a single article by MongoDB _id.
    """
    try:
        article = mongodb.get_article_by_id(article_id)
        
        if not article:
            raise HTTPException(status_code=404, detail="Article not found")
        
        logger.info(f"Retrieved article: {article_id}")
        
        return article
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching article: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """
    Get statistics about articles in the database.
    Returns total count, today's count, category breakdown, and sentiment breakdown.
    """
    try:
        stats = mongodb.get_stats()
        
        logger.info("Retrieved statistics")
        
        return StatsResponse(**stats)
        
    except Exception as e:
        logger.error(f"Error fetching stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "News Scraping API",
        "version": "1.0.0",
        "endpoints": {
            "POST /scrape/trigger": "Trigger scraping from a URL",
            "GET /articles": "Get paginated list of articles",
            "GET /articles/{id}": "Get single article by ID",
            "GET /stats": "Get article statistics"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
