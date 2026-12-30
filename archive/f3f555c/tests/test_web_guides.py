"""The user names the guide and each link. A page cannot choose the next operation."""
from unittest import TestCase
from urllib.parse import urlsplit

from skyfall import voice
from skyfall.web_guides import GUIDES, Guide, Page
from skyfall.websites import request


class DocumentationRequests(TestCase):
    def test_catalog_only_and_scoped(self):
        self.assertEqual(len(GUIDES), 11)
        for site in GUIDES:
            task = request(f"Please open the {site} documentation in Google Chrome.")
            self.assertEqual(task, Guide("chrome", site))
            self.assertEqual(task.count, 1)
            self.assertTrue(task.prefix.endswith("/"))
            current = request(f"In the {site} docs, follow Installation", "msedge.exe")
            self.assertEqual(current, Guide("msedge", site, ("Installation",), True))
            parsed = urlsplit(current.url)
            self.assertTrue(parsed.scheme == "https" and parsed.hostname and not
                            (parsed.query or parsed.fragment or parsed.username or parsed.port))
        self.assertEqual(request("Visit the FL Studio manual in Edge").site, "FL Studio")
        self.assertEqual(request("Open Photoshop docs in Edge").url, "https://helpx.adobe.com/photoshop/desktop.html")
        self.assertEqual(request("Open Visual Studio Code docs in Edge").url, "https://code.visualstudio.com/docs")
        self.assertEqual(request("Open Google Docs in Chrome").url, "https://docs.google.com/document/")
        self.assertIsNone(request("Open Python docs"))
        self.assertIsNone(request("Open Python docs in Edge", "chrome.exe"))
        self.assertIsNone(request("Open Python docs in Chrome", "Code.exe"))

    def test_scoped_route_requires_an_active_documentation_section(self):
        for host in ("docs.example.org/manual/v2.3/", "project-name.readthedocs.io/en/stable/",
                     "docs.example.com/", "docs.example.io/API/", "docs.example.dev/"):
            task = request(f"On {host}, follow Getting started then follow Keyboard shortcuts in Edge")
            self.assertTrue(task.scoped and task.current)
            self.assertEqual(task.count, 2)
            self.assertEqual(task.steps, ("Getting started", "Keyboard shortcuts"))
            self.assertEqual(task.prefix, "https://" + host)
            self.assertEqual(Page(task, "keys.html").url, task.prefix + "keys.html")
            self.assertTrue(task.instruction().startswith("guide scoped "))
            self.assertNotIn(host, repr(task))
            with self.assertRaises(ValueError):
                Guide("chrome", host, ("Intro",))
            for tail in ("../other", "/other", "account/", "api/private/keys", "logout-now",
                         "start.html?token=test", "guide.exe", "settings/profile", "reset-password"):
                with self.assertRaises(ValueError):
                    Page(task, tail)
        for bad in ("docs.google.com", "https://docs.example.org", "docs.example.org:443/docs",
                    "docs.example.org.evil.net", "docs.example.org@evil.net", "localhost", "docs.local",
                    "127.0.0.1", "docs.xn--name.org", "docs.example.org/login", "docs.example.org/../",
                    "docs.example.org//", "docs.example.org/secret?next=abc", "project.readthedocs.io/private",
                    "docs.example.org/%2e%2e", "docs.example.org/admin/", "docs.example.org/a/b/c/d/e/f/g/"):
            self.assertIsNone(request(f"On {bad}, follow Overview in Chrome"), bad)
        for text in ("Open docs.example.org", "On docs.example.org follow Sign in",
                     "On docs.example.org follow Tutorial then delete file",
                     "On docs.example.org follow One then follow Two then follow Three then follow Four"):
            self.assertIsNone(request(text, "chrome.exe"), text)

    def test_discovery_binds_one_goal_and_reserves_all_possible_visits(self):
        task = request("Open Python docs and find control flow in Chrome")
        self.assertTrue(task.discover)
        self.assertEqual((task.count, task.current, task.steps), (4, False, ("control flow",)))
        self.assertTrue(task.instruction().startswith("guide start "))
        for site in ("In the Python docs", "On docs.example.org/manual/"):
            task = request(site + ", find Keyboard shortcuts", "msedge.exe")
            self.assertTrue(task.discover and task.current)
            self.assertEqual(task.count, 3)
            self.assertTrue(task.instruction().startswith("guide seek "))
            with self.assertRaises(ValueError):
                Page(task, "private/keys.html")
            for phrase in ("", "password", "upload", "Keyboard then follow Tools", "one or two",
                           "run script", "Keyboard and find Downloads", "https://example.org"):
                self.assertIsNone(request(site + ", find " + phrase, "chrome.exe"), phrase)
        with self.assertRaises(ValueError):
            Guide("chrome", "Python", ("First", "Second"), discover=True)

    def test_named_sections_share_the_three_link_limit(self):
        task = request("Open Python docs then follow Tutorial then find Control flow in Chrome")
        self.assertEqual(task.via, ("Tutorial",))
        self.assertEqual(task.steps, ("Control flow",))
        self.assertEqual(task.count, 4)
        self.assertTrue(task.instruction().endswith(" 3 1"))
        for steps in ("follow User then follow User", "follow Login", "follow Password",
                      "follow One then follow Two then follow Three", "follow Document or Hardware",
                      "follow https://example.com", "follow Keyboard then delete file"):
            self.assertIsNone(request("On docs.example.org/, " + steps + " then find Calibration in Chrome"), steps)
        with self.assertRaises(ValueError):
            Guide("chrome", "Python", ("Reference",), via=("Tutorial",))

    def test_named_links_stay_local(self):
        task = request("Open Python docs and then follow the link to Tutorial, then open Control Flow Tools in Edge")
        self.assertEqual(task, Guide("msedge", "Python", ("Tutorial", "Control Flow Tools")))
        self.assertEqual(task.count, 3)
        self.assertNotIn("Tutorial", repr(task) + task.instruction() + task.url)
        self.assertEqual(Page(task, "tutorial/controlflow.html#for-statements").url,
                         "https://docs.python.org/3/tutorial/controlflow.html#for-statements")
        self.assertEqual(request("On the KiCad docs follow the link called Getting Started", "chrome.exe"),
                         Guide("chrome", "KiCad", ("Getting Started",), True))

    def test_reject_incomplete_sensitive_and_out_of_scope_requests(self):
        for text in ("Open Unknown docs", "Open Python docs then follow", "Open Python docsx",
                     "In the Python docs", "Open Python docs or Git docs", "Follow Python tutorial",
                     "Open Python docs then follow One then follow Two then follow Three then follow Four"):
            self.assertIsNone(request(text, "chrome.exe"), text)
        for term in ("password", "token", "access key", "user@example.com", "bank", "my notes", "downloads",
                     "login then enter", "notes then click", "notes and open GitHub", "Open Terminal", "x"*65,
                     "https://bad", "--new-window", "private", "submit", "notes in Firefox", "item\n",
                     "1-23-456", "notes in Brave", "run script"):
            self.assertIsNone(request("In the Git docs follow " + term, "msedge.exe"), term)

    def test_link_paths_cannot_choose_an_origin_or_pass_query_parameters(self):
        guide = Guide("chrome", "Python", ("Tutorial",))
        for tail in ("", "https://docs.python.org/3/", "//other", "/login", "@host", "file:///foo",
                     "../foo", "foo/../bar", "%2e%2e/bar", "docs?next=evil", "a#b:c", "a\n", "a\\b",
                     "guide.exe", "a.TXT", "a.zip", "foo/LOGIN", "Download.html", "logout/", "auth/callback",
                     "edit/123", "accounts/me", "admin#test", "a/"*13+"b", "a"*97, "é", None):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                Page(guide, tail)
        self.assertEqual(Page(guide, "v3.12/library/").url, guide.prefix + "v3.12/library/")
        with self.assertRaises(ValueError):
            Page(Guide("chrome", "Git"), "example")

    def test_spoken_forms_are_bounded_and_resolve_to_guides(self):
        for image in ("named", "chrome.exe", "msedge.exe", "puzzle"):
            terms = voice.vocabulary(False, ask=True, browser=image)
            self.assertTrue(voice.grammar_frame(terms))
            named = image in ("named", "puzzle")
            for phrase, text in voice.documentation_commands("named" if named else image).items():
                self.assertEqual(terms[phrase], text)
                self.assertIsInstance(request(text, None if named else image), Guide)
