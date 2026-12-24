---
name: youtube-script
description: Write a script for a YouTube video or a short, from the hook to the last sentence. Use it when the user wants a script, a hook or an outline for a video.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: media
  inputs: Subject, audience and length in minutes
allowed-tools: search_documents list_documents read_document write_document
---

# YouTube script

1. Settle the basics: one viewer, one promise, one length. Spoken text has about 140 words for each minute.
2. Write three different hooks of at most two sentences, and choose the best. A good hook shows the result, asks what the viewer is asking, or contradicts what everybody thinks. It never says “welcome to my channel”.
3. Write the script in this form:

   | Time | Said | Shown |
   | --- | --- | --- |

   - 0:00 the hook
   - 0:15 what the viewer gets, and why from you
   - then three to five parts, each with one idea, an example and a reason to go on watching
   - last: the result in one sentence and one single request to the viewer
4. For a short: at most 60 seconds, one idea, and an end that leads back to the beginning.
5. Save it as a document.

## Rules

- Write as people speak: short sentences, “you”, no brackets.
- Every fact comes from the user or from a document. Mark everything else as [check].
- Cut every sentence that the viewer would not miss.
