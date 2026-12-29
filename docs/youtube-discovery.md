# VOCE YouTube — discovery and delivery contract (2026-12-29)

One publishing owner: the existing daily Health / Quantum SDK / MCP task. One registry: registry/*.json; one publication request per immutable release; one public YouTube ID per episode. The growth coordinator does not upload independently.

## Before each render
- Choose a specific search question with a distinct angle, after the authenticated multilingual catalogue and editorial review. Lead the title with the primary topic (1–2 accurate terms), add VOCE only once; avoid clickbait and keyword stuffing.
- First two description lines: answer the question directly in plain English and summarize the video's actual teaching. Add scope/limitations where necessary, primary source links, verified VOCE resource URL, and 2–4 specific hashtags. Preserve required original manifest schema, exact verified links, Education category and language. Do not translate by publishing duplicate videos. Use language-specific metadata/subtitles on the existing video only where authorized; no broadened OAuth scopes.
- Preserve spoken answer, source attribution and visual VOCE URL in the existing 30–45 s video. Shorts links may be non-clickable; do not promise a clickable description. Prefer verified channel profile links and spoken/visible voce.life.
- Use the actual script as the transcript; review pronunciation, factual claims and captions where access permits. Record metadata and script before publication; no unapproved retrospective mutations.

## After publication
- Only public, processed, verified YouTube IDs are eligible for website discovery. Export the title, short answer, actual transcript, sources, series, duration, published time, public ID, canonical YouTube URL and corresponding verified VOCE service link. Never export private, drafted or failed episodes, tokens or private catalogue details.
- Coordinate website GEO owner via voceassociation/github issue #61. One dedicated watch page per ID only if it adds real user value; visible embedded YouTube player, unique title/meta description, canonical URL, HTML transcript and sources. VideoObject must describe the visible video (name, description, thumbnailUrl, uploadDate, duration, embedUrl); include a video sitemap only for genuine watch pages, not GitHub or YouTube URLs masquerading as site pages. Link from relevant Health, SDK, MCP and Academy sections and watch-page index. Preserve existing site accessibility, identity, robots and sitemap rules.
- AEO/GEO: natural question + concise sourced answer, precise entity names, separate claims from research and uncertainty, consistent canonical VOCE identity. No fake AI citations, backlinks or ranking guarantees.
- Weekly compare real impressions, search sources, CTR, retention, traffic and conversions by series when accessible; distinguish unavailable from zero. Track indexing and citations separately from submissions. No ads, engagement manipulation, new services or charges.

## Recovery
Use native GitHub get_repo/fetch_file and exact REST contents endpoints, distinguishing expected absent daily manifest from inaccessible repository. Reconcile registry and API, reuse existing dated catalogue and immutable render requests. On transient read failure use alternate approved native read and recheck; if upload ambiguous do not repeat. Check OAuth/quota and current channel before upload; honor maintenance deadline and permissions. Complete independent missing series only if safe. Record failure stage and run URL rather than a generic report.

Sources: https://support.google.com/youtube/answer/12948449 ; https://developers.google.com/search/docs/appearance/video ; https://developers.google.com/search/docs/crawling-indexing/sitemaps/video-sitemaps .
