import re
import logging
import nltk
import spacy
from nltk.sentiment import SentimentIntensityAnalyzer
from typing import Optional
from app.models import AIProcessedData, Category, Sentiment

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Download NLTK data
try:
    nltk.download('vader_lexicon', quiet=True)
    nltk.download('punkt', quiet=True)
except Exception as e:
    logger.warning(f"Failed to download NLTK data: {e}")

# Initialize NLTK VADER
try:
    sia = SentimentIntensityAnalyzer()
except Exception as e:
    logger.error(f"Failed to initialize NLTK VADER: {e}")
    sia = None

# Initialize spaCy model
try:
    nlp = spacy.load("en_core_web_sm")
except OSError:
    logger.warning("spaCy model 'en_core_web_sm' not found. Run: python -m spacy download en_core_web_sm")
    nlp = None


class AIProcessor:
    def __init__(self):
        """Initialize local NLP processor - no API keys needed"""
        self.sia = sia
        self.nlp = nlp
        
        # Category keywords for classification
        self.category_keywords = {
            Category.POLITICS: ["election", "government", "minister", "parliament", "policy", "vote", "political", "congress", "senate", "president", "law"],
            Category.BUSINESS: ["market", "economy", "stock", "company", "trade", "finance", "rupee", "dollar", "business", "investment", "bank", "profit"],
            Category.SPORTS: ["cricket", "football", "match", "tournament", "player", "championship", "game", "sport", "team", "score", "win", "league"],
            Category.TECHNOLOGY: ["AI", "software", "app", "tech", "digital", "internet", "startup", "computer", "data", "robot", "innovation", "cyber"],
            Category.ENTERTAINMENT: ["movie", "actor", "film", "music", "celebrity", "show", "entertainment", "concert", "theater", "album", "song", "star"],
            Category.WORLD: ["international", "country", "foreign", "global", "diplomat", "world", "nation", "border", "war", "peace", "united"],
        }

    def _clean_title(self, title: str) -> str:
        """Clean whitespace and extra characters from title"""
        if not title:
            return ""
        # Remove extra whitespace and special characters
        cleaned = re.sub(r'\s+', ' ', title.strip())
        cleaned = re.sub(r'[^\w\s\-.,;:!?\'"()]', '', cleaned)
        return cleaned[:200]  # Limit length

    def _analyze_sentiment(self, text: str) -> Sentiment:
        """Analyze sentiment using NLTK VADER"""
        if not self.sia or not text:
            return Sentiment.NEUTRAL
        
        try:
            scores = self.sia.polarity_scores(text)
            compound = scores['compound']
            
            if compound > 0.05:
                return Sentiment.POSITIVE
            elif compound < -0.05:
                return Sentiment.NEGATIVE
            else:
                return Sentiment.NEUTRAL
        except Exception as e:
            logger.error(f"Error analyzing sentiment: {e}")
            return Sentiment.NEUTRAL

    def _classify_category(self, text: str) -> Category:
        """Classify category using whole-word keyword matching"""
        if not text:
            return Category.OTHER
        
        text_lower = text.lower()
        category_scores = {}
        
        for category, keywords in self.category_keywords.items():
            score = 0
            for keyword in keywords:
                # Whole words only (plural forms allowed), so "ai" does not match inside "said"
                score += len(re.findall(r"\b" + re.escape(keyword.lower()) + r"(?:s|es)?\b", text_lower))
            category_scores[category] = score
        
        # Find category with highest score
        if category_scores:
            best_category = max(category_scores, key=category_scores.get)
            if category_scores[best_category] > 0:
                return best_category
        
        return Category.OTHER

    def _generate_summary(self, text: str) -> str:
        """Generate summary using spaCy sentence splitting"""
        if not self.nlp or not text:
            return self._fallback_summary(text)
        
        try:
            doc = self.nlp(text[:5000])  # Limit text length for performance
            sentences = [sent.text.strip() for sent in doc.sents]
            
            # Take first 2-3 meaningful sentences (skip very short ones)
            meaningful_sentences = [s for s in sentences if len(s) > 20]
            summary_sentences = meaningful_sentences[:3]
            
            if summary_sentences:
                summary = " ".join(summary_sentences)
                return re.sub(r'\s+', ' ', summary).strip()[:500]
            
            return self._fallback_summary(text)
        except Exception as e:
            logger.error(f"Error generating summary with spaCy: {e}")
            return self._fallback_summary(text)

    def _fallback_summary(self, text: str) -> str:
        """Fallback summary without spaCy"""
        if not text:
            return ""
        # Simple sentence splitting
        sentences = re.split(r'[.!?]+', text)
        meaningful = [s.strip() for s in sentences if len(s.strip()) > 20]
        summary = " ".join(meaningful[:3])
        return re.sub(r'\s+', ' ', summary).strip()[:500]

    def _extract_tags(self, text: str) -> list:
        """Extract named entities using spaCy NER"""
        if not self.nlp or not text:
            return self._fallback_tags(text)
        
        try:
            doc = self.nlp(text[:3000])  # Limit text length
            # Extract PERSON, ORG, GPE (locations), and LOC entities
            entity_types = ["PERSON", "ORG", "GPE", "LOC"]
            entities = []
            
            for ent in doc.ents:
                if ent.label_ in entity_types:
                    entity_name = ent.text.strip()
                    if entity_name and len(entity_name) > 1:
                        entities.append(entity_name)
            
            # Return up to 5 unique entities
            unique_entities = list(dict.fromkeys(entities))  # Preserve order, remove duplicates
            return unique_entities[:5]
        except Exception as e:
            logger.error(f"Error extracting tags with spaCy: {e}")
            return self._fallback_tags(text)

    def _fallback_tags(self, text: str) -> list:
        """Fallback tag extraction without spaCy"""
        if not text:
            return []
        # Simple capitalization-based extraction
        words = re.findall(r'\b[A-Z][a-z]+\b', text)
        unique_words = list(dict.fromkeys(words))
        return unique_words[:5]

    def process_article(self, article_text: str, title: str = "") -> Optional[AIProcessedData]:
        """
        Process article using local NLP (spaCy + NLTK)
        
        Args:
            article_text: Raw article text
            title: Article title (optional, for cleaned_title)
            
        Returns:
            AIProcessedData with cleaned_title, summary, category, tags, sentiment
        """
        if not article_text or len(article_text) < 50:
            logger.error("Article text too short for processing")
            return None

        try:
            logger.info("Processing article with local NLP pipeline")
            
            # Clean title
            cleaned_title = self._clean_title(title) if title else self._clean_title(article_text[:100])
            
            # Generate summary
            summary = self._generate_summary(article_text)
            
            # Classify category
            category = self._classify_category(article_text)
            
            # Extract tags
            tags = self._extract_tags(article_text)
            
            # Analyze sentiment
            sentiment = self._analyze_sentiment(article_text)
            
            processed_data = AIProcessedData(
                cleaned_title=cleaned_title,
                summary=summary,
                category=category,
                tags=tags,
                sentiment=sentiment
            )
            
            logger.info(f"Successfully processed article: {cleaned_title[:50]}...")
            return processed_data
            
        except Exception as e:
            logger.error(f"Error processing article with local NLP: {e}")
            return None


# Global AI processor instance
ai_processor = AIProcessor()
