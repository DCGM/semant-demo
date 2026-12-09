# PR review and merge policy

For human developers and AI coding agents reviewing a pull request, responding to feedback,
or re-reviewing changes. The goal is to establish that a change is correct, safe and ready
to merge, not to pursue every possible improvement. Keep review cycles short without
compromising quality. This guide complements [CONTRIBUTING.md](../CONTRIBUTING.md), including
its testing contract and merge requirements, and implements [#662](https://github.com/DCGM/semant-demo/issues/662).

## 1. Review findings and verdict

Distinguish two categories in every review:

- **Must fix:** Correctness bugs, security issues, significant regressions, missing essential
  tests or other problems that genuinely prevent merging.
- **Can fix:** Nonessential improvements, refactoring, cleanup, style or additional tests
  not needed to establish correctness.

**Request changes** if any Must fix findings remain. **Approve** if there are only Can fix
findings or none. Can fix findings must never block approval or merging. Assess the
change against its issue, existing contracts and the relevant
[testing contract](../CONTRIBUTING.md#4-testing-contract).
Further relevant aspects to review may include for example: 
- alignment with application use cases
- code and logical complexity considering the "value of the functionality"
- computational and memory efficiency 
- deploy, code, documentation, and test maintanance burnen
- does a more elegant or simpler option exist?
- Consider that app complexity will incur "future costs".

## 2. Review format

Use a concise, structured overall review and selective inline code threads.

The overall review must:

- Give an overall assessment and explicit verdict.
- Summarize all Must fix and Can fix findings, or say that there are none.
- Be understandable without reading every inline thread. Put architectural concerns
  and general feedback here.
- State relevant verification performed and its limitations; do not imply unrun checks passed.

Use inline threads for concrete, actionable, location-specific problems. Explain what is
wrong, why it matters and the expected behavior. Group related problems where practical;
avoid redundant threads, trivial suggestions and multiple comments on symptoms of the same
underlying problem.

Record worthwhile out-of-scope improvements as follow-up issues when appropriate. Do not
expand the PR or create an issue for every optional suggestion. Reviews must be
self-contained and actionable for humans and agents.

## 3. Addressing review feedback

The PR author is responsible for responding to each review thread:

| Outcome | Response |
| --- | --- |
| Fixed | Briefly explain the change, ideally referencing its commit, and resolve the thread. |
| Not implemented (Can fix) | Briefly explain why it was skipped and resolve the thread. Link or create a low-priority follow-up if it is worth tracking. |
| Disputed or unresolved (Must fix) | Explain the situation and leave the thread open for discussion. |

Resolving a thread means the author considers the concern addressed or the discussion
concluded; it does not mean the reviewer has verified the fix. The reviewer can reopen it
if necessary.

Once ready, summarize how the Must fix findings were addressed, ensure review threads
have been responded to appropriately, and explicitly request re-review. New commits or
vague statements such as "should be fixed" are not sufficient. For findings in the
overall review without inline threads, respond in the summary.

## 4. Re-review

Re-review is required after requested changes. Focus on verifying previous Must fix
findings, checking that the fixes did not introduce new bugs or significant regressions,
and ensuring the affected functionality still works.

Do not repeat the full original review or introduce another round of optional improvements.
Do not add new blocking requirements unless they concern a genuine defect. Once all
blocking findings are resolved, approve.

## 5. Approval and merging

| Review | Findings | Action |
| --- | --- | --- |
| Initial | None | Reviewer approves and merges. |
| Initial | Only Can fix | Reviewer approves; author decides whether to merge as-is or improve and request re-review. |
| Any | Must fix | Request changes; author fixes or discusses the findings and requests re-review. |
| Re-review | No Must fix remaining | Reviewer approves and merges. |

Before merging, CI must pass, the branch must be up to date, repository rules and required
approvals must be satisfied, and there must be no merge conflicts, blocking dependencies
or explicit merge deferral. Follow [CONTRIBUTING.md](../CONTRIBUTING.md#6-branching-review-and-merge).

The default outcome of a successful re-review is a merged PR. These actions describe the
responsibilities of authorized contributors, not a grant of permissions. Agents must
follow the [authorization rules](../AGENTS.md#authorization-and-safety): approval does
not authorize merging without explicit task authorization. If a merge is deferred or
not authorized, approve when appropriate and report that the PR is ready to merge.

Can fix findings and administrative cleanup must not trigger another mandatory review
cycle or block approval.
