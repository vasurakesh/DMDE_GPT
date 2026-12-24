---
name: presentation
description: Prepare a presentation with an outline, slides and speaker notes. Use it when the user needs slides for a talk, a training or a decision.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: writing
  inputs: Subject, audience and length
allowed-tools: search_documents list_documents read_document find_artifacts read_artifact make_artifact
---

# Presentation

1. Find out: who listens, how long it takes, and what they should know or decide at the end. If the user did not say, assume ten minutes and colleagues.
2. Collect facts from the documents that the user named.
3. Plan about one slide for each two minutes, in this order:
   - a title slide
   - the main message on one slide
   - three to five slides, each with one point that supports it
   - the objection that is most likely, and the answer
   - what should happen now
4. Let the presentation be made. Put the whole plan into the request: the title of each slide, its points, and what the speaker says.

## Rules

- The title of a slide is its message, such as “Costs fell by 8 %”, not “Costs”.
- At most five short points on a slide. Details belong into the notes.
- Charts only with figures that you were given.
