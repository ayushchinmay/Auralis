"""Offline checks. All paths, filesystem handles and drive responses are fake."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch
import stat

from skyfall import model_storage as storage
from skyfall.ollama import ProbeError


class ModelStorage(TestCase):
    def setUp(self):
        self.env = {"USERPROFILE": r"C:\FixtureProfiles\Test"}
        self.enterContext(patch.object(storage, "os", SimpleNamespace(name="nt", environ=self.env)))
        self.api = Mock()
        self.files = Mock(OPEN_EXISTING=3)
        self.native = self.enterContext(patch.object(storage, "_native", return_value=(self.api, self.files)))
        self.device = r"\Device\HarddiskVolume8"
        self.api.QueryDosDeviceW.side_effect = self.query
        self.api.GetDriveTypeW.return_value = 3
        self.api.GetFileAttributesW.return_value = stat.FILE_ATTRIBUTE_DIRECTORY
        self.api.GetDiskFreeSpaceExW.side_effect = self.capacity
        self.free = 10 * 1024**3
        self.opened = []
        self.files.CreateFile.side_effect = self.directory
        self.files.CloseHandle.side_effect = self.opened.remove
        self.addCleanup(lambda: self.assertEqual(self.opened, []))

    def query(self, name, device, size):
        device.value = self.device
        return len(self.device) + 1

    def directory(self, name, access, share, security, creation, flags, template):
        self.assertEqual((access, share, creation, flags), (0, 3, self.files.OPEN_EXISTING, 0x02200000))
        self.opened.append(name)
        return name

    def capacity(self, root, available, total, free):
        self.assertIsNone(total)
        self.assertIsNone(free)
        available._obj.value = self.free
        return 1

    def denied(self):
        with self.assertRaisesRegex(ProbeError, "^disk_unknown$"):
            storage.free_disk()

    def test_profile_store_uses_caller_available_bytes_and_resamples(self):
        self.assertEqual(storage.free_disk(), self.free)
        base = r"C:\FixtureProfiles\Test\.ollama\models"
        self.assertEqual(self.api.GetFileAttributesW.call_args_list,
                         [call(r"C:\FixtureProfiles"), call(r"C:\FixtureProfiles\Test"), call(r"C:\FixtureProfiles\Test\.ollama"),
                          call(base), call(base + r"\blobs"), call(base + r"\manifests")])
        self.assertEqual(self.api.GetDiskFreeSpaceExW.call_args.args[0], "C:\\")
        self.free = 0
        self.assertEqual(storage.free_disk(), 0)

    def test_custom_drive_can_be_missing_without_creating_any_folder(self):
        self.env["OLLAMA_MODELS"] = r"D:\Model data\New\Store"
        self.files.CreateFile.side_effect = [r"D:\Model data", FileNotFoundError()]
        self.opened.append(r"D:\Model data")
        self.assertEqual(storage.free_disk(), self.free)
        self.assertEqual(self.files.CreateFile.call_count, 2)
        self.api.GetDriveTypeW.assert_called_once_with("D:\\")
        self.assertEqual(self.api.GetDiskFreeSpaceExW.call_args.args[0], "D:\\")

    def test_unsafe_names_declined_before_windows_calls(self):
        for path in (r"\\host\share\store", r"\\?\C:\models", r"\\.\GLOBALROOT\Device\path",
                     r"\rooted", "D:models", "relative", r"C:\data\..\store", r"C:\data\con.txt",
                     r"C:\data\name:stream", r"C:\data.\store", r"C:\data \store", "C:\\bad\x00name"):
            self.env["OLLAMA_MODELS"] = path
            self.denied()
        self.env.clear()
        self.denied()
        self.native.assert_not_called()

    def test_mapped_and_substituted_devices_never_open_a_path(self):
        for self.device in (r"\Device\Mup\host\share", r"\??\C:\Folder", r"\Device\LanmanRedirector", ""):
            self.denied()
        self.api.GetDriveTypeW.assert_not_called()
        self.files.CreateFile.assert_not_called()
        self.api.GetDiskFreeSpaceExW.assert_not_called()

    def test_fixed_drive_only(self):
        for kind in (0, 1, 2, 4, 5, 6):
            self.api.GetDriveTypeW.return_value = kind
            self.denied()
        self.files.CreateFile.assert_not_called()
        self.api.GetDiskFreeSpaceExW.assert_not_called()

    def test_reparse_parent_store_or_data_directories_stop_before_descending(self):
        self.env["OLLAMA_MODELS"] = r"D:\data\models"
        paths = [r"D:\data", r"D:\data\models", r"D:\data\models\blobs", r"D:\data\models\manifests"]
        for i, path in enumerate(paths):
            self.api.GetFileAttributesW.reset_mock()
            self.api.GetFileAttributesW.side_effect = [stat.FILE_ATTRIBUTE_DIRECTORY] * i + [
                stat.FILE_ATTRIBUTE_DIRECTORY | stat.FILE_ATTRIBUTE_REPARSE_POINT]
            self.denied()
            self.assertEqual(self.api.GetFileAttributesW.call_args_list, list(map(call, paths[:i+1])))
            self.assertFalse(self.opened, path)
        self.api.GetDiskFreeSpaceExW.assert_not_called()

    def test_ordinary_file_failed_attribute_read_denied_handle_or_capacity(self):
        for attrs in (stat.FILE_ATTRIBUTE_NORMAL, -1):
            self.api.GetFileAttributesW.return_value = attrs
            self.denied()
        self.files.CreateFile.side_effect = PermissionError()
        self.denied()
        self.api.GetDiskFreeSpaceExW.assert_not_called()
        self.api.GetFileAttributesW.return_value = stat.FILE_ATTRIBUTE_DIRECTORY
        self.files.CreateFile.side_effect = self.directory
        self.api.GetDiskFreeSpaceExW.side_effect = None
        self.api.GetDiskFreeSpaceExW.return_value = 0
        self.denied()

    def test_unsupported_host(self):
        storage.os.name = "posix"
        self.denied()
        self.native.assert_not_called()
