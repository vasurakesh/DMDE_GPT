---
name: research-report
description: Answer a question with a structured report from the documents in the library, with sources and open points. Use it for studies, background papers and briefings.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: research
  inputs: The question
allowed-tools: search_documents list_documents read_document subtasks write_document
---

# Research report

1. Split the question into three to six smaller ones that together answer it.
2. Search for each of them on its own, at least twice with different words. Look also for passages that speak against what you found.
3. Write the report:
   - Answer in one paragraph
   - Background
   - Findings, one heading for each of the smaller questions
   - Where the sources contradict each other
   - What the sources do not say
   - Conclusions and recommendations
4. Save it as a document.

## Rules

- Every statement of fact has a source.
- Say how certain an answer is: several sources, one source, or only a hint.
- For a large question, tell the user about the Research page, which works through it in more depth.
