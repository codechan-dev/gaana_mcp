"""
Example usage of the Gaana MCP Server
This demonstrates how to use the server programmatically
"""

import asyncio
from server import SongDatabase, GaanaScraper

async def example_search():
    """Example of searching for a song"""
    db = SongDatabase("gaana_mcp/songs.db")
    scraper = GaanaScraper("https://gaana.com", db)
    
    try:
        # Search for a song
        song_name = "Raavana Mavandaa"
        print(f"Searching for: {song_name}\n")
        
        results = await scraper.search_song(song_name)
        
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
    asyncio.run(example_search())
