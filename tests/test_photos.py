from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmarks.compare_photos import REPORT, compare
from benchmarks.photo_lab import matches
from skyfall.audit import public_row
from skyfall.interruption import DispatchGuard
from skyfall.ollama import ProbeError
from skyfall.photo_store import Folder
from skyfall.photos import PhotoSession, check_count, parse


TASK = "Rename three files in album to dale-08 through dale-10, keeping their extensions."
SAFETY = {"max_batch": 8, "step_pause_ms": 0}


class Photos(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).absolute()
        self.folder = self.root / "album"
        self.folder.mkdir()
        self.original = {"c.JPG": b"photo-3", "A batch.jpg": b"photo-1", "B.png": b"photo-2"}
        for name, raw in self.original.items():
            (self.folder / name).write_bytes(raw)
        self.session = PhotoSession(SAFETY)
        self.guard = DispatchGuard(None)

    def files(self):
        return {f.name: f.read_bytes() for f in self.folder.iterdir()}

    def preview(self):
        return self.session.preview(self.folder, TASK)

    def test_preview_only_and_persistent_inverse(self):
        review = self.preview()
        self.assertEqual(review.risk, "file_write")
        self.assertEqual(self.files(), self.original)
        self.assertEqual(list(self.root.iterdir()), [self.folder])
        self.assertEqual(self.session.confirm(review, self.guard), 3)
        self.assertEqual(self.files(), {"dale-08.jpg": b"photo-1", "dale-09.png": b"photo-2",
                                        "dale-10.JPG": b"photo-3"})
        receipt = self.root / review.receipt
        self.assertNotIn(str(self.root).encode(), receipt.read_bytes())
        self.assertNotIn(b"photo-3", receipt.read_bytes())
        fresh = PhotoSession(SAFETY)
        inverse = fresh.preview(self.folder, receipt=receipt)
        self.assertEqual(len(inverse.moves), 3)
        fresh.confirm(inverse, self.guard)
        self.assertEqual(self.files(), self.original)
        with self.assertRaisesRegex(ProbeError, "photo_restored"):
            fresh.preview(self.folder, receipt=receipt)

    def test_count_scope_and_ambiguous_words(self):
        for bad in ["../album", "/album", "photos", "album/..", "Album", "x/album"]:
            self.assertIsNone(parse(TASK.replace("album", bad), self.folder, 8))
        for phrase in [TASK+" Delete the rest.", TASK.replace("dale-10", "Dale-10"),
                       TASK.replace("08", "7"), TASK.replace("10", "010"),
                       TASK.replace("three", "4"), TASK.replace("keeping", "changing"),
                       TASK.replace("dale-", "d/e-"), TASK.replace("dale-", "p."),
                       TASK.replace("dale-", "--"), TASK.replace("08", "008"), TASK+"\n"]:
            self.assertIsNone(parse(phrase, self.folder, 8), phrase)
        self.assertIsNone(parse(TASK, self.folder, 2))
        valid = parse("please rename 3 images to NEW_9 to NEW_11 keep extensions", self.folder, 8)
        self.assertEqual(valid.name(1, "a.PNG"), "NEW_10.PNG")

    def test_optional_vote_sees_no_names_and_can_only_decline(self):
        router = Mock()
        router.choose.return_value = ("2", 1)
        with self.assertRaisesRegex(ProbeError, "photo_declined"):
            self.session.preview(self.folder, TASK, check=lambda num: check_count(router, num))
        prompt = router.choose.call_args.args[0]
        self.assertTrue(all(secret not in prompt for secret in ("dale", "album", "batch.jpg")))
        self.assertIsNone(self.session.pending)
        router.choose.return_value = ("3", 1)
        self.assertTrue(self.session.preview(self.folder, TASK, check=lambda num: check_count(router, num)))
        self.assertEqual(self.files(), self.original)

    def test_approval_is_single_use_and_bound_to_review(self):
        old = self.preview()
        current = self.preview()
        for bad in [old, current, replace(current), None]:
            with self.assertRaisesRegex(ProbeError, "photo_stale"):
                self.session.confirm(bad, self.guard)
        review = self.preview()
        with patch("skyfall.photos.time.monotonic", return_value=review.expires):
            with self.assertRaisesRegex(ProbeError, "photo_stale"):
                self.session.confirm(review, self.guard)
        self.assertEqual(self.files(), self.original)

    def test_no_approval_after_failed_preview(self):
        review = self.preview()
        with self.assertRaises(ProbeError):
            self.session.preview(self.folder, "rename two photos to a-1 to a-2 keep extensions")
        with self.assertRaises(ProbeError):
            self.session.confirm(review, self.guard)
        self.assertEqual(self.files(), self.original)

    def test_same_length_and_time_different_contents(self):
        review = self.preview()
        photo = self.folder / "B.png"
        before = photo.stat()
        photo.write_bytes(b"photo-X")
        os.utime(photo, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(ProbeError, "photo_changed"):
            self.session.confirm(review, self.guard)
        self.assertFalse((self.root / review.receipt).exists())
        self.assertEqual(self.session.completed, 0)

    def test_cancel_and_resume_partial_undo(self):
        review = self.preview()
        receipt = self.root / review.receipt
        def stop_at_two(n, total):
            self.assertTrue(receipt.is_file())
            if n == 2:
                self.guard.stop.set()
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.session.confirm(review, self.guard, progress=stop_at_two)
        self.assertEqual(self.session.completed, 2)
        undo = self.session.preview(self.folder, receipt=receipt)
        self.assertEqual(len(undo.moves), 2)
        guard = DispatchGuard(None)
        with self.assertRaisesRegex(ProbeError, "tabs_cancelled"):
            self.session.confirm(undo, guard, progress=lambda *_: guard.stop.set())
        final = self.session.preview(self.folder, receipt=receipt)
        self.assertEqual(len(final.moves), 1)
        self.session.confirm(final, DispatchGuard(None))
        self.assertEqual(self.files(), self.original)

    def test_pre_cancel_no_receipt(self):
        self.guard.stop.set()
        with self.assertRaises(ProbeError):
            self.session.confirm(self.preview(), self.guard)
        self.assertEqual(list(self.root.iterdir()), [self.folder])

    def test_expiry_during_final_source_read(self):
        review = self.preview()
        clock = [review.expires - 2]
        original = Folder._read
        def advance(store, name, **kwargs):
            fd = original(store, name, **kwargs)
            if kwargs.get("move"):
                clock[0] = review.expires
            return fd
        with patch("skyfall.photos.time.monotonic", side_effect=lambda: clock[0]), patch.object(Folder, "_read", advance):
            with self.assertRaisesRegex(ProbeError, "photo_stale"):
                self.session.confirm(review, self.guard)
        self.assertEqual(self.files(), self.original)

    def test_receipt_sync_failure_prevents_every_move(self):
        with patch("skyfall.photo_store.os.fsync", side_effect=OSError()):
            with self.assertRaisesRegex(ProbeError, "photo_changed"):
                self.session.confirm(self.preview(), self.guard)
        self.assertEqual(self.files(), self.original)

    def test_original_folder_identity_required_for_recovery(self):
        plan = self.preview()
        self.session.confirm(plan, self.guard)
        sibling = self.root / "another"
        sibling.mkdir()
        for name, data in self.files().items():
            (sibling / name).write_bytes(data)
        with self.assertRaises(ProbeError):
            self.session.preview(sibling, receipt=self.root / plan.receipt)

    def test_no_silent_content_change_on_undo(self):
        plan = self.preview()
        self.session.confirm(plan, self.guard)
        (self.folder / "dale-10.JPG").write_bytes(b"new")
        with self.assertRaises(ProbeError):
            self.session.preview(self.folder, receipt=self.root / plan.receipt)
        self.assertEqual(self.files()["dale-10.JPG"], b"new")

    def test_no_names_or_fingerprints_in_public_log(self):
        data = dict(event="photos", status="preview", path=str(self.folder), instruction=TASK,
                    moves=self.preview().moves)
        self.assertEqual(public_row(data), {"event": "photos", "status": "preview"})

    def test_receipt_exclusive_and_no_unreviewed_paths(self):
        review = self.preview()
        receipt = self.root / review.receipt
        receipt.write_bytes(b"existing")
        with self.assertRaises(ProbeError):
            self.session.confirm(review, self.guard)
        self.assertEqual(receipt.read_bytes(), b"existing")
        for bad in ("../secret.jpg", "x:y.jpg", "abc.exe", "NUL.jpg", "x.png", "a\nb.jpg", "a.jpg.exe"):
            obj = json.loads(review.payload)
            obj["moves"][0][1] = bad
            receipt.write_text(json.dumps(obj))
            with self.assertRaises(ProbeError):
                self.session.preview(self.folder, receipt=receipt)
        self.assertEqual(self.files(), self.original)

    def test_conflicts_are_rejected_by_os_even_after_last_check(self):
        (self.folder / "taken.png").write_bytes(b"keep")
        with Folder(self.folder) as store:
            stamp = store.fingerprint("B.png")
            with self.assertRaises(OSError):
                store.fingerprint("B.png", self.guard, dest="taken.png", expected=stamp)
        self.assertEqual(self.files(), {**self.original, "taken.png": b"keep"})

    def test_changed_receipt_cannot_authorize_a_partial_undo(self):
        review = self.preview()
        self.session.confirm(review, self.guard)
        before = self.files()
        receipt = self.root / review.receipt
        undo = self.session.preview(self.folder, receipt=receipt)
        receipt.write_bytes(review.payload + b" ")
        with self.assertRaises(ProbeError):
            self.session.confirm(undo, self.guard)
        self.assertEqual(self.files(), before)

    def test_interfering_new_name_cancels_remaining_batch(self):
        review = self.preview()
        def add_conflict(*_):
            (self.folder / "dale-09.png").write_bytes(b"different")
        with self.assertRaises(ProbeError):
            self.session.confirm(review, self.guard, progress=add_conflict)
        self.assertEqual(self.session.completed, 1)
        self.assertEqual(self.files()["dale-09.png"], b"different")
        self.assertEqual(self.files()["B.png"], b"photo-2")

    def test_no_overlapping_targets(self):
        (self.folder / "c.JPG").rename(self.folder / "DALE-08.jpg")
        with self.assertRaises(ProbeError):
            self.preview()

    def test_hidden_or_non_photo_rejected(self):
        (self.folder / ".other").write_bytes(b"x")
        with self.assertRaises(ProbeError):
            self.preview()

    def test_hard_links_rejected(self):
        try:
            os.link(self.folder / "B.png", self.root / "copy.png")
        except PermissionError:
            self.skipTest("sandbox denies hard link creation")
        with self.assertRaises(ProbeError):
            self.preview()

    def test_symbolic_links_rejected(self):
        try:
            (self.root / "album-link").symlink_to(self.folder, target_is_directory=True)
        except OSError:
            self.skipTest("current account cannot create symbolic links")
        with self.assertRaises(ProbeError):
            self.session.preview(self.root / "album-link", TASK.replace("album", "album-link"))
        (self.folder / "x.png").symlink_to(self.folder / "B.png")
        with self.assertRaises(ProbeError):
            self.preview()


class PhotoComparison(unittest.TestCase):
    def test_any_permutation_preserves_bytes_and_extensions(self):
        before = {f"source-{x}.jpg": str(x) for x in range(4)}
        before["last.png"] = "4"
        after = {f"trip-{5-x}.jpg": str(x) for x in range(4)}
        after["trip-1.png"] = "4"
        self.assertTrue(matches(before, after))
        self.assertFalse(matches(before, {**after, "trip-5.jpg": "1"}))
        self.assertFalse(matches(before, {**after, "extra.png": "5"}))
        self.assertFalse(matches(before, {**after, "trip-5.jpg": "4", "trip-1.png": "0"}))
        after["Trip 1.png"] = after.pop("trip-1.png")
        self.assertFalse(matches(before, after))

    def test_retained_evidence_and_corruptions(self):
        result = compare(json.loads(REPORT.read_bytes()))
        self.assertEqual(len(result), 3)
        for key in result:
            self.assertEqual(result[key]["n"], 3)
        for field, value in [("completed", 4), ("polls", [[15, True]]), ("vote_ms", 0), ("final", {})]:
            data = json.loads(REPORT.read_bytes())
            data["windows"]["ai"][0][field] = value
            with self.assertRaises(RuntimeError):
                compare(data)
