# Job automation completion plan

Aim: local profile-grounded discovery → ranking → CV and cover letter → one browser application → verified outcome. Chrome extension owns DOM actions; Ollama owns language tasks.

## P0 — reliable application execution
- Replace batch command flooding with a durable job backlog and one active job.
- Do not reset in-flight work on scheduled cycles. Atomic navigation/apply commands, bound tab, unique IDs.
- Track dispatched work and unknown submission outcomes across restarts. Never blindly retry an uncertain submission.
- Verify confirmation before Applied; dry-run completion is its own state.
- Upload the assigned CV; stop visibly for required facts, login or verification.

## P1 — paced discovery
- One randomized source/title/country per discovery tick; at most five results.
- Persist a shared cooldown; no server-plus-browser duplicate search.
- Pause on platform restrictions and while applications are active.

## P1 — local model and CV quality
- Benchmark installed models on grounded form answers; inspect memory limits.
- Bound model context/output and serialize inference. Remove GPT provider configuration.
- Use generated summary in the actual default CV, retaining factual work history.

## P2 — validation and visibility
- Regression tests for queue ownership, caps, restart recovery, stale acknowledgements and discovery pacing.
- Frontend build, extension syntax checks, local model smoke test and artifact check.
- Live site validation requires the refreshed extension and a logged-in session; report exactly what was verified.

## Findings from the initial review
- Scheduler clears live work and refills dozens of jobs every cycle.
- Manual prep may enqueue twice; command IDs restart at 1.
- Navigation and apply can select different tabs; navigation acknowledges before page load.
- Autonomous SmartApply resumes operate outside queue ownership.
- LinkedIn skips file inputs; submit clicks are reported as success without confirmation.
- Search expands title/country combinations and posts search duplicates server and browser work.
- LaTeX CV ignores generated summary. Cloud GPT settings are unused.
- Generic external ATS support exists but is unconditionally blocked by enqueue helpers.
- This folder has no Git metadata and no existing automated test suite.

## LinkedIn acceptance follow-up

- Job 1 reached page 4 of 4 and stopped at Submit application in dry-run.
- The final rerun automatically attached the assigned CV through the LinkedIn resume chooser, verified the filename on the application review page, and recorded dry_run_ready. No application was submitted.
- The updated Citylink CV is two pages with extractable text. The one-page cover letter uses model-selected evidence from the candidate profile. The posting requires specialized mobile experience that the profile only partially documents.

## December 12 live verification

- Restarted the API in dry-run mode with automatic cycles disabled. Chrome reconnected, and the job CV downloads for jobs 51 and 52 matched the original-style two-page PDF byte for byte.
- Bayt job 51, Software Developer, stopped at Easy Apply because the posting exposed no separate review form.
- Naukrigulf job 52, Team Yamama Full Stack Developer, exposed an Arabic Easy Apply button with no separate dialog. The extension now recognizes that label, and the regression test verifies it stops before clicking when the review form is absent. Chrome needs an extension reload to use the updated code.
- The Indeed test posting still displayed a verification interstitial. LinkedIn displayed Easy Apply on the checked posting without a verification prompt at the job-page stage.
- Bayt and Naukrigulf still need a live acceptance test on a posting that exposes a separate review form. No new application was submitted in these checks.

## Recovery follow-up

- Re-ran jobs 47, 51, and 52 in Chrome, one at a time, with the original two-page CV assigned and submission disabled. Indeed stopped at verification. Bayt and Naukrigulf stopped before an Apply action with no separate review form.
- Reproduced a stale navigation title when switching from Indeed to Bayt. The extension now waits for the current navigation before checking its challenge title. Chrome needs an extension reload for this change.
- Stalled forms now receive bounded local Ollama guidance through a predefined list of next checks. The advice is recorded under the same command ID. A local Ollama smoke test returned a valid next check. Verification and potentially immediate submission are handled without model inference.

## Follow-up after Chrome verification and reload

- Indeed job 47 presented a new verification screen. The extension now reuses an open Indeed job tab by matching its host and exact posting ID, so a verified tab can be resumed without a refresh. Challenge detection remains active.
- Bayt job 53 led to the employer's separate Workable application form. The user authorized filling it. The original two-page PDF finished uploading, and the form has contact details, a cover letter, and the confirmed screening answers. Expected salary and acceptance of a three-month contract are still required.
- Naukrigulf job 54 showed an Apply control without a separately identifiable review step. No application was sent.
