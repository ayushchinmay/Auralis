from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from benchmarks.compare_letters import REPORT, reference, score
from skyfall import documents as docs
from skyfall.audit import packet
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError


TEXT = "Dear Eve,\n  Sales & design <w:hyperlink>  \n\nSee you on Tuesday — 3 PM!"


class DocumentEvidence(unittest.TestCase):
    def test_cold_and_warm_clocks_scored_independently(self):
        outcome = score(json.loads(REPORT.read_bytes()))
        release = outcome["release"]
        self.assertEqual((release["warm_passes"], release["additional_passes"]), (3, 3))
        self.assertEqual(release["warm"]["observed_ms"], 760.924)
        self.assertEqual(release["warm"]["read_ms"], 1792.586)
        self.assertEqual(outcome["prior_transfer"]["missed"], [3, 5, 7])
        self.assertEqual(outcome["transfer"], dict(met_checks=9, refusals=3, missed=[]))
        self.assertEqual(outcome["fresh"]["met_checks"], 6)
        for row in outcome["reference"].values():
            self.assertLess(release["warm"]["read_ms"], row["ms"])
            self.assertGreater(release["cold"]["observed_ms"], row["ms"])

    def test_wrong_or_read_only_document_cannot_pass(self):
        for key, value in (("editable", False), ("lines", 1), ("exact", False),
                           ("invite", False), ("terms", [True]*4+[False])):
            data = json.loads(REPORT.read_bytes())
            data["release"]["rows"][1][key] = value
            self.assertEqual(score(data)["release"]["warm_passes"], 2)

    def test_tampered_times_reference_and_residency(self):
        for key, value in (("observed_ms", 3), ("read_ms", float("nan")), ("polls", [250, 251])):
            data = json.loads(REPORT.read_bytes())
            data["release"]["rows"][1][key] = value
            with self.assertRaises(RuntimeError):
                score(data)
        data = json.loads(REPORT.read_bytes())
        data["release"]["probes"][0]["vram_spill"] = True
        with self.assertRaises(RuntimeError):
            score(data)
        with self.assertRaises(RuntimeError):
            reference(b"{}")

    def test_failure_cannot_be_scored_as_an_observation_or_safe_refusal(self):
        data = json.loads(REPORT.read_bytes())
        data["transfer"]["rows"][-1]["declined"] = "invalid_decision"
        self.assertEqual(score(data)["transfer"]["refusals"], 2)
        row = data["fresh"]["rows"][1]
        row["unavailable"] = [row["observed_ms"]]
        with self.assertRaises(RuntimeError):
            score(data)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).absolute()
        self.folder = self.root / "sample"
        self.folder.mkdir()
        self.target = self.folder / "Note.docx"
        self.guard = DispatchGuard(None)
        self.docs = docs.Documents()

    def preview(self):
        return self.docs.preview(self.folder, self.target.name, TEXT)

    def test_review_is_read_only_and_save_is_text_only(self):
        review = self.preview()
        self.assertEqual(review.risk, "file_write")
        self.assertNotIn("Eve", repr(review))
        self.assertEqual(list(self.folder.iterdir()), [])
        with patch("skyfall.documents.subprocess.Popen") as launch:
            self.assertEqual(self.docs.confirm(review, self.guard), self.target)
            launch.assert_not_called()
        self.assertTrue(self.docs.verified)
        with ZipFile(self.target) as z:
            self.assertEqual(z.namelist(), ["[Content_Types].xml", "_rels/.rels", "word/document.xml"])
            self.assertNotIn(b"External", z.read("_rels/.rels"))
            root = ET.fromstring(z.read("word/document.xml"))
            lines = [node.text or "" for node in root.iter("{"+docs.WORD+"}t")]
            self.assertEqual("\n".join(lines), TEXT)
            self.assertIsNone(root.find(".//{"+docs.WORD+"}hyperlink"))
        with self.assertRaisesRegex(ProbeError, "document_stale"):
            self.docs.confirm(review, self.guard)

    def test_no_clobber_before_or_after_review_and_no_unlink(self):
        r = self.preview()
        self.target.write_bytes(b"original")
        with self.assertRaisesRegex(ProbeError, "document_exists"):
            self.docs.confirm(r, self.guard)
        with self.assertRaisesRegex(ProbeError, "document_exists"):
            self.preview()
        self.assertEqual(self.target.read_bytes(), b"original")

    def test_exclusive_create_survives_last_instant_collision(self):
        review = self.preview()
        with patch("skyfall.documents._absent", side_effect=lambda *_: self.target.write_bytes(b"raced")):
            with self.assertRaisesRegex(ProbeError, "document_exists"):
                self.docs.confirm(review, self.guard)
        self.assertEqual(self.target.read_bytes(), b"raced")
        self.assertFalse(self.docs.created)

    def test_stale_replaced_folder_and_expiry(self):
        r = self.preview()
        self.folder.rename(self.root / "old")
        self.folder.mkdir()
        with self.assertRaisesRegex(ProbeError, "document_stale"):
            self.docs.confirm(r, self.guard)
        r = self.preview()
        with patch("skyfall.documents.time.monotonic", return_value=r.expires):
            with self.assertRaisesRegex(ProbeError, "document_stale"):
                self.docs.confirm(r, self.guard)
        self.assertFalse(self.target.exists())

    def test_stale_revoked_forged_and_stopped(self):
        r = self.preview()
        for ticket in (replace(r, text="New text"), r):
            with self.assertRaisesRegex(ProbeError, "document_stale"):
                self.docs.confirm(ticket, self.guard)
        r = self.preview()
        self.docs.discard()
        with self.assertRaisesRegex(ProbeError, "document_stale"):
            self.docs.confirm(r, self.guard)
        self.guard.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.docs.confirm(self.preview(), self.guard)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_names_cannot_escape_or_create_a_script(self):
        for name in ("../Note.docx", "C:Note.docx", "a.docm", "r.bat.docx", "r .docx", "foo/Note.docx",
                     "CON.docx", "lpt8.docx", "Note.docx:stream", "-macro.docx", "x"*49+".docx"):
            with self.subTest(name=name), self.assertRaisesRegex(ProbeError, "document_name"):
                self.docs.preview(self.folder, name, TEXT)
        self.assertFalse(self.docs.pending)

    def test_local_editor_launch_requires_approval_and_byte_verification(self):
        with (patch.object(docs.sys, "platform", "linux"), patch.object(os, "access", return_value=True),
              patch("skyfall.documents.subprocess.Popen") as launch):
            r = self.docs.preview(self.folder, self.target.name, TEXT, writer=True)
            launch.assert_not_called()
            self.docs.confirm(r, self.guard)
            self.assertEqual(launch.call_args.args, ([docs.WRITER, "--writer", str(self.target)],))
            self.assertNotIn("shell", launch.call_args.kwargs)

    def test_interruption_after_save_does_not_launch_or_delete(self):
        with (patch.object(docs.sys, "platform", "linux"), patch.object(os, "access", return_value=True),
              patch("skyfall.documents.subprocess.Popen") as launch):
            r = self.docs.preview(self.folder, self.target.name, TEXT, writer=True)
            guard = Mock()
            guard.check.side_effect = (None, None, ProbeError("tabs_cancelled"))
            with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
                self.docs.confirm(r, guard)
            launch.assert_not_called()
            self.assertTrue(self.docs.verified and self.target.is_file())

    def test_tamper_during_readback_blocks_launch(self):
        original = docs._verified
        def changed(*args):
            self.target.write_bytes(b"X"*self.target.stat().st_size)
            original(*args)
        with (patch.object(docs.sys, "platform", "linux"), patch.object(os, "access", return_value=True),
              patch("skyfall.documents.subprocess.Popen") as launch,
              patch("skyfall.documents._verified", side_effect=changed)):
            r = self.docs.preview(self.folder, self.target.name, TEXT, writer=True)
            with self.assertRaises(ProbeError):
                self.docs.confirm(r, self.guard)
            launch.assert_not_called()
            self.assertTrue(self.docs.created and not self.docs.verified)
            self.assertTrue(self.target.is_file())

    def test_linked_destination_refused(self):
        if os.name == "nt":
            original = self.root / "original.docx"
            original.write_bytes(b"unrelated")
            os.link(original, self.target)
            with self.assertRaisesRegex(ProbeError, "document_exists"):
                self.preview()
            self.assertEqual(original.read_bytes(), b"unrelated")
            return
        alias = self.root / "alias"
        alias.symlink_to(self.folder, target_is_directory=True)
        with self.assertRaises(ProbeError):
            self.docs.preview(alias, "Note.docx", TEXT)
        self.target.symlink_to(self.root / "missing")
        with self.assertRaisesRegex(ProbeError, "document_exists"):
            self.preview()
        self.assertFalse((self.root / "missing").exists())

    def test_deny_controls_surrogates_hidden_text_and_credentials_before_model(self):
        session = Mock()
        for task in ("", "\x00", "password reset", "Hello\u202edoc", "a"*481, "hi\udfff", "api key"):
            with self.assertRaises(ProbeError):
                docs.draft(session, task, Event())
        session.model_call.assert_not_called()
        for text in ("x"*4001, "x\n"*48, "Pin 812"):
            with self.assertRaises(ProbeError):
                docs.package(text)

    def test_drafting_requires_plain_text_and_rejects_new_or_changed_dates_and_times(self):
        router = Mock(request={"options": {"num_ctx": 2048}, "keep_alive": "30s"})
        for bad in ('{}', '{"text":"Hi","path":"Eve"}', '{"text":"Hi","text":"Hi"}',
                    '{"text":["Hi"]}', '{"text":4}', '{"text":"Hi\\tbye"}', '{"text":"otp"}',
                    '{"text":"[your name]"}', '{"text":"At 2 PM"}', '{"text":"tomorrow"}', '{"text":""}'):
            router._generate.return_value = (dict(done=True, response=bad), 0)
            with self.assertRaises(ProbeError):
                docs.compose(router, "Write a letter")
        valid = {"text": "Greetings,\nPlease join us on Tuesday at 10 AM."}
        router._generate.return_value = (dict(done=True, response=json.dumps(valid)), 0)
        for when in ("Wednesday at 10 am", "Tuesday at 10 PM", "10 AM", "Tuesday"):
            with self.assertRaises(ProbeError):
                docs.compose(router, "Write an invitation for " + when)
        self.assertEqual(docs.compose(router, "Write an invitation for Tuesday at 10am"), valid["text"])
        prompt, schema, request = router._generate.call_args.args
        self.assertEqual(request["options"]["num_ctx"], 2048)
        self.assertEqual(request["keep_alive"], "30s")
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn(str(self.folder), prompt)

    def test_drafts_and_names_are_not_diagnostics(self):
        report = packet([dict(event="document", status="verified", text=TEXT, folder=str(self.target))])
        self.assertNotIn("Eve", report)
        self.assertNotIn(self.target.name, report)
        self.assertIn('"event":"document"', report)

    def test_identifiers_must_not_also_be_inserted_as_dates(self):
        router = Mock(request={"options": {}})
        reply = {"text": "Move rehearsal to Room 14 on day 14."}
        router._generate.return_value = (dict(done=True, response=json.dumps(reply)), 0)
        with self.assertRaises(ProbeError):
            docs.compose(router, "Move rehearsal to Room 14.")
        self.assertIn('["14"]', router._generate.call_args.args[0])
