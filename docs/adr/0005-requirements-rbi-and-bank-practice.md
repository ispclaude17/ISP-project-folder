# 0005. Requirements are RBI minimum plus general bank practice

Status: accepted, 2026-12-19. Supersedes the single required-documents table in `01-Intake-agent`.

## Context
The agent is not for one bank. The RBI KYC Direction sets a legal minimum. Banks add more. Research: `docs/research/kyc-documents-by-entity-type.md`.

## Decision
- Required means RBI minimum plus general bank practice, per entity type: sole proprietorship, partnership firm, LLP, private limited company, OPC. HUF, trust, society and cooperative come later. Adding a type is a data change.
- Each requirement is "all of" or "at least N of" a set, tagged `RBI` or `bank`. Every person (proprietor, partner, director, signatory) also needs an identity document and a personal PAN or Form 60.
- The applicant may mark a requirement not applicable, with a fixed reason code. The declaration is recorded and passed on. A requirement tagged `RBI` is only waived through its legal alternative.
- LLP is tagged `bank` throughout: the RBI text read names no LLP list.
- The requirement table is a placeholder until a real bank checklist is available. The data file states that RBI paragraph numbers must be checked against the RBI PDF.

## Consequences
GST is no longer required for every business, which corrects the plan: for a sole proprietor it is one option in an "any two" list.
