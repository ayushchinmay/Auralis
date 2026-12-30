from unittest import TestCase
from unittest.mock import Mock, patch

from skyfall import settings_pages, system_status as status, voice
from skyfall.annotations import TaskBadge


GIB = 1 << 30


class StatusTests(TestCase):
    def test_capacity_conditions_are_exact_and_closed(self):
        words = voice.vocabulary(False, ask=True, browser="named")
        for phrase, command in status.CHECKS.items():
            self.assertEqual(words[phrase], command)
            self.assertTrue(status.conditional(command))
            self.assertIsNone(status.request(command))
            for suffix in (" and close tabs", " then delete files", " in Edge", "\n"):
                self.assertIsNone(status.conditional(command + suffix))
        ram = status.conditional("If RAM usage is above 80%, check Edge tab memory usage.")
        self.assertEqual(ram.browser, "Edge")
        self.assertFalse(ram.evaluate(status.Capacity("ram", 100, 20, 200))[0])
        self.assertTrue(ram.evaluate(status.Capacity("ram", 100, 19, 200))[0])
        self.assertIsNone(ram.evaluate(None))
        self.assertIsNone(ram.evaluate(status.Capacity("disk", 100, 0)))
        for unit, factor in (("GB", 10**9), ("GiB", GIB)):
            free = status.conditional(f"If available RAM is below 4 {unit} check Chrome tab memory usage")
            self.assertFalse(free.evaluate(status.Capacity("ram", 8*GIB, 4*factor))[0])
            match, summary = free.evaluate(status.Capacity("ram", 8*GIB, 4*factor-1))
            self.assertTrue(match)
            self.assertIn("just below 4", summary)
        for text in ("if ram usage is above 100% check chrome tab memory usage",
                     "if free ram is below 4 GB open windows storage settings",
                     "if free disk space is below 10 GB open storage sense",
                     "if free disk space is below 10 GB open windows storage settings on D:",
                     "if ram usage is above 80% start Chrome", None):
            self.assertIsNone(status.conditional(text))

    def test_closed_questions_do_not_capture_navigation_or_paths(self):
        for kind, phrases in status.QUESTIONS.items():
            for phrase in phrases:
                self.assertEqual(status.request("Please " + phrase.upper() + "?"), kind)
                self.assertIsNone(settings_pages.request(phrase))
                self.assertIsNone(status.request(phrase + " then empty the bin"))
        for text in (None, "Where can I check how much RAM I have?", "how much ram do i have in chrome",
                     "how much disk space is free on D:", "how much ram is free\n", "free up disk space",
                     "how much space is left on \\\\host\\share", "how much ram do i have??"):
            self.assertIsNone(status.request(text))
        for mode in ("named", "puzzle"):
            grammar = voice.vocabulary(False, ask=True, browser=mode)
            for phrase in status.SPOKEN:
                self.assertEqual(grammar[phrase], phrase)

    def test_gpu_sample_and_model_limit_are_separate(self):
        config = {"hardware": {"vram_mib": 6144, "vram_reserve_mib": 512}}
        with patch.object(status.os, "name", "nt"), patch("skyfall.startup.vram_monitor") as monitor:
            monitor.return_value.__enter__.return_value = lambda: (6 * GIB, 5 * GIB)
            sample = status.read("vram")
            monitor.assert_called_once_with(include_total=True)
            self.assertEqual(sample, status.Capacity("vram", 6 * GIB, 5 * GIB))
            title, detail = sample.describe(config)
            self.assertEqual(title, "NVIDIA video memory")
            self.assertIn("5.0 GiB available out of 6.0 GiB", detail)
            self.assertIn("4.5 GiB for new model", detail)
            badge = TaskBadge(Mock())
            with patch.object(badge, "_queue") as queue:
                badge.capacity((12, 55), sample)
                queue.assert_called_once_with("task 12 1 1 capacity 55 vram 50 60 0")
            for reading in (None, lambda: None, lambda: (5, 6)):
                monitor.return_value.__enter__.return_value = reading
                self.assertIsNone(status.read("vram"))
        for free, expected in [(8 * GIB, "5.5"), (GIB // 4, "0.0"), (5 * GIB - 1, "4.4")]:
            detail = status.Capacity("vram", 8 * GIB, free).describe(config)[1]
            self.assertIn(f"Up to {expected} GiB", detail)

    def test_installed_and_usable_are_distinct(self):
        def memory(ptr):
            value = ptr._obj
            self.assertEqual(value.length, 64)
            value.total, value.available = 31 * GIB, 10 * GIB
            return True

        def installed(ptr):
            ptr._obj.value = 32 * GIB // 1024
            return True

        api = Mock()
        api.GlobalMemoryStatusEx.side_effect = memory
        api.GetPhysicallyInstalledSystemMemory.side_effect = installed
        sample = status._read(api, "ram")
        self.assertEqual(sample, status.Capacity("ram", 31 * GIB, 10 * GIB, 32 * GIB))
        for part in ("32.0 GiB installed", "31.0 GiB usable", "10.0 GiB available", "21.0 GiB in use"):
            self.assertIn(part, sample.describe()[1])
        api.GetPhysicallyInstalledSystemMemory.side_effect = None
        api.GetPhysicallyInstalledSystemMemory.return_value = False
        self.assertIn("Installed capacity unavailable", status._read(api, "ram").describe()[1])
        api.GetDiskFreeSpaceExW.assert_not_called()

    def test_disk_only_checks_fixed_windows_volume_and_account_quota(self):
        def root(buf, size):
            buf.value = "E:\\Windows"
            return len(buf.value)

        def disk(path, free, total, other):
            self.assertEqual(path.value, "E:\\")
            self.assertIsNone(other)
            free._obj.value = 0
            total._obj.value = 200 * GIB
            return True

        api = Mock()
        api.GetSystemWindowsDirectoryW.side_effect = root
        api.GetDriveTypeW.return_value = 4
        self.assertIsNone(status._read(api, "disk"))
        api.GetDiskFreeSpaceExW.assert_not_called()
        api.GetDriveTypeW.return_value = 3
        api.GetDiskFreeSpaceExW.side_effect = disk
        self.assertEqual(status._read(api, "disk"), status.Capacity("disk", 200 * GIB, 0))
        api.GlobalMemoryStatusEx.assert_not_called()

    def test_bad_samples_and_overlay_messages(self):
        for fields in (("ram", 0, 0), ("disk", 100, 101), ("ram", 100, 5, 99), ("disk", 100, 1, 2),
                       ("ram", 42, -1), ("gpu", 7, 0), ("ram", 100, False)):
            with self.assertRaises(ValueError):
                status.Capacity(*fields)
        sample = status.Capacity("ram", 31 * GIB, 10 * GIB, 32 * GIB)
        badge = TaskBadge(Mock())
        with patch.object(badge, "_queue") as queue:
            badge.capacity((0, -1), sample)
            badge.capacity((1, 2), "private")
            badge.capacity((True, 2), sample)
            queue.assert_not_called()
            badge.capacity((12, 55), sample)
            queue.assert_called_once_with("task 12 1 1 capacity 55 ram 100 310 320")
