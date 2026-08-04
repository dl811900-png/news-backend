import os
import hashlib
from datetime import datetime
from typing import Optional, List
import logging
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, DuplicateKeyError
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MongoDB:
    def __init__(self):
        self.uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
        self.client = None
        self.db = None
        self.collection = None

    def connect(self):
        try:
            self.client = MongoClient(self.uri)
            self.db = self.client["news_db"]
            self.collection = self.db["articles"]
            
            # Create unique index on source_url
            self.collection.create_index([("source_url", 1)], unique=True)
            
            # Test connection
            self.client.admin.command('ping')
            logger.info("Successfully connected to MongoDB")
            return True
        except ConnectionFailure as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            return False

    def disconnect(self):
        if self.client:
            self.client.close()
            logger.info("Disconnected from MongoDB")

    def get_source_url_hash(self, url: str) -> str:
        return hashlib.md5(url.encode()).hexdigest()

    def upsert_article(self, article_data: dict) -> bool:
        try:
            source_url = article_data.get("source_url")
            if not source_url:
                logger.error("Article data missing source_url")
                return False

            article_data["scraped_at"] = datetime.utcnow()
            
            result = self.collection.update_one(
                {"source_url": source_url},
                {"$set": article_data},
                upsert=True
            )
            
            if result.upserted_id:
                logger.info(f"New article inserted: {source_url}")
                return True
            else:
                logger.info(f"Article updated: {source_url}")
                return False
        except DuplicateKeyError:
            logger.warning(f"Duplicate article skipped: {source_url}")
            return False
        except Exception as e:
            logger.error(f"Error upserting article: {e}")
            return False

    def get_articles(
        self,
        page: int = 1,
        limit: int = 10,
        category: Optional[str] = None
    ) -> tuple[List[dict], int]:
        try:
            query = {}
            if category:
                query["category"] = category

            skip = (page - 1) * limit
            total = self.collection.count_documents(query)
            
            articles = list(
                self.collection.find(query)
                .sort("scraped_at", -1)
                .skip(skip)
                .limit(limit)
            )
            
            # Convert ObjectId to string for JSON serialization
            for article in articles:
                if "_id" in article:
                    article["id"] = str(article["_id"])
                    del article["_id"]
            
            return articles, total
        except Exception as e:
            logger.error(f"Error fetching articles: {e}")
            return [], 0

    def get_article_by_id(self, article_id: str) -> Optional[dict]:
        try:
            from bson import ObjectId
            article = self.collection.find_one({"_id": ObjectId(article_id)})
            
            if article:
                article["id"] = str(article["_id"])
                del article["_id"]
                return article
            return None
        except Exception as e:
            logger.error(f"Error fetching article by id: {e}")
            return None

    def get_stats(self) -> dict:
        try:
            total_articles = self.collection.count_documents({})
            
            # Articles today
            today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
            articles_today = self.collection.count_documents({
                "scraped_at": {"$gte": today}
            })
            
            # Category breakdown
            category_pipeline = [
                {"$group": {"_id": "$category", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}
            ]
            category_results = list(self.collection.aggregate(category_pipeline))
            category_breakdown = {
                item["_id"] if item["_id"] else "uncategorized": item["count"]
                for item in category_results
            }
            
            # Sentiment breakdown
            sentiment_pipeline = [
                {"$group": {"_id": "$sentiment", "count": {"$sum": 1}}},
                {"$sort": {"count": -1}}
            ]
            sentiment_results = list(self.collection.aggregate(sentiment_pipeline))
            sentiment_breakdown = {
                item["_id"] if item["_id"] else "unanalyzed": item["count"]
                for item in sentiment_results
            }
            
            return {
                "total_articles": total_articles,
                "articles_today": articles_today,
                "category_breakdown": category_breakdown,
                "sentiment_breakdown": sentiment_breakdown
            }
        except Exception as e:
            logger.error(f"Error fetching stats: {e}")
            return {
                "total_articles": 0,
                "articles_today": 0,
                "category_breakdown": {},
                "sentiment_breakdown": {}
            }


# Global MongoDB instance
mongodb = MongoDB()
