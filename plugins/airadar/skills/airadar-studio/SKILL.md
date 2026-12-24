---
name: airadar-studio
description: Use AI Radar's studio tools (the airadar MCP server) to make videos from a script, thumbnails from a video, carousels, quote cards, social posts, logos, infographics, photo-to-video stories, and to swap the text or footage in a finished video while keeping its design. Use when the user wants any of those, mentions AI Radar or airadar.me, or wants a thumbnail/cover for a video you just edited.
---

# AI Radar studio tools

The `airadar` MCP server (https://airadar.me/mcp, sign in with the user's AI Radar account the first time) gives these tools. Each returns a link to airadar.me; opening it builds the result in the user's browser, ready to download. Each call saves a new item to the user's AI Radar account.

| The user wants | Tool | Notes |
|---|---|---|
| Edit their own filmed video | `edit_my_video` | see the `edit-raw-video` skill |
| A video from a topic or script | `get_video_guide`, then write the script, then `create_video` | you write the script to the guide; scenes can carry `image_url` |
| Thumbnail from their video | `create_thumbnail_from_video` | best frame, person cut out, big words; `template`, `sizes` |
| Thumbnail from text | `create_thumbnail` | |
| Change only words or footage in a finished video | `swap_text_or_footage` | design, fonts, music stay |
| Video from photos + an article/text | `create_photo_video` | |
| Swipe carousel | `create_carousel` | you write 2-8 slides |
| One image post | `create_quote_card`, `create_social_post`, `create_logo`, `create_infographic` | |
| Copy (hooks, captions, bios, ads) | `get_writing_playbook`, then write it yourself | |

Files on this computer go up with `get_upload_link` -> `curl -sS -T "<file>" "<upload_url>"` -> pass `upload_id`. A file attached in the chat: pass it as `file`. Links: `video_url`. Videos up to 24 MB.

After a local edit (`edit-raw-video`), offer a matching thumbnail: upload the finished MP4 and call `create_thumbnail_from_video` with the hook as `text`.

Server rendering (`render_video`, `get_video_status`) returns an MP4 when AI Radar's render service is on; when it is off, the link is the result - say so plainly.
