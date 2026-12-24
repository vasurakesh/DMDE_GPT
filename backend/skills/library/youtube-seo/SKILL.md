---
name: youtube-seo
description: Write titles, a description, chapters and tags for a YouTube video, and check their length. Use it for the text around a video.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: media
  inputs: What the video is about, or its script
allowed-tools: search_documents list_documents read_document run_script
---

# YouTube titles, description and tags

1. Read the script or the description of the video. Name the one search that it answers.
2. Write ten titles. Put the words of that search near the beginning. Mix the forms: a result, a question, a number, a mistake.
3. If scripts can run here, check them with `scripts/check_titles.py`, one title on each line of its input. Repair what it reports.
4. Choose the best three and say why in one sentence each.
5. Write the description:
   - the first two lines say what the viewer gets, because only these are always shown
   - then two or three sentences with other words that people search for
   - chapters, if there are times: the first one is 0:00, and there are at least three
6. Give eight to twelve tags, the most exact one first.

## Rules

- A title must be true. The video has to keep what it promises.
- At most 60 characters, or the end is cut off.
- Do not promise a number of views.
