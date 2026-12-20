# 03: The AI wording

**What to build:** The model writes a short opening and closing around the fixed slots of a Letter. It sees only the outcome, never the reason, business name, address or the applicant's email; code inserts the facts. Code screens the finished text, and the fixed template is used if the model fails, is refused, is over its own daily cap, or breaks a rule. The model has its own daily cap.

**Blocked by:** 01: A Letter for every Decision, recorded in the Outbox

**Status:** ready-for-agent

- [x] The model's request contains only the outcome and fixed instructions; a test proves no reason, business name, address or email reaches it
- [x] The finished Letter always contains the business name, outcome and reason exactly as the Decision gives them, in the fixed places
- [x] If the model's text contains anything on the forbidden list, adds a fact, or is too long, the fixed template is used instead
- [x] A model failure, timeout, refusal or daily-cap hit gives the fixed template and a reason code, and the Letter is still sent
- [x] The model has its own daily cap counter, separate from the other agents, and its name is a setting
- [x] The real client is tested only against a fake; no key is ever written to a file or log
- [x] The Workspace shows whether a Letter used the model's wording or the fixed template

Notes from building it:
- The model's wording is checked by code before use: no business name, no repeat of the reason, no digits, links, addresses or markup, a short single passage, no internal detail (the same screen as the fixed wording), and nothing that contradicts the outcome (for example "approved" in a rejection). Any failure gives the fixed template with a reason code (DAILY_CAP, MODEL_ERROR, MODEL_TIMEOUT, MODEL_REFUSED, MODEL_REJECTED).
- The real client (`AnthropicWords`) is tested only against a fake SDK client. It has not been run against the real model, so how natural its wording reads is unknown; it needs ANTHROPIC_API_KEY. It has its own cap (`letter_take_call`, default 300 a day, LETTER_DAILY_CALL_CAP) and its model is LETTER_MODEL.
- The demo stack uses the model for wording only when ANTHROPIC_API_KEY is set; otherwise every Letter uses the fixed template and the Workspace says so.
- `07-letters.sql` gained `wording`, `wording_note` and the cap table, so a project that already ran an earlier version of it needs the old `letters` table dropped first.
