# AI use disclosure: Project Tempo

CSCI 3509, Group 1 (Ali Taghizade, Emil Jafarov, Nuran Bayramov). This page covers two different things:
the AI that is part of the product, and the AI tools we used while building it.

## 1. AI inside the product

- **Models:** `qwen3.5:9b` (chat) and `bge-m3` (embeddings), run locally with Ollama on our own GPU. No user
  data is sent to an outside AI provider.
- **What the model does:** understands each chat message (intents, things that happened, lasting facts) and
  proposes what to change in the schedule and roughly when, with a reason for each change.
- **What code does, not the model:** exact times, overlap and break checks, deadlines, fixed events, the
  statistics in the Analyzer, and corrections when the model's text names a wrong day or time.
- **The user decides:** every AI plan is shown for review and changes the calendar only after the user approves
  it. Memories can be viewed and deleted by the user.

## 2. AI tools used to build the project

| Team member | Tool | Used for | How we checked it |
|---|---|---|---|
| Emil Jafarov | Claude (Anthropic) | AI service code and prompts, tests, live testing and fixes, presentation and docs | Reviewed changes, ran tests, tested the app with the real model |
| Ali Taghizade | Claude (Anthropic) | Frontend and backend code, debugging, tests | Reviewed changes, ran tests, tested the app in the browser |
| Nuran Bayramov | Claude (Anthropic) | Security and monitoring code, alert rules, runbooks, tests | Reviewed changes, ran tests, triggered test alerts |

## 3. What remained our own work

- The project idea, requirements, priorities and the proposal.
- Design decisions: a separate AI service, the language model proposing and code placing exact times, user
  approval before any change, the choice of model after comparing candidates on the same scenarios.
- Reviewing, testing and accepting or rejecting what the tools produced; every commit was made by a team member.

## 4. Responsibility

We are responsible for everything we submit. AI-generated code and text were treated like a draft from a
teammate: read, tested and changed where needed. The development tools only saw our source code and test
data (test accounts and made-up tasks), not real user data.
