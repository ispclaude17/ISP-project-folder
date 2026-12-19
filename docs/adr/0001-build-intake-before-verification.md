# 0001. Build Intake before Verification

Status: accepted, 2026-12-19. Supersedes the build order in `planning/documents/06-How-we-will-build-it` and the project plan.

## Context
The plan built Verification first because it holds the safety rules and can run from a hand-made record. The team chose to start with Intake.

## Decision
Intake is stage 1 and Verification stage 2. The application record is the contract between them. Intake defines it, using the fields Verification needs from `02-Verification-agent`.

## Consequences
Verification can still be built from a hand-made record, so the two stay independently useful. Safety rules owned by Verification (only code writes "verified") are respected by Intake from day one: the record carries no status.
