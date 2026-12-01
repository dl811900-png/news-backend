import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from app.scraper import NewsScraper
from app.ai_processor import ai_processor
from app.db import mongodb

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Configuration list of URLs to scrape
# Edit this list to add/remove news sources
SCRAPE_URLS = [
    "https://timesofindia.indiatimes.com/india",
    "https://timesofindia.indiatimes.com/business",
    "https://timesofindia.indiatimes.com/technology",
    "https://timesofindia.indiatimes.com/sports",
    "https://indianexpress.com/section/india/",
]


def scheduled_scrape_job():
    """Scheduled job to scrape articles from configured URLs"""
    logger.info("Starting scheduled scrape job")
    
    scraper = NewsScraper()
    total_new_articles = 0
    
    for url in SCRAPE_URLS:
        logger.info(f"Scraping URL: {url}")
        
        try:
            # Scrape articles
            articles = scraper.scrape_articles(url)
            logger.info(f"Found {len(articles)} articles from {url}")
            
            # Process each article
            for article in articles:
                article_text = article.get("article_text")
                article_title = article.get("title", "")
                
                # NLP processing
                if article_text:
                    processed_data = ai_processor.process_article(article_text, article_title)
                    
                    if processed_data:
                        # Merge raw article data with NLP processed data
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
                        # Save without NLP processing
                        article.update({
                            "raw_title": article.get("title"),
                            "raw_text": article.get("article_text"),
                        })
                else:
                    # Save without NLP processing
                    article.update({
                        "raw_title": article.get("title"),
                        "raw_text": article.get("article_text"),
                    })
                
                # Save to MongoDB
                is_new = mongodb.upsert_article(article)
                if is_new:
                    total_new_articles += 1
                    
        except Exception as e:
            logger.error(f"Error scraping {url}: {e}")
    
    logger.info(f"Scheduled scrape job completed. New articles saved: {total_new_articles}")


def start_scheduler():
    """Start the APScheduler for scheduled scraping"""
    scheduler = BackgroundScheduler()
    
    # Schedule the scrape job to run every 1 hour
    scheduler.add_job(
        func=scheduled_scrape_job,
        trigger=IntervalTrigger(hours=1),
        id="news_scraper_job",
        name="Scrape news articles every hour",
        replace_existing=True
    )
    
    scheduler.start()
    logger.info("Scheduler started - news scraping will run every hour")
    
    return scheduler


def stop_scheduler(scheduler):
    """Stop the scheduler"""
    if scheduler:
        scheduler.shutdown()
        logger.info("Scheduler stopped")
