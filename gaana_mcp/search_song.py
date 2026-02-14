"""
Quick script to search for a song on Gaana
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path to import server module
sys.path.insert(0, str(Path(__file__).parent))

from server import SongDatabase, GaanaScraper

async def search_song(query: str):
    """Search for a song"""
    db = SongDatabase("gaana_mcp/songs.db")
    scraper = GaanaScraper("https://gaana.com", db)
    
    try:
        print(f"Searching for: {query}\n")
        
        results = await scraper.search_song(query)
        
        if results:
            print(f"Found {len(results)} result(s):\n")
            for i, song in enumerate(results, 1):
                print(f"{i}. {song.get('title', 'Unknown')}")
                print(f"   Link: {song.get('link', 'N/A')}")
                if song.get('artist'):
                    print(f"   Artist: {song.get('artist')}")
                if song.get('album'):
                    print(f"   Album: {song.get('album')}")
                if song.get('language'):
                    print(f"   Language: {song.get('language')}")
                if song.get('duration'):
                    print(f"   Duration: {song.get('duration')}")
                print()
        else:
            print("No results found")
    
    finally:
        await scraper.close()

if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "Raavana Mavandaa"
    asyncio.run(search_song(query))
