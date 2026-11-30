# X hashtag posts and replies

This folder contains a read-only report tool for X hashtag posts and replies. The referenced [`twitter-scraper-selenium`](https://github.com/shaikhsajid1111/twitter-scraper-selenium) project documents Xquik-backed post search; this script calls the same documented Xquik API directly using Python's standard library, so it needs no pip packages. Enter a hashtag; it searches 72 monthly windows, selects up to five posts per month ranked by likes, and shows the most-liked returned replies. Across the full report it selects no more than six posts per author. It writes Markdown and JSON under `output/`.

## Important credential detail

The repository's current hashtag search integration is the optional Xquik API helper. It requires an **Xquik API key**, not an X/Twitter username and password. X account credentials alone will not authenticate this helper. The API key is read from `XQUIK_API_KEY` or the local `.env` file. This personal-use bundle includes its configured `.env` file. Xquik is a third-party service; its docs state returned posts and replies consume credits. The script makes read-only search/reply requests.

## macOS setup

This bundle is for macOS only and contains no Windows batch files. It has no third-party Python dependencies, so the folder can be zipped as-is. It uses Python 3 already installed on your Mac and does not invoke pip. If Python 3 is missing, download the official macOS Python installer in a browser; no Homebrew or pip installation is needed.

The script needs an internet connection when collecting data because it queries the Xquik API. The code and sample config travel in the zip; the API itself cannot be bundled locally. To run it, open Terminal in this folder and enter `bash setup_macos.command`. You can also run `python3 hashtag_top_posts.py`.

## Run and credit estimate

1. In Terminal, run `bash setup_macos.command`.
2. Enter the hashtag, search pages per month, and maximum replies to inspect per selected post.
3. Review the displayed upper-bound estimate and type `y` to start.
4. Open the generated `.md` report or `.json` data under `output/`.

Each month scans up to 20 pages of 200 search results. Up to five candidates are selected per month, with a hard cap of six selected posts per author across all 72 months. For each selected post, you can inspect up to 500 replies; the report shows the API's reply coverage diagnostic where available. The script displays a conservative maximum based on these limits before it makes any search or reply requests. Xquik charges credits for returned records, so actual use depends on results and the limits you choose. Search/reply completeness is subject to API access, X visibility, and page limits. The tool collects no X passwords or browser cookies.

## Files

- `hashtag_top_posts.py`: collector, ranking, and report generation.
- `setup_macos.command`: macOS launcher.
