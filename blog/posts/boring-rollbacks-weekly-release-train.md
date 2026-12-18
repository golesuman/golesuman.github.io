---
title: "Boring rollbacks: running a weekly release train across ten services"
date: 2026-12-18
summary: "Decisions behind a Kubernetes release process built around a weekly train, additive migrations, server-side validation and rollbacks you never have to think about."
tags: [kubernetes, cicd, devops]
draft: false
---

A green pipeline is not the same as a healthy system. After enough releases you learn to trust the ceremony around the deploy more than the colour of the build — and you still watch the dashboards for a while afterwards, because "green" can just mean "quiet".

This post is about the decisions behind a Kubernetes release process for a set of backend services and frontends: a weekly release train, thousands of tagged releases, and a deliberate effort to make rollback boring. It's written generically on purpose — the choices and their trade-offs are the interesting part, not the system they happened in.

## Decision 1: a train, not ad-hoc deploys

Instead of deploying whenever a change was ready, changes went out on a weekly train. Each service was auto-tagged as it joined the release, staging was the rehearsal, and production was a scheduled event rather than a reflex.

What worked: a predictable cadence made reviews and monitoring tractable. A small team could plan which changes were in the same window, review them together, and actually watch the result instead of being permanently mid-deploy. The train also made "what went out this week?" answerable from tags rather than from someone's memory.

What didn't: urgent fixes don't wait for a train. If you don't define an emergency lane up front, people invent one under pressure — usually with less review than the normal path. The exception needs its own rules: who can trigger it, what evidence is required, and where it gets recorded. That lane is the subject of a section below.

## Decision 2: migrations must be additive

The first rule of the train was that a code deploy must not require an irreversible database change. Schema changes were additive: new nullable columns, new tables, new indexes. Code that read the new shape shipped after the shape existed, and code that depended on an old field was removed only after nobody read it. Destructive operations were backup-first and scheduled separately from the train.

What worked: old and new versions of a service could coexist during a rollout, and a rollback of code didn't require a rollback of the database. That single property removed most of the fear from releases.

What didn't: "additive-only" accumulates debris. Old columns and compatibility shims stay longer than anyone likes, and the cleanup phase needs an owner and a window or it never happens. The discipline is two-phase — add, then remove later — not "never remove". A forgotten cleanup is technical debt with an expiry date nobody tracks.

## Decision 3: validate before, smoke-test after

The pipeline did two things that a green build alone doesn't do: it validated manifests with a server-side dry run before applying them, and it ran automated smoke tests after the deploy. Matrix builds ran the same steps across services so a change couldn't pass in one place and fail in another for boring reasons.

What worked: a large share of bad changes failed before reaching production — invalid manifests and obviously broken endpoints never got the chance. The dry run was especially good at catching mistakes that only show up when the API server applies the object rather than when a local tool renders it.

What didn't: a dry run is a validation, not a simulation of production. It cannot catch runtime configuration drift, bad secrets, or a dependency that responds differently under load. And a passing smoke suite still doesn't prove the system is healthy — it proves the happy path answered a few requests. That's why the release ritual included watching dashboards afterwards, and why "green" was never treated as the end of the release.

## Decision 4: rollback is a traffic shift

The services ran on immutable, revision-based workloads: each deploy produced a new revision, and the previous revision stayed available. Rolling back meant pointing traffic at the old revision — no rebuild, no reapply, no digging through what the last commit did.

What worked: rollback became something anyone on the team could do without a debate. It took seconds, it was reversible again, and because it was boring, people actually used it instead of trying to fix forward under pressure.

What didn't: a traffic shift only rolls back the code. Database changes, queued messages, and external side effects don't follow the traffic back. That's the reason for decision 2 — a rollback that leaves incompatible state behind is not a rollback, it's a new incident.

## When the train is too slow: hotfixing production

The emergency lane exists for a real production failure: a user-visible break, a data risk, or an SLO breach. "This bug is annoying" is not a hotfix. Having a named severity gate matters, because the word "urgent" otherwise becomes the default way to bypass review.

The first question is not "how fast can we ship a fix?" but **"is rollback faster and safer than fixing forward?"** If the bad release is identifiable, shifting traffic back to the previous revision usually wins. Roll first, then diagnose; a hotfix competes with rollback, it doesn't replace it.

When a forward fix really is the right move, the path we used looked like this:

1. **Contain before you fix.** Stop the bleeding however you can — roll back traffic, turn off the affected path, throttle — and preserve the evidence first. Logs and dashboards from the moments before the change are the things you'll wish you had later.
2. **Branch from the released tag, not from the tip of the main branch.** The branch may contain work that was never reviewed or released. A hotfix carries one change with one purpose; no "while we're here" refactors.
3. **Keep the guardrails, shorten the wait.** Tests, server-side validation and the smoke suite still run. What changes is the scheduling: a named reviewer, a fast lane through the pipeline, and an explicit auto-tag so the hotfix is traceable later. Skipping validation under pressure is exactly when you ship a second incident.
4. **Smoke-test the path that failed, then watch.** A generic green smoke suite isn't enough. The acceptance criteria are the symptom disappearing and the relevant error rate returning to normal, observed after the deploy — not the pipeline finishing.
5. **Write the incident note while it's fresh.** Timeline, cause, fix, and a follow-up ticket. The hotfix buys time; it isn't the final answer.

What worked: branching from the release tag kept unreleased work out of a panicked deploy; keeping the pipeline guardrails meant hotfixes didn't create a new class of failure; and the severity gate stopped every important-looking bug from claiming the emergency lane.

What didn't: one early hotfix picked up an unrelated change that was sitting on the branch — after that, "one change only" became a hard rule. A fix that needed a schema change couldn't be rolled back cleanly, which is the practical reason migrations stayed additive. And follow-up tickets rotted unless someone owned them: the regression test or guardrail that would have caught the failure never landed, so the same class of bug came back.

The leadership side is deciding who calls the severity, who drives the fix, and who communicates. The person in the middle of debugging shouldn't also be the one updating everyone.

## Decision 5: smaller images as pipeline hygiene

Builds used multi-stage images with only the runtime packages and artifacts in the final layer. Images went from gigabytes to hundreds of megabytes, and builds got faster as a side effect.

What worked: less to pull, less to scan, less to store, and a smaller attack surface. Faster image builds meant the train's pipelines finished sooner, which made the weekly window feel less like a bottleneck.

What didn't: multi-stage builds are harder to debug when something is missing at runtime — the tool you need to inspect the failure is often the tool you deliberately left out. Keeping a separate debug variant (not shipped) is worth the small extra effort.

## The human part

As the technical lead on a small team, most of the work around this process wasn't tooling. It was design and code reviews, deciding what was safe to put on the train, and explaining why the unglamorous rules existed. Leadership in that context is mostly explaining trade-offs clearly when everyone is tired — and being willing to say "this one waits for next week".

A lesson that stuck: release discipline matters more than release speed. A team can ship quickly and still be frightened of deploys; a team with a predictable train, reversible changes and a boring rollback can ship calmly.

## What I'd do differently

- **Define the emergency lane from day one**, with a lighter but explicit review path.
- **Track cleanup of additive migrations** as real work with a deadline, not a someday task.
- **Make state changes as reversible as code.** A traffic-shift rollback is only half a story if the data moved with it.
- **Release gates based on SLOs, not just checks.** Green plus elevated error rate should stop a train the same way a failed test does.
- **Publish the release-evidence trail** — what was watched, for how long, and what would have stopped the train — so the next person doesn't have to learn the ritual by rumour.

## Rules of thumb

- Prefer a predictable cadence over deploy-on-demand; define the exception path explicitly.
- Make migrations additive and destructive changes backup-first; schedule the cleanup.
- Validate before apply, smoke-test after, and never treat green as healthy.
- Keep the previous revision warm: rollback should be a traffic shift, not a project.
- Shrink images for speed and safety, but keep a way to debug the result.
- Boring is a feature. The best rollback is the one nobody has to think about.
