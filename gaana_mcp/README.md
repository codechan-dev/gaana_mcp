# Gaana MCP Server

An MCP (Model Context Protocol) server for searching and retrieving song links from Gaana.com.

## Features

- Search for songs by name
- Automatic web scraping from gaana.com
- SQLite database caching for faster subsequent searches
- Returns song title, link, artist, album, language, and duration

## Installation

1. Navigate to the gaana_mcp directory:
```bash
cd gaana_mcp
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. The database will be automatically created on first run at `gaana_mcp/songs.db`

## Usage

### MCP Configuration

Add the server to your MCP configuration file. The `mcp.json` file is provided in this directory.

For **Claude Desktop** or similar MCP clients, add to your MCP config (typically at `~/.config/mcp.json` or similar):

```json
{
  "mcpServers": {
    "gaana": {
      "command": "python",
      "args": [
        "C:/Users/HP/Documents/Rainmeter/gaana_mcp/server.py"
      ],
      "cwd": "C:/Users/HP/Documents/Rainmeter",
      "env": {}
    }
  }
}
```

**Note**: Update the paths to match your actual installation directory.

### Running the MCP Server Directly

```bash
python gaana_mcp/server.py
```

### Testing the Search Function

You can test the search functionality directly:

```bash
python gaana_mcp/search_song.py "song name here"
```

### Using with MCP Client

The server provides one tool:

- **search_song**: Search for a song by name
  - Parameter: `song_name` (string) - The name of the song to search for
  - Returns: List of matching songs with links and details (title, artist, album, language, duration)

### Example

When called with `song_name: "Raavana Mavandaa"`, the server will:
1. Check the SQLite database for cached results
2. If not found, scrape the Gaana website
3. Cache the results in the database
4. Return the song link and details

## Database Schema

The SQLite database stores:
- `title`: Song title
- `link`: Song page URL (full URL like https://gaana.com/song/...)
- `artist`: Song artist(s)
- `album`: Album name
- `language`: Song language
- `duration`: Song duration
- `created_at`: Record creation timestamp
- `updated_at`: Last update timestamp

## Configuration

- Database path: `gaana_mcp/songs.db` (modify `DB_PATH` in server.py)
- Base URL: `https://gaana.com` (modify `BASE_URL` in server.py)

## Notes

- The scraper uses multiple methods to find songs:
  1. Direct search page scraping
  2. Parsing song cards and links
  3. Extracting JSON-LD structured data
- Results are cached in SQLite for faster subsequent searches
- The search is case-insensitive and supports partial matches
