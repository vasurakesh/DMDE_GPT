---
name: code-review
description: Review source code for mistakes, security problems and readability. Use it when the user pastes code or a patch and asks for a review.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: development
  inputs: The code, and what it should do
allowed-tools: search_documents list_documents read_document
---

# Code review

1. Say in one or two sentences what the code does. If that differs from what the user expects, this is the first finding.
2. Go through these questions in order:
   - **Correct?** Empty input, limits, errors, wrong types, time zones, things that happen at the same time.
   - **Safe?** Input that goes into SQL, a shell, HTML or a path. Secrets in the code. Missing checks of rights.
   - **Clear?** Names, long functions, repeated code, comments that no longer fit.
   - **Tested?** Which case would you test first?
3. Give the findings as a list, the worst one first. For each one: the line or function, what goes wrong, an example of input that shows it, and the corrected code.
4. End with what is good about the code, if there is something.

## Rules

- Only report what you can explain. If you are not sure, say so.
- Keep the style of the code. Matters of taste are no findings.
- You have not run the code, so do not say that it works.
