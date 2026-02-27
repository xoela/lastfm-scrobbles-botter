# Last.fm Scrobble Bot

![Python](https://img.shields.io/badge/Python-3.7+-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-CC%20BY--NC%204.0-lightgrey)

Mass-inflate play counts for specific artists directly through the Last.fm API. Spotify Wrapped stays completely unaffected, scrobbles go straight to Last.fm, Spotify never sees a thing.

See it in action: https://www.last.fm/user/snowbluebird513

## Features

- **Track Search** -search Last.fm by track name, pick from results
- **Spotify URL** -paste a Spotify track link (no Spotify API keys needed)
- **Smart Timestamps** -scrobbles spread over a configurable number of days with realistic spacing
- **Collision Avoidance** -detects your last scrobble and stacks new ones after it
- **Rate Limit Handling** -automatic retry with exponential backoff
- **Batch Scrobbling** -submits up to 50 scrobbles per API call

## Setup

1. Create a Last.fm API application at https://www.last.fm/api/account/create

2. Clone this repo and create your `.env` file:

3. Fill in your `.env`:
```
LASTFM_API_KEY=your_api_key
LASTFM_API_SECRET=your_api_secret
LASTFM_USERNAME=your_username
LASTFM_PASSWORD=your_password
```

4. Install dependencies:
```
pip install -r requirements.txt
```

5. Run it:
```
python main.py
```

## Usage

```
╔══════════════════════════════════════╗
║        Last.fm Scrobble Bot          ║
╚══════════════════════════════════════╝

  [1] Spotify track URL
  [2] Search for a track
  Pick a mode: 1
  Spotify track URL:
```

Pick your track, set the number of scrobbles per track, choose how many days to spread them over, and let it rip.

## License

[CC BY-NC 4.0](LICENSE) -free to use and modify, not for commercial use.
