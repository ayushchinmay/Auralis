"""Checks for web destinations and evidence. No live browser needed here."""
from threading import Event
import unittest
from unittest.mock import Mock, patch

from skyfall.agent import Agent, parse, Step
from skyfall.ollama import ModelStop
from skyfall.runner import Launcher
from skyfall.web_navigation import canonical, requested_url, navigate


class WebTests(unittest.TestCase):
    def test_only_exact_user_destination_can_leave_the_device(self):
        self.assertEqual(requested_url('Please visit Example.org/docs.', 'https://example.org/docs'),
                         'https://example.org/docs')
        self.assertEqual(requested_url('Go to bbc.co.uk', 'bbc.co.uk'), 'https://bbc.co.uk/')
        for proposal in ('example.org', 'evil.test/docs', 'example.org/docs/more', 'org/docs',
                         'example.org/DOCS', 'http://example.org/docs'):
            self.assertIsNone(requested_url('Please visit example.org/docs', proposal))
        self.assertIsNone(requested_url('Open https://example.org@evil.test', 'evil.test'))
        self.assertIsNone(requested_url('Visit example.org/?token=hidden', 'example.org'))

    def test_reject_ambiguous_or_unsafe_destinations(self):
        for value in ('', 'https://', 'file:///C:/test', 'mailto:user@example.org', 'app.exe --option',
                      '127.0.0.1', 'localhost', '//example.org', 'example.org:80', 'javascript:alert(1)',
                      'https://example.org@other.test', 'user:password@example.org', 'example.org?token=x',
                      'example.org/../test', 'example.org/%2f', 'example.org\\other', 'example.org#anchor',
                      'example.org\n', 'example..org', 'http://example.org', 'example.org and type hello',
                      'example.org/;quit', 'example.org:443', 'exa_mple.org', 'example.org/""'):
            with self.subTest(value=value):
                self.assertIsNone(canonical(value))

    def test_one_dispatch_waits_for_address_evidence(self):
        host, launch = Mock(), Mock()
        host.request.side_effect = [dict(status="pending"), dict(status="ok", hwnd=82), dict(hwnd=82)]
        result = navigate(host, "https://example.org/", Event(), launch=launch)
        self.assertEqual(result["status"], "ok")
        launch.assert_called_once_with("https://example.org/")
        self.assertEqual(host.request.call_args_list[0].args[0], "address")

    def test_focus_change_or_stop_never_proves_success(self):
        host, launch, stop = Mock(), Mock(), Event()
        stop.set()
        self.assertNotEqual(navigate(host, 'https://example.org/', stop, launch=launch)["status"], "ok")
        launch.assert_not_called()
        stop.clear()
        host.request.side_effect = [dict(status="ok", hwnd=11), dict(hwnd=22)]
        self.assertNotEqual(navigate(host, 'https://example.org/', stop, launch=launch)["status"], "ok")
        launch.assert_called_once()

    def test_model_may_not_follow_a_link_from_the_screen(self):
        host = Mock()
        agent = Agent(host)
        agent.predict = Mock(return_value='goto "https://bad.test"')
        with ModelStop() as stop, patch('skyfall.agent.navigate') as go:
            agent.run("Tell me about the layout", stop, lambda _: None)
            go.assert_not_called()
            self.assertFalse(agent.verified)

    def test_model_can_navigate_and_observe_again(self):
        self.assertEqual(parse('goto "example.org"', []), Step("goto", "example.org"))
        host = Mock()
        host.snapshot.return_value = dict(status="ok", hwnd=82, window="Example", elements=[])
        host.request.return_value = dict(hwnd=82)
        agent = Agent(host)
        agent.single_action = Mock(return_value=False)
        agent.predict = Mock(side_effect=['goto "example.org"', 'done "Finished"'])
        with ModelStop() as stop, patch('skyfall.agent.navigate', return_value=dict(status="ok", hwnd=82)) as go:
            result = agent.run("Go to example.org and find the first heading", stop, lambda _: None)
            go.assert_called_once_with(host, 'https://example.org/', stop.cancelled)
            host.snapshot.assert_called_once()
            self.assertFalse(agent.verified)
            self.assertIn('Additional work unverified',result)
            self.assertIn('example.org', result)

    def test_launcher_only_handles_complete_explicit_https_links(self):
        launch = Launcher(Mock())
        host = Mock()
        with patch("skyfall.runner.navigate", return_value=dict(status="ok", hwnd=11)) as go:
            self.assertTrue(launch.open(host, Event(), "https://example.org")[0])
            self.assertFalse(launch.open(host, Event(), "https://example.org and do more")[0])
            go.assert_called_once()
            host.request.assert_not_called()

    def test_final_readback_must_belong_to_the_same_window(self):
        for hwnd, expected in ((82, True), (83, False)):
            with self.subTest(hwnd=hwnd):
                host = Mock()
                host.request.return_value = dict(status="ok", hwnd=hwnd)
                agent = Agent(host)
                agent.predict = Mock(return_value='goto "example.org"')
                agent.single_action = Mock(return_value=True)
                with ModelStop() as stop, patch("skyfall.agent.navigate", return_value=dict(status="ok", hwnd=82)):
                    agent.run("Please visit example.org", stop, lambda _: None)
                self.assertEqual(agent.verified, expected)
                host.request.assert_called_once_with("address", value="https://example.org/")
                agent.predict.assert_called_once()

    def test_repeated_website_cannot_open_again(self):
        host = Mock()
        host.snapshot.return_value = dict(status="ok", hwnd=82, window="Example", elements=[])
        agent = Agent(host)
        agent.predict = Mock(side_effect=['goto "example.org"', 'goto "https://example.org/"'])
        agent.single_action = Mock(return_value=False)
        with ModelStop() as stop, patch("skyfall.agent.navigate", return_value=dict(status="ok", hwnd=82)) as go:
            agent.run("Go to example.org and follow a link", stop, lambda _: None)
        go.assert_called_once()
        self.assertFalse(agent.verified)

    def test_operating_system_dispatch_gets_one_literal_address(self):
        host = Mock()
        host.request.side_effect = [dict(status="ok", hwnd=5), dict(hwnd=5)]
        with patch("skyfall.web_navigation.os.startfile", create=True) as launch:
            result = navigate(host, "https://example.org/docs", Event())
            self.assertEqual(result["status"], "ok")
            launch.assert_called_once_with("https://example.org/docs")
