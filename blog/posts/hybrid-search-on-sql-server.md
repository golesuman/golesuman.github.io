---
title: "Hybrid search on SQL Server: one search box, two indexes"
date: 2026-12-18
summary: "The decisions behind hybrid search on an ERP's SQL Server backend — what worked, what didn't, and why we never added a search engine."
tags: [sql-server, search, backend]
draft: false
---

Every list screen in an ERP grows a search box, and users immediately treat it as Google. On the procurement and inventory module I built for a client ERP on .NET/C# and SQL Server, the same box had to answer two different kinds of question:

```text
copper pipe 15mm   ->  free text: find items, vendors, warehouses, categories
INV-2026-00421     ->  a generated document number: jump to that invoice
```

Those are different query shapes, and treating them as one is where naive search gets slow. We had over a million rows to search, with a budget of p95 under 100ms and p99 under 1s. This post is about the decisions we made — what worked, what didn't, and what I'd change.

## Decision 1: no search engine

The first instinct with "search" on the roadmap is to add Elasticsearch or OpenSearch. We didn't. A separate search engine is another service to run, secure, monitor and keep in sync with the database, and it isn't free even when the licence is.

SQL Server already shipped the two indexes the two query shapes needed: full-text search for words, and ordinary B-tree indexes for document numbers. The question was not "which search product" but "which index should each query hit". That reframing saved us a whole piece of infrastructure.

## Decision 2: route on the shape of the input

We put one small classifier in front of search: if the input looks like a generated document number — letters, maybe a separator, then a digit — take the number path; otherwise take the text path. It's a pure function with unit tests, no database or HTTP context involved.

It worked because it's boring. Anyone on the team can read the rule in a few seconds, and "why did this query go down the wrong path?" is a unit-test question instead of a debugging session.

The limitation is that it's a shape check, not real validation: lowercase `inv-2026` doesn't look like a document number to the matcher, and a vendor name like `ABC1 Traders` does. For an internal ERP the trade-off was easy to live with. A public search API would need the stricter version — normalise case and check against the actual configured numbering-series prefixes. An earlier prototype did exactly that, and it was the better version of the idea.

## What worked: a prefix seek for document numbers

Generated-code queries skip full-text altogether. They ask for an exact or left-anchored prefix match on the indexed document-number column, with the warehouse and party filters applied in the same query. So typing `INV-2026` lists that year's invoices, and the full number lands on one.

Why not send document numbers through full-text? Two reasons:

- The tokenizer breaks `INV-2026-00421` at the punctuation, so a prefix search like `"INV*"` matches every invoice in the table — the `INV-` noise we were trying to escape.
- Full-text is built for words, not for the front of a code you want to jump to exactly.

What didn't work is everything that isn't a prefix. Searching the middle or the tail of a document number doesn't get the index seek; that stays a known gap rather than something we pretended the search box handled. In practice people paste a number from the start, or they search a name.

## What worked: full-text for everything else

Text queries go to SQL Server full-text search across several columns at once — names, aliases, descriptions, categories, unit names, vendor and warehouse names. We phrased every word the user typed as its own prefix term and required all of them to match, so the result set narrows as they type.

The decision that paid off most was **which columns to make searchable**. The master tables already carried denormalized name columns for things like item type, category and base unit. Indexing those names alongside the item name meant a user could type a category or a vendor and find the right rows without any joins or extra filters in the search query.

What didn't work well: punctuation-heavy codes, and inputs that are actually identifiers but don't look like one. Those are exactly why the router exists, and why we didn't try to make full-text do everything.

## What didn't work: a dedicated search table

The first version followed the usual advice for slow search — keep a separate, denormalized search table. Every searchable field was copied into one table with a concatenated searchable text column, a display name and a subtitle, and short indexes over it. We even added a covering index two days later.

Five days after the table was created, we dropped it and moved full-text onto the master tables.

Copying every searchable field into a second table cost storage and write upkeep, and it didn't unlock a query the master tables couldn't answer themselves. The lesson stuck: **denormalize the columns the index needs, not the whole table.** The handful of name columns on the master tables did the job; the search table was pure duplication.

## What didn't work: assuming full-text is always available

Full-text in SQL Server is not something you can take for granted, especially on Linux. The stock container image doesn't include the full-text component, so we built a small custom database image that installs it. Even then, full-text can be unavailable or fail to populate an index in a given environment — and it fails at query time, not at deploy time.

So search has a fallback: if full-text is unavailable, returns an environment-specific error, or (for item search) returns nothing, we run a plain `LIKE` query built from the same words — every word must appear in at least one searchable column.

Being honest about that fallback matters:

- It is a leading-wildcard scan across several columns. It is **slower** on a million rows. It exists so search still answers when full-text is down or hasn't populated, not because it performs as well.
- Falling back on zero results catches substring cases the tokenizer never produces, but it also means a genuinely wrong query costs a scan to confirm.
- The pieces worth testing were the boring edges: which errors mean "full-text is unavailable" versus unrelated database errors, escaping quotes in user input, and the exact term format.

## The result

Load-tested with k6 at 100 virtual users against the 1M+ row dataset: **p95 under 100ms, p99 under 1s** — with no separate search engine to run.

## What I'd do differently

- **Validate the router against the real numbering-series prefixes** and normalize case first, instead of matching a shape. The earlier prototype did this; I'd keep it.
- **Make the fallback metric visible.** If search silently degrades to a scan, we should know how often, so an environment with broken full-text shows up as a dashboard problem rather than a user complaint.
- **Revisit the count.** Pagination totals and the fallback path were the least-fun parts to keep fast and consistent; I'd design that up front next time.

## Rules of thumb

- Don't add a search engine until the query shapes demand it. Two access patterns may just need two indexes that already exist.
- Route at the boundary with a boring, pure function.
- Full-text for words, B-tree seeks for codes.
- Denormalize the columns the index needs — not the whole table.
- Make the fallback honest: available is not the same as fast.
- Free-text typos, cross-field relevance and facets would be a different story. That is when Elasticsearch or OpenSearch earns its infra. A single-box search over names plus exact document lookups did not need it.
