---
name: technical-report
description: Write a technical report about a system, a test, an incident or a study. Use it when the user asks for a technical or engineering report.
license: Same as DMDEGPT
metadata:
  author: DMDEGPT
  version: "1.0"
  category: writing
  inputs: The subject, and where the facts are
allowed-tools: search_documents list_documents read_document find_artifacts read_artifact make_artifact write_document calculate
---

# Technical report

1. Collect the facts: search the documents for the subject, for measurements, for methods and for earlier reports.
2. Decide on the question that the report answers. Everything that does not help to answer it goes into an appendix or stays out.
3. Write it with these parts:
   1. Summary: question, result and recommendation on half a page
   2. Purpose and scope, and what is not covered
   3. Method: what was done, with what, under which conditions, so that somebody could repeat it
   4. Results: tables with units, without judging them
   5. Discussion: what the results mean, how certain they are, what could be wrong
   6. Conclusions and recommendations, numbered
   7. Appendix: raw data, abbreviations
4. Save it as a document.

## Rules

- Each figure has a unit and a source.
- Keep results and opinions apart.
- Use one word for one thing in the whole report.
- Say openly what is not known.
