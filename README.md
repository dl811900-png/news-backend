# News Scraping API

A FastAPI backend for news article scraping with AI preprocessing pipeline using Claude API and MongoDB storage.

## Features

- **Web Scraping**: Scrape articles from news sites using requests + BeautifulSoup4 with Playwright fallback for JS-heavy sites
- **AI Processing**: Automatically analyze articles with Claude API for title cleaning, summarization, categorization, tagging, and sentiment analysis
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
│   ├── ai_processor.py   # AI preprocessing with Claude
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
- Anthropic API key (for Claude AI processing)

## Setup Instructions

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Install Playwright Browsers

```bash
playwright install chromium
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Edit `.env` with your actual values:
```
MONGODB_URI=mongodb://localhost:27017
ANTHROPIC_API_KEY=your_actual_anthropic_api_key_here
```

### 4. Start MongoDB

If using local MongoDB:
```bash
# On Windows (assuming MongoDB is installed as a service)
net start MongoDB

# Or if using MongoDB Atlas, just update MONGODB_URI in .env
```

### 5. Configure Scheduled Scraping URLs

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

## AI Processing Details

The Claude API processes each article and returns:

- **cleaned_title**: Concise, cleaned version of the article title
- **summary**: 2-3 sentence summary of the article
- **category**: One of: politics, business, sports, technology, entertainment, world, other
- **tags**: Array of 3-5 relevant keywords
- **sentiment**: positive, negative, or neutral

## MongoDB Schema

Articles are stored in the `news_db.articles` collection with the following fields:

- `source_url` (unique index) - Original article URL
- `scraped_at` - Timestamp when article was scraped
- `raw_title` - Original title from the article
- `raw_text` - Full article text
- `cleaned_title` - AI-processed title
- `summary` - AI-generated summary
- `category` - AI-categorized topic
- `tags` - AI-generated keyword tags
- `sentiment` - AI-analyzed sentiment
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

### Claude API Issues
- Verify ANTHROPIC_API_KEY is set correctly
- Check your API key has credits available
- Review Anthropic API status page

### Scraping Issues
- Some sites may block scraping - consider using proxies
- Playwright may need additional browser installation
- Check site selectors in scraper.py for specific sites

## Development Notes

- The scraper uses common HTML selectors that work with many news sites
- For specific sites, you may need to customize selectors in `app/scraper.py`
- The AI processing uses Claude 3 Haiku for cost efficiency
- Consider rate limits when scheduling frequent scraping jobs
