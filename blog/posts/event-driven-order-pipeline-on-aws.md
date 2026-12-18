---
title: "An event-driven order pipeline on AWS: what at-least-once delivery actually requires"
date: 2026-12-18
summary: "A runnable reference project built around failure paths — idempotent consumers, atomic stock reservation, thin events, DLQ replay — and an honest account of what it does and doesn't prove."
tags: [aws, serverless, architecture]
draft: false
---

Most event-driven systems look the same in the happy path: a request comes in, something writes to a database, an event goes onto a bus, and other services react. The interesting part is everything else — what happens when the client retries, when a consumer crashes halfway, when two orders race for the last unit of stock, when a webhook fails.

I built a small event-driven order pipeline on AWS as a reference project for exactly those questions. It's an API Gateway + Lambda + DynamoDB order flow where DynamoDB Streams publish the order event, EventBridge fans it out to inventory and notification services, and everything is defined in modular Terraform across three environments. Before the project proved anything about throughput, it was a way to write down the failure paths and make them run.

## What this is, and what it isn't

Being clear about this up front makes the rest of the design easier to read honestly:

- It is a **runnable reference architecture**: a working, deployable order pipeline with deliberate decisions, a local end-to-end simulation, and k6 scripts for load and abuse testing.
- It is **not a production platform**. User authentication and tenant isolation, an order-history API, and multi-region disaster recovery are explicitly out of scope.
- The latency numbers and throughput limits in this post are **targets and starting capacity envelopes**, not benchmark results from production traffic. The load tests exist to check them; this is the set of promises I'd hold the system to, not a claim about traffic it has served.
- A local emulator gives a fast dev loop, but it doesn't emulate everything — WAF scrubbing being the clearest example.

Those boundaries are a feature of writing a reference project: you get to state the SLOs you'd hold yourself to instead of borrowing someone else's benchmark.

![Event-driven order pipeline: client → edge → API handler → DynamoDB → streams → publisher → EventBridge → inventory and notifier, with a dead-letter queue and replay path](/assets/img/blog/orderflow-architecture.svg)

*The write is the source of truth; events follow from it. Consumers are idempotent, and failures are visible and replayable.*

## Decision 1: the order write is the only side effect

The classic failure in a pipeline like this is the write, then the publish: save the order, then send the event. If the process dies between the two, the order exists and nothing downstream ever hears about it. A naive retry then either duplicates the order or loses the event.

The design here removes that window. The API writes the order, and a DynamoDB Streams publisher emits the order-placed event from that write. A persisted order cannot silently lose its event: the publisher retries until publishing succeeds, and the bus keeps an archive for manual replay if something further downstream needs reprocessing.

What worked: no dual-write, no outbox table to build for this first hop. The stream is the hand-off, and the order row is the source of truth.

What didn't: the API now returns before stock has been reserved, so the system is eventually consistent by construction and needs order status (and the customer needing to understand it) as a first-class concept. That's a reasonable trade for an order pipeline, but it is a trade.

## Decision 2: at-least-once everywhere, idempotent consumers at the edges

Once the order is placed, delivery is at-least-once — on the stream, on the bus, on retries, on replays. Exactly-once delivery across all those hops is not something to pretend you have. Correctness instead comes from making every consumer idempotent:

- The client sends an idempotency key with the order request. A retry with the same customer and key doesn't create a second order: if the original is already in progress, the API returns the current state; if it completed, the retry is acknowledged as a duplicate. There is also recovery for the case where the first writer died midway — the same key finishes the job.
- Consumers use conditional status transitions, so receiving the same event twice is a no-op rather than a second reservation or a second notification.

What worked: no distributed lock, no two-phase commit, no attempt to buy exactly-once semantics from infrastructure. Duplicates are expected and boring.

What didn't: **every** consumer, including side effects that leave the system, has to be designed for repeats. Notifications are at-least-once too. A failed webhook is not marked as delivered — the notifier raises, the platform retries, and then it lands in a queue for a human — which means a customer can be notified twice. That's the honest meaning of at-least-once at the edge.

## Decision 3: stock reservation is one atomic transaction, not a saga

When the inventory consumer processes an order, it decrements stock for every line and moves the order to a reserved state in a single DynamoDB transaction, with conditional writes doing the check and the decrement together. If any line cannot be satisfied, the whole transaction fails, the order is marked rejected, and an inventory-rejected event is emitted instead.

What worked: races for the last unit resolve in the database. One order wins, the other rolls back completely — there is no partial reservation and no oversell. A multi-step saga with compensations would have been far more machinery for the same guarantee.

What didn't: the order's size is bounded by what one transaction can do, and the failure path has to be just as explicit as the success path — rejected order, event, notification — or the pipeline quietly stalls.

## Decision 4: keep events thin

Events on the bus carry identifiers, not payloads. Consumers fetch what they need from the source of truth.

What worked: events stay far under the event-size limit, bus rules stay fast and simple, and adding a field to an order doesn't force a schema change on every event.

What didn't: consumers need a read, and you have to be comfortable with them reading current state rather than a snapshot from the moment the event was emitted. For a system where events mean "this changed, look it up", that's the right trade.

## What didn't work: an index for a query nobody was making

The single-table order design originally carried a status-based index. Every order landed in one partition per state — the exact shape that makes a hot partition under load — and nothing in the application actually read it.

We removed it. When the order-history API is built, a customer-scoped index will be added with it. The lesson was blunt: **don't pre-create indexes for read paths nobody makes.** A reference project is a good place to learn that cheaply.

## Failure paths get the same design effort as the happy path

For each hop there is a defined answer:

- A consumer or rule that exhausts its retries lands in a dead-letter queue with a 14-day retention and an alarm. The depth alarm fires above zero — any message there is a problem.
- Recovery is either re-emitting a single event for one bad message, or bulk replaying from the bus archive over a time window. Because consumers are idempotent, replaying events that mostly already succeeded is safe.
- Alarms feed an SNS topic; the SLOs are written down: API p95 under 250ms at the target arrival rate, error rate under 1%, consumer lag (stream to status write) p95 under 5s, and zero throttles or failed invocations on the critical path.

The design posture is simple: every failure is visible, every failure is replayable, and none of the replays needs a cleanup script.

## The edge and the capacity envelope

Public entry goes through a CDN with POSTs uncached, then a WAF with managed rule groups and a per-IP rate rule on order creation, then API Gateway throttling as a second layer. There's an abuse load test that checks legitimate traffic keeps its latency while abusive traffic gets blocked or throttled.

Here's a place where honesty about the local environment matters: the local emulator applies and lists the WAF configuration, but nothing actually scrubs traffic in it. The abuse test only means something against real AWS.

Capacity is written down the same way as the SLOs — as a starting point. Production begins at 300 requests/second steady and 600 burst at the API, with the inventory writer held to a reserved concurrency of 50; dev and staging sit lower. Because the event path is stream-driven, API latency doesn't include publishing to the bus. Before raising any limit, the plan is to run the ramping arrival-rate load test and watch throttles, bus failures, dead-letter depth and p95 together — scaling is a measurement question, not a guess.

## What I'd build next

- **Authentication and tenant isolation** that derive the customer identity from a token, before the API is ever exposed to real users.
- **The order-history API** and its customer-scoped index — created when the query exists, this time.
- **Measured load-test results**, published alongside the SLOs so the targets can turn into numbers.
- Multi-region disaster recovery, when an actual requirement justifies machinery.

## Rules of thumb

- Write the failure paths before the happy path. Retry, duplicate, crash, race and replay are the design.
- At-least-once delivery plus idempotent consumers is easier to reason about than chasing exactly-once. Make it explicit everywhere, including outbound side effects.
- Make the write the source of truth and let the event follow from it; avoid the save-then-publish gap.
- Prefer one atomic conditional transaction over a saga until the problem genuinely outgrows it.
- Thin events carry identifiers; consumers read current state.
- Don't add indexes for read paths nobody makes.
- State your SLOs, capacity envelope and out-of-scope list up front. A clear starting point is more useful than an inflated claim.
