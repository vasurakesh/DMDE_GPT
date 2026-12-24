---
name: compare-documents
description: Compare two or more documents and show where they agree, differ or contradict each other. Use it for contracts, offers, versions of a PDF or policies.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: research
  inputs: The documents, and what matters to you
allowed-tools: search_documents list_documents read_document write_document
---

# Compare documents

1. Find the documents and read each of them completely, part by part.
2. Make a list of the points to compare. Take the points that the user named first, then those that at least one document treats, such as price, dates, duties, liability and ending.
3. Write:
   - **Result:** the most important difference in two or three sentences.
   - **Table:** one row for each point, one column for each document. Write “not mentioned” where a document is silent.
   - **Contradictions:** statements that cannot both hold, with both places.
   - **Only in one document:** what the others leave out.
4. Save it as a document if the user wants to keep it.

## Rules

- Compare the meaning, not the wording. Other words for the same thing are no difference.
- Cite the passage in every cell of the table.
- Do not say which document is better, unless the user asks.
