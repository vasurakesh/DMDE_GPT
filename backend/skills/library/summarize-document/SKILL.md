---
name: summarize-document
description: Summarize a document, a report or a longer text for a busy reader. Use it when the user asks for a summary, the main points or a short version.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: writing
  inputs: The document or text, and for whom the summary is
allowed-tools: search_documents list_documents read_document find_artifacts read_artifact
---

# Summarize a document

1. Find what has to be summarized. If the user named a document, look it up and read it from the first part to the last. If the text is in the message, use that.
2. Note for whom the summary is. If nobody is named, write for a colleague who has not read it.
3. Write it in this order:
   - **In one sentence:** what the document says or decides.
   - **Main points:** three to seven points, the most important one first. Each point is one or two sentences with the figure, date or name that matters.
   - **What to do:** deadlines, decisions and open questions. Leave this out if there are none.

## Rules

- Keep figures, dates and names exactly as they are.
- Say what the document says, not what you think of it.
- If only a part could be read, say which part.
