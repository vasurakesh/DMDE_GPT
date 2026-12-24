---
name: meeting-minutes
description: Write minutes of a meeting from notes or a transcript, with decisions and actions. Use it when the user has notes, a protocol or a transcript.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: meetings
  inputs: The notes or the transcript
allowed-tools: search_documents list_documents read_document find_artifacts read_artifact write_document
---

# Meeting minutes

1. Read the notes or the transcript completely before you write.
2. Collect: title, date, place, who was there, who was missing, topics, decisions, actions, open questions.
3. Write the minutes in this form and save them as a document:

   ```
   # Minutes: <title>
   **Date:** … **Place:** … **Present:** … **Absent:** …

   ## Summary
   Two or three sentences.

   ## Topics
   ### <topic>
   What was said, in a few neutral sentences.

   ## Decisions
   1. …

   ## Actions
   | Action | Who | By when |

   ## Open questions
   ```

## Rules

- Never guess. Write “not named” for a person, date or place that the notes do not give.
- A suggestion is not a decision. Only list what was agreed.
- Leave out private remarks and small talk.
