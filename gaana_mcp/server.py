"""
MCP Server for Gaana song search
Searches and retrieves song links from gaana.com
"""

import asyncio
import sqlite3
import re
import os
import sys
import json
from pathlib import Path
from typing import Optional, List, Dict
from urllib.parse import urljoin, quote, urlencode
import httpx
from bs4 import BeautifulSoup
from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
import logging

# Configure logging to stderr to avoid interfering with stdio MCP communication
logging.basicConfig(
    level=logging.WARNING,  # Reduce verbosity for production
    stream=sys.stderr,  # Log to stderr, not stdout
    format='%(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database setup
DB_PATH = "gaana_mcp/songs.db"
BASE_URL = "https://gaana.com"

class SongDatabase:
    """SQLite database for caching song information"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize the database with songs table"""
        # Create directory if it doesn't exist
        db_dir = Path(self.db_path).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS songs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                link TEXT NOT NULL UNIQUE,
                artist TEXT,
                album TEXT,
                language TEXT,
                duration TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_title ON songs(title)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_artist ON songs(artist)
        """)
        conn.commit()
        conn.close()
        # Database initialized - don't log to avoid stdio interference
    
    def add_song(self, title: str, link: str, artist: Optional[str] = None, 
                 album: Optional[str] = None, language: Optional[str] = None,
                 duration: Optional[str] = None):
        """Add or update a song in the database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO songs (title, link, artist, album, language, duration, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (title, link, artist, album, language, duration))
        conn.commit()
        conn.close()
    
    def search_song(self, query: str) -> List[Dict]:
        """Search for songs in the database"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        query_lower = query.lower()
        cursor.execute("""
            SELECT title, link, artist, album, language, duration
            FROM songs
            WHERE LOWER(title) LIKE ? OR LOWER(artist) LIKE ? OR LOWER(album) LIKE ?
            ORDER BY updated_at DESC
            LIMIT 10
        """, (f"%{query_lower}%", f"%{query_lower}%", f"%{query_lower}%"))
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results
    
    def get_all_songs(self) -> List[Dict]:
        """Get all songs from database"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT title, link, artist, album, language, duration FROM songs ORDER BY updated_at DESC")
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results

class GaanaScraper:
    """Web scraper for Gaana website"""
    
    def __init__(self, base_url: str, db: SongDatabase):
        self.base_url = base_url
        self.db = db
        self.client = httpx.AsyncClient(
            timeout=30.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "Accept-Encoding": "gzip, deflate, br",
                "Referer": "https://gaana.com/",
            },
            follow_redirects=True
        )
    
    async def search_song(self, song_name: str) -> List[Dict]:
        """Search for a song on Gaana website"""
        try:
            # First check database
            db_results = self.db.search_song(song_name)
            if db_results:
                logger.info(f"Found {len(db_results)} songs in database for '{song_name}'")
                return db_results
            
            # If not in database, scrape the website
            logger.info(f"Searching website for '{song_name}'")
            results = await self._scrape_search(song_name)
            
            # Cache results in database
            for result in results:
                self.db.add_song(
                    title=result.get("title", ""),
                    link=result.get("link", ""),
                    artist=result.get("artist"),
                    album=result.get("album"),
                    language=result.get("language"),
                    duration=result.get("duration")
                )
            
            return results
            
        except Exception as e:
            logger.error(f"Error searching for song: {e}")
            return []
    
    async def _scrape_search(self, song_name: str) -> List[Dict]:
        """Scrape the website to find songs"""
        results = []
        
        try:
            # Try using Gaana's search API or search page
            search_urls = [
                f"{self.base_url}/search/{quote(song_name)}",
                f"{self.base_url}/search?q={quote(song_name)}",
            ]
            
            response = None
            for search_url in search_urls:
                try:
                    logger.info(f"Trying search URL: {search_url}")
                    response = await self.client.get(search_url)
                    if response.status_code == 200:
                        logger.info(f"Using search URL: {search_url}")
                        break
                except Exception as e:
                    logger.warning(f"Error with search URL {search_url}: {e}")
                    continue
            
            if not response or response.status_code != 200:
                logger.warning("Search URLs didn't work, trying main page")
                response = await self.client.get(self.base_url)
            
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Look for song links in the HTML
            # Gaana uses various patterns for song links
            song_name_lower = song_name.lower()
            
            # Method 1: Look for links with /song/ pattern
            song_links = soup.find_all('a', href=re.compile(r'/song/'))
            
            for link_elem in song_links:
                href = link_elem.get('href', '')
                if not href:
                    continue
                
                # Get full URL
                if not href.startswith('http'):
                    full_link = urljoin(self.base_url, href)
                else:
                    full_link = href
                
                # Extract title from link text or nearby elements
                title = link_elem.get_text(strip=True)
                
                # If title is empty, try to find it in parent elements
                if not title:
                    parent = link_elem.parent
                    if parent:
                        title_elem = parent.find(['h2', 'h3', 'h4', 'span', 'div'], class_=re.compile(r'title|name|song'))
                        if title_elem:
                            title = title_elem.get_text(strip=True)
                
                # Extract artist information
                artist = None
                artist_elem = link_elem.find_next(['a', 'span', 'div'], class_=re.compile(r'artist|singer'))
                if artist_elem:
                    artist = artist_elem.get_text(strip=True)
                
                # Extract album information
                album = None
                album_elem = link_elem.find_next(['a', 'span', 'div'], class_=re.compile(r'album'))
                if album_elem:
                    album = album_elem.get_text(strip=True)
                
                # Check if song name matches (fuzzy match)
                if song_name_lower in title.lower() or any(word in title.lower() for word in song_name_lower.split() if len(word) > 2):
                    results.append({
                        "title": title or href.split('/')[-1].replace('-', ' ').title(),
                        "link": full_link,
                        "artist": artist,
                        "album": album,
                        "language": None,
                        "duration": None
                    })
            
            # Method 2: Look for song cards/items in the page
            song_cards = soup.find_all(['div', 'li', 'article'], class_=re.compile(r'card|song|track|item'))
            
            for card in song_cards:
                # Find song link
                link_elem = card.find('a', href=re.compile(r'/song/'))
                if not link_elem:
                    continue
                
                href = link_elem.get('href', '')
                if not href:
                    continue
                
                if not href.startswith('http'):
                    full_link = urljoin(self.base_url, href)
                else:
                    full_link = href
                
                # Extract title
                title_elem = card.find(['h2', 'h3', 'h4', 'a'], class_=re.compile(r'title|name|song|al'))
                title = title_elem.get_text(strip=True) if title_elem else link_elem.get_text(strip=True)
                
                # Extract artist
                artist_elem = card.find(['a', 'span', 'div'], class_=re.compile(r'artist|singer|ar'))
                artist = artist_elem.get_text(strip=True) if artist_elem else None
                
                # Extract album
                album_elem = card.find(['a', 'span', 'div'], class_=re.compile(r'album'))
                album = album_elem.get_text(strip=True) if album_elem else None
                
                # Check if matches
                if song_name_lower in title.lower() or any(word in title.lower() for word in song_name_lower.split() if len(word) > 2):
                    # Avoid duplicates
                    if not any(r['link'] == full_link for r in results):
                        results.append({
                            "title": title or href.split('/')[-1].replace('-', ' ').title(),
                            "link": full_link,
                            "artist": artist,
                            "album": album,
                            "language": None,
                            "duration": None
                        })
            
            # Method 3: Try to parse JSON-LD structured data
            json_scripts = soup.find_all('script', type='application/ld+json')
            for script in json_scripts:
                try:
                    data = json.loads(script.string)
                    if isinstance(data, dict) and data.get('@type') == 'MusicRecording':
                        name = data.get('name', '')
                        url = data.get('url', '')
                        if song_name_lower in name.lower():
                            by_artist = data.get('byArtist', [])
                            artist = ', '.join([a.get('name', '') for a in by_artist]) if isinstance(by_artist, list) else str(by_artist)
                            
                            results.append({
                                "title": name,
                                "link": url,
                                "artist": artist,
                                "album": data.get('inAlbum', {}).get('name') if isinstance(data.get('inAlbum'), dict) else None,
                                "language": data.get('inLanguage'),
                                "duration": data.get('duration')
                            })
                except:
                    continue
            
            # Remove duplicates based on link
            seen_links = set()
            unique_results = []
            for result in results:
                if result['link'] not in seen_links:
                    seen_links.add(result['link'])
                    unique_results.append(result)
            
            logger.info(f"Found {len(unique_results)} songs matching '{song_name}'")
            return unique_results[:10]  # Limit to 10 results
            
        except httpx.HTTPError as e:
            logger.error(f"HTTP error while scraping: {e}")
            return []
        except Exception as e:
            logger.error(f"Error scraping website: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []
    
    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()

# Initialize components
db = SongDatabase(DB_PATH)
scraper = GaanaScraper(BASE_URL, db)

# Create MCP server
app = Server("gaana-mcp")

@app.list_tools()
async def list_tools() -> List[Tool]:
    """List available tools"""
    return [
        Tool(
            name="search_song",
            description="Search for a song on Gaana.com by name. Returns the song link and details including artist, album, and language.",
            inputSchema={
                "type": "object",
                "properties": {
                    "song_name": {
                        "type": "string",
                        "description": "The name of the song to search for"
                    }
                },
                "required": ["song_name"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> List[TextContent]:
    """Handle tool calls"""
    if name == "search_song":
        song_name = arguments.get("song_name", "")
        if not song_name:
            return [TextContent(
                type="text",
                text="Error: song_name is required"
            )]
        
        results = await scraper.search_song(song_name)
        
        if not results:
            return [TextContent(
                type="text",
                text=f"No songs found for '{song_name}'"
            )]
        
        # Format results
        output = f"Found {len(results)} song(s) for '{song_name}':\n\n"
        for i, song in enumerate(results, 1):
            output += f"{i}. {song.get('title', 'Unknown')}\n"
            output += f"   Link: {song.get('link', 'N/A')}\n"
            if song.get('artist'):
                output += f"   Artist: {song.get('artist')}\n"
            if song.get('album'):
                output += f"   Album: {song.get('album')}\n"
            if song.get('language'):
                output += f"   Language: {song.get('language')}\n"
            if song.get('duration'):
                output += f"   Duration: {song.get('duration')}\n"
            output += "\n"
        
        return [TextContent(type="text", text=output)]
    
    return [TextContent(type="text", text=f"Unknown tool: {name}")]

async def main():
    """Main entry point"""
    try:
        # Don't log to stdout - it interferes with MCP stdio communication
        async with stdio_server() as (read_stream, write_stream):
            await app.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="gaana-mcp",
                    server_version="1.0.0",
                    capabilities=app.get_capabilities(
                        notification_options=None,
                        experimental_capabilities={}
                    )
                )
            )
    except Exception as e:
        logger.error(f"Fatal error in main: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)
