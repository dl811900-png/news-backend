# News Scraping API

A FastAPI backend for news article scraping with local NLP preprocessing pipeline using spaCy and NLTK.

## Features

- **Web Scraping**: Scrape articles from news sites using requests + BeautifulSoup4 with Playwright fallback for JS-heavy sites
- **Local NLP Processing**: Automatically analyze articles with spaCy + NLTK for title cleaning, summarization, categorization, tagging, and sentiment analysis (no external API calls)
- **MongoDB Storage**: Store articles with duplicate prevention using source_url as unique key
- **Scheduled Scraping**: APScheduler runs scraping jobs every hour on configured URLs
- **REST API**: Full REST API with endpoints for triggering scrapes, retrieving articles, and viewing statistics

## Project Structure

```
.
├── app/
│   ├── __init__.py
│   ├── main.py           # FastAPI app entrypoint
│   ├── scraper.py        # Scraping logic
│   ├── ai_processor.py   # Local NLP preprocessing with spaCy + NLTK
│   ├── db.py             # MongoDB connection
│   ├── models.py         # Pydantic models
│   └── scheduler.py      # Scheduled scraping jobs
├── requirements.txt      # Python dependencies
├── .env.example         # Environment variables template
└── README.md            # This file
```

## Prerequisites

- Python 3.8+
- MongoDB (local or remote instance)

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Install NLP Models and Data

After installing dependencies, download the required spaCy model and NLTK data:

```bash
python -m spacy download en_core_web_sm
python -c "import nltk; nltk.download('vader_lexicon')"
```

### 3. Install Playwright Browsers

```bash
playwright install chromium
```

### 4. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Edit `.env` with your actual values:
```
MONGODB_URI=mongodb://localhost:27017
```

### 5. Start MongoDB

If using local MongoDB:
```bash
# On Windows (assuming MongoDB is installed as a service)
net start MongoDB

# Or if using MongoDB Atlas, just update MONGODB_URI in .env
```

### 6. Configure Scheduled Scraping URLs

Edit `app/scheduler.py` and add your desired news URLs to the `SCRAPE_URLS` list:

```python
SCRAPE_URLS = [
    "https://example-news-site.com",
    "https://another-news-source.com/news",
]
```

## Running the Application

### Start with Uvicorn

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

### Access API Documentation

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## API Endpoints

### POST /scrape/trigger
Trigger manual scraping from a URL.

**Request Body:**
```json
{
  "url": "https://example-news-site.com/article"
}
```

**Response:**
```json
{
  "new_articles_saved": 5,
  "message": "Successfully scraped 5 articles, 5 new"
}
```

### GET /articles
Get paginated list of articles with optional category filter.

**Query Parameters:**
- `page` (default: 1) - Page number
- `limit` (default: 10, max: 100) - Articles per page
- `category` (optional) - Filter by category (politics, business, sports, technology, entertainment, world, other)

**Example:**
```
GET /articles?page=1&limit=20&category=technology
```

### GET /articles/{id}
Get a single article by MongoDB _id.

**Example:**
```
GET /articles/507f1f77bcf86cd799439011
```

### GET /stats
Get statistics about articles in the database.

**Response:**
```json
{
  "total_articles": 150,
  "articles_today": 25,
  "category_breakdown": {
    "technology": 50,
    "business": 30,
    "politics": 40,
    "sports": 30
  },
  "sentiment_breakdown": {
    "positive": 60,
    "negative": 40,
    "neutral": 50
  }
}
```

## NLP Processing Details

The local NLP pipeline (spaCy + NLTK) processes each article:

- **cleaned_title**: Whitespace and special character cleanup from the original title
- **summary**: First 2-3 meaningful sentences extracted using spaCy sentence splitting
- **category**: Keyword-based classification (politics, business, sports, technology, entertainment, world, other)
- **tags**: Up to 5 named entities extracted using spaCy NER (PERSON, ORG, GPE, LOC)
- **sentiment**: VADER sentiment analysis (positive/negative/neutral based on compound score)

## MongoDB Schema

Articles are stored in the `news_db.articles` collection with the following fields:

- `source_url` (unique index) - Original article URL
- `scraped_at` - Timestamp when article was scraped
- `raw_title` - Original title from the article
- `raw_text` - Full article text
- `cleaned_title` - NLP-processed title
- `summary` - NLP-generated summary
- `category` - NLP-categorized topic
- `tags` - NLP-extracted named entities
- `sentiment` - NLP-analyzed sentiment
- `published_date` - Original publication date (if available)

## Scheduler Configuration

The scheduler runs every hour (configurable in `app/scheduler.py`). To change the interval:

```python
# In scheduler.py, modify the IntervalTrigger
scheduler.add_job(
    func=scheduled_scrape_job,
    trigger=IntervalTrigger(hours=1),  # Change to minutes=30 for 30-minute intervals
    # ...
)
```

## Error Handling

The API includes comprehensive error handling:

- Retry logic (3 retries) for failed HTTP requests
- 2-second delay between requests to avoid rate limiting
- Graceful fallback from requests to Playwright for JS-heavy sites
- Proper HTTP error responses with descriptive messages
- Logging for debugging and monitoring

## Logging

Logs are output to console with INFO level. To change logging level, modify the logging configuration in each module:

```python
logging.basicConfig(level=logging.DEBUG)  # For more verbose logging
```

## Troubleshooting

### MongoDB Connection Issues
- Ensure MongoDB is running
- Check MONGODB_URI in .env file
- Verify network connectivity if using remote MongoDB

### NLP Processing Issues
- Ensure spaCy model is installed: `python -m spacy download en_core_web_sm`
- Verify NLTK data is downloaded: `python -c "import nltk; nltk.download('vader_lexicon')`
- Check logs for specific NLP initialization errors

### Scraping Issues
- Some sites may block scraping - consider using proxies
- Playwright may need additional browser installation
- Check site selectors in scraper.py for specific sites

## Development Notes

- The scraper uses common HTML selectors that work with many news sites
- For specific sites, you may need to customize selectors in `app/scraper.py`
- NLP processing uses local spaCy and NLTK libraries - no external API costs
- Consider rate limits when scheduling frequent scraping jobs
- Category classification is keyword-based - you can extend keywords in `app/ai_processor.py`
