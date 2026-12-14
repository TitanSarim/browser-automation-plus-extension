import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_TMP = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_TMP.name) / "test.db")
os.environ["JOBS_DRY_RUN"] = "true"
from sqlmodel import SQLModel, Session, select
from app.database import engine
from app.models import ApplicationEvent, Job, JobConfig, Profile
from app import agent_state as ag
from app.jobs import apply_queue, apply_recovery, cv_templates, discovery

class PipelineTests(unittest.TestCase):
    def setUp(self):
        SQLModel.metadata.drop_all(engine)
        SQLModel.metadata.create_all(engine)
        ag.STATE.update(queue=[], inflight=None, history=[], events=[], kill_switch=False)
        self.cv = Path(_TMP.name) / "cv.pdf"
        self.cv.write_bytes(b"test fixture")
        with Session(engine) as s:
            s.add(JobConfig(id=1, daily_apply_cap=2))
            s.add(Profile(id=1))
            for i in range(1, 4):
                s.add(Job(id=i, status="queued", url=f"https://www.linkedin.com/jobs/view/{i}", tailored_pdf_path=str(self.cv)))
            s.commit()

    def dispatch(self):
        with Session(engine) as s:
            return apply_queue.requeue_queued_jobs(s)

    def test_cv_response_allows_unicode_filenames(self):
        from app.routes.jobs_routes import _job_pdf_response

        path = self.cv.with_name("CV \u2014 Gulf.pdf")
        path.write_bytes(self.cv.read_bytes())
        response = _job_pdf_response(str(path), "CV")
        self.assertIn("filename*=utf-8''CV%20%E2%80%94%20Gulf.pdf", response.headers["content-disposition"])

    def test_mark_applied_records_a_manual_submission_without_queueing(self):
        from app.routes.jobs_routes import mark_applied

        with Session(engine) as session:
            job = session.get(Job, 1)
            job.status, job.error = "needs_review", "submission_unconfirmed"
            session.commit()
            self.assertTrue(mark_applied(1, session)["ok"])
            applied_at = session.get(Job, 1).applied_at
            self.assertTrue(mark_applied(1, session)["ok"])
            self.assertEqual(session.get(Job, 1).applied_at, applied_at)
            self.assertIsNone(session.get(Job, 1).error)
            self.assertEqual(session.get(Job, 1).status, "applied")
            self.assertIsNotNone(applied_at)
            event = session.exec(select(ApplicationEvent).where(ApplicationEvent.job_id == 1)).one()
            self.assertEqual(event.action, "manual_mark_applied")
            self.assertFalse(mark_applied(2, session)["ok"])
            self.assertEqual(session.get(Job, 2).status, "queued")
            self.assertFalse(mark_applied(404, session)["ok"])
        self.assertEqual(ag.snapshot()["queue_length"], 0)

    def test_cycle_reads_full_description_then_reviews_below_cutoff_candidate(self):
        from app.jobs import scheduler

        description = "Build .NET and SQL Server services. " * 130 + "Required: React."
        with Session(engine) as session:
            config = session.get(JobConfig, 1)
            config.min_match_score = 50
            for job in session.exec(select(Job)):
                job.status = "skipped"
            session.add(Job(id=10, title="DotNet Developer", source="bayt", apply_channel="bayt",
                            url="https://www.bayt.com/en/qatar/jobs/dotnet-developer-123456/",
                            match_score=43))
            session.commit()

        def inspect_description(job_id, **kwargs):
            self.assertEqual(job_id, 10)
            job = self.job(job_id)
            self.assertTrue(job.description_verified)
            self.assertEqual(job.description, description)
            return {"ok": True, "approved": False}

        with (patch.object(scheduler.job_details, "read_description", return_value=(description, "")) as read,
              patch.object(scheduler.reviewer, "review_job", side_effect=inspect_description) as review):
            result = scheduler.run_cycle()
        self.assertFalse(result["approved"])
        read.assert_called_once()
        review.assert_called_once()
        self.assertEqual(ag.snapshot()["queue_length"], 0)

    def test_posts_and_email_only_leads_have_no_apply_plan(self):
        post = Job(source="li_posts", url="https://www.linkedin.com/posts/example")
        email = Job(apply_channel="email", url="https://example.com/jobs/123")
        self.assertIsNone(apply_queue.resolve_apply_plan(post))
        self.assertIsNone(apply_queue.resolve_apply_plan(email))

        with Session(engine) as session:
            first = session.get(Job, 1)
            first.source = "li_posts"
            session.commit()
        self.assertEqual(self.dispatch()["dispatched"], 1)
        self.assertEqual(self.job(1).status, "skipped")
        self.assertEqual(ag.next_command()["payload"]["job_id"], 2)

    def job(self, jid=1):
        with Session(engine) as s:
            return s.get(Job, jid)

    def test_only_one_job_and_cycle_preserves_active(self):
        self.assertEqual(self.dispatch()["dispatched"], 1)
        nav = ag.next_command()
        self.dispatch()
        self.assertEqual(ag.next_command()["id"], nav["id"])
        self.assertEqual(apply_queue.job_ids_in_agent_queue(), {1})
        self.assertEqual(self.job().status, "applying")
        self.assertEqual(self.job(2).status, "queued")

    def test_gulf_job_keeps_legacy_cv_out_of_browser_queue(self):
        from pypdf import PdfWriter

        old_cv = PdfWriter()
        old_cv.add_blank_page(width=595, height=842)
        old_cv.write(self.cv)
        with Session(engine) as s:
            job = s.get(Job, 1)
            job.country = "Saudi Arabia"
            s.add(job)
            s.commit()
        self.assertEqual(self.dispatch()["job_id"], 2)
        self.assertEqual(self.job(1).status, "prepared")
        self.assertEqual(self.job(1).error, "gulf_cv_needs_preparation")

    def test_gulf_template_routes_by_job_location(self):
        for country, location in (("Saudi Arabia", ""), ("UAE", ""), ("Qatar", ""),
                                  ("Kuwait", ""), ("Oman", ""), ("Bahrain", ""), ("", "Dubai")):
            with self.subTest(country=country, location=location):
                self.assertEqual(cv_templates.job_cv_template("reference_pdf", country, location), "gulf")
        self.assertEqual(cv_templates.job_cv_template("reference_pdf", "United Kingdom", "London"), "reference_pdf")

    def test_next_job_after_confirmed_result(self):
        self.dispatch()
        ag.ack(ag.next_command()["id"], result={"url": "ok"})
        ag.ack(ag.next_command()["id"], result={"status": "applied"})
        self.assertEqual(self.job().status, "applied")
        self.assertEqual(self.dispatch()["job_id"], 2)

    def test_navigation_failure_cancels_paired_apply(self):
        self.dispatch()
        ag.ack(ag.next_command()["id"], error="navigation_failed")
        self.assertEqual(self.job().status, "needs_review")
        self.assertEqual(ag.snapshot()["queue_length"], 0)

    def test_dry_run_is_not_retried(self):
        self.dispatch()
        ag.ack(ag.next_command()["id"], result={})
        ag.ack(ag.next_command()["id"], result={"status": "ready_to_submit"})
        self.assertEqual(self.job().status, "dry_run_ready")
        self.assertEqual(self.dispatch()["job_id"], 2)

    def test_restart_preserves_uncertain_outcome(self):
        self.dispatch()
        with Session(engine) as s:
            self.assertEqual(apply_queue.recover_interrupted_jobs(s), 1)
        self.assertEqual(self.job().status, "needs_review")

    def test_stale_ack_cannot_update_job(self):
        self.dispatch()
        cmd = ag.next_command()
        self.assertFalse(ag.ack(cmd["id"] + 1, result={"status": "applied"})["ok"])
        self.assertEqual(self.job().status, "applying")

    def test_timeout_drops_paired_commands(self):
        self.dispatch()
        ag.next_command()["started_at"] = "2020-01-01T00:00:00+00:00"
        with patch.object(apply_recovery, "advise") as advise:
            self.assertIsNone(ag.next_command())
            self.assertEqual(advise.call_args.args[1], "command_timeout")
        self.assertEqual(self.job().status, "needs_review")
        self.assertEqual(ag.snapshot()["queue_length"], 0)

    def test_verification_hands_off_without_model_or_retry(self):
        self.dispatch()
        nav = ag.next_command()
        with patch.object(apply_recovery, "advise") as advise:
            ag.ack(nav["id"], error="Error: platform_verification_required")
            advise.assert_not_called()
        self.assertIn("Complete the site's verification", self.job().error)
        self.assertEqual(ag.snapshot()["queue_length"], 0)

    def test_stalled_form_records_grounded_model_advice(self):
        self.dispatch()
        ag.ack(ag.next_command()["id"], result={})
        cmd = ag.next_command()
        with patch.object(apply_recovery.ollama_client, "chat", return_value="inspect_resume") as chat:
            with patch.object(apply_recovery.threading.Thread, "start", lambda thread: thread.run()):
                ag.ack(cmd["id"], result={"status": "needs_review", "reason": "continue_disabled",
                                           "log": [{"field_value": "do not send this to the model"}]})
        self.assertNotIn("field_value", chat.call_args.args[0])
        self.assertEqual(chat.call_args.kwargs["timeout"], 8.0)
        self.assertIn("assigned CV", self.job().error)
        with Session(engine) as session:
            event = session.exec(select(ApplicationEvent).where(ApplicationEvent.action == "recovery_advice")).one()
            self.assertEqual(event.command_id, str(cmd["id"]))
            self.assertTrue(event.reason.startswith("ollama:"))

    def test_kill_switch_does_not_claim_work(self):
        self.dispatch()
        ag.STATE["kill_switch"] = True
        self.assertIsNone(ag.next_command())

    def test_missing_cv_is_visible(self):
        self.cv.unlink()
        self.assertEqual(self.dispatch()["dispatched"], 0)
        self.assertEqual(self.job().error, "prepared_cv_missing")

    def test_applied_job_cannot_be_enqueued(self):
        job = self.job()
        job.status = "applied"
        self.assertEqual(apply_queue.enqueue_apply(job), [])

    def test_discovery_small_batch_and_persistent_cooldown(self):
        with Session(engine) as s:
            for j in s.exec(select(Job)).all():
                s.delete(j)
            s.commit()
        with tempfile.TemporaryDirectory() as tmp, patch("app.config.DATA_DIR", Path(tmp)), patch.object(discovery.fetcher, "search", return_value=[]) as search:
            self.assertTrue(discovery.fetch_jobs(["linkedin"])["ok"])
            self.assertEqual(discovery.fetch_jobs(["linkedin"])["reason"], "cooldown")
            self.assertEqual(search.call_count, 1)

    def test_restriction_stops_search_for_hour(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.config.DATA_DIR", Path(tmp)), patch.object(discovery.fetcher, "search", side_effect=RuntimeError("429")):
            result = discovery.fetch_jobs(["linkedin"])
            self.assertFalse(result["ok"])
            self.assertEqual(discovery.fetch_jobs(["linkedin"])["reason"], "cooldown")

    def test_daily_cap_blocks_dispatch(self):
        from datetime import datetime, timezone
        with Session(engine) as session:
            for jid in (2, 3):
                job = session.get(Job, jid)
                job.status, job.applied_at = "applied", datetime.now(timezone.utc)
                session.add(job)
            session.commit()
        self.assertEqual(self.dispatch()["reason"], "daily_cap")

    def test_outcomes_are_durable(self):
        from app.models import ApplicationEvent
        self.dispatch()
        ag.ack(ag.next_command()["id"], error="navigation_failed")
        with Session(engine) as session:
            events = session.exec(select(ApplicationEvent)).all()
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0].job_id, 1)

    def test_retry_backoff_does_not_spin(self):
        self.dispatch()
        ag.ack(ag.next_command()["id"], error="navigation_timeout")
        self.assertEqual(self.job().status, "queued")
        self.assertEqual(self.dispatch()["job_id"], 2)

    def test_preserve_source_preferences(self):
        from app.jobs.service import get_config
        with Session(engine) as session:
            cfg = session.get(JobConfig, 1)
            cfg.sources_json = '["linkedin"]'
            session.add(cfg)
            session.commit()
            self.assertEqual(get_config(session).sources_json, '["linkedin"]')

    def test_generated_metrics_require_evidence(self):
        from app.jobs.artifacts import _grounded_generation
        with patch("app.ollama_client.chat", return_value="Improved results by 20%"):
            from app.ollama_client import OllamaError
            with self.assertRaises(OllamaError):
                _grounded_generation("write", "facts only", "Built a Python API")

    def test_atomic_dispatch_under_concurrency(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.dispatch(), range(4)))
        self.assertEqual(sum(r.get("dispatched", 0) for r in results), 1)
        self.assertEqual(len(apply_queue.job_ids_in_agent_queue()), 1)

if __name__ == "__main__":
    unittest.main()
