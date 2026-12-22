# 0012. One analyst approves a rule

Status: accepted, 2026-12-22.

## Context
A medium or high risk rule needed two different analysts, and nobody could approve a rule their own case had produced. The demo has one person acting as analyst, so such rules could never be approved.

## Decision
Any one analyst can approve any pending rule, including one that came from their own cases or that they drafted.

## Consequences
There is no second pair of eyes on a rule. The other guards stay: a reason is required, the replay over stored Runs can block approval, conflicting rules are refused, and every change makes a version naming who did it. A bank using this for real should bring the second approver back.
