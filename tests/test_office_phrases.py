"""The local matcher may choose only a menu in the app named by the caller."""
from unittest import TestCase

from skyfall import editors, navigation, office_phrases, voice


CASES = {
    "winword": {
        "menuorientation": ("where to use landscape mode", "the page orientation", "how to choose portrait mode"),
        "menusize": ("where to change paper dimensions", "the paper size", "how to adjust the page size"),
        "menumargins": ("where to adjust the page margins", "the document margins"),
        "menucolumns": ("how to split text into columns", "text columns"),
        "menupagenumber": ("where to insert page numbers", "page numbering"),
        "menutopofpage": ("where to insert page numbers in the header",),
        "menubottomofpage": ("how to add page numbers in the footer",),
        "menutableofcontents": ("how to create a table of contents", "the list of document headings"),
        "menubullets": ("how to add bullet points", "bulleted list"),
        "menunumbering": ("how to create a numbered list", "list numbering"),
        "menushapes": ("the shapes gallery",),
    },
    "excel": {
        "menufreezepanes": ("where to keep rows visible", "where to keep the first row visible",
                            "how to keep the first column fixed while scrolling", "how to freeze the top row"),
        "menuconditionalformatting": ("where to highlight cells based on their values", "conditional formatting rules"),
        "menuhighlightcellsrules": ("where to highlight duplicate values", "duplicate values"),
        "menuformatastable": ("how to format data as a table", "table styles"),
        "menucellstyles": ("the cell styles gallery", "where to apply a cell style"),
        "menushapes": ("where to insert shapes",),
    },
    "powerpnt": {
        "menuslidesize": ("where to change slide dimensions", "how to adjust the slide aspect ratio"),
        "menulayout": ("the slide placeholder layout", "where to choose the slide layout"),
        "menuarrange": ("the object order",),
        "menualign": ("how to align objects",),
        "menurotate": ("how to rotate shapes",),
        "menushapes": ("where to add a shape",),
    },
    "pcbnew": {
        "viewer": ("the three dimensional preview", "the 3d board viewer", "where to view the board in three dimensions"),
        "stats": ("the number of vias", "how to count footprints", "how many components are on the board"),
        "hotkeys": ("the list of keyboard shortcuts", "where to find hotkeys"),
        "drc": ("design rule violations", "where to check design rules"),
        "board": ("board settings",),
        "page": ("sheet size",),
        "preferences": ("application preferences",),
    },
    "eeschema": {
        "simulator": ("the circuit simulation", "where to simulate a circuit", "the spice simulator"),
        "erc": ("the electrical rules checker", "where to check electrical rules"),
        "bus": ("bus syntax help",),
        "fields": ("the symbol fields table",),
        "page": ("where to change sheet size",),
        "preferences": ("editor preferences",),
    },
}


class OfficePhrases(TestCase):
    def test_each_route_round_trips_through_editor_catalog(self):
        for app, entries in CASES.items():
            for key, phrases in entries.items():
                title = editors.DESTINATIONS[app][key].title
                self.assertEqual(editors.plan("open " + title, app), ((app, key),))
                for phrase in phrases:
                    with self.subTest(app=app, phrase=phrase):
                        self.assertEqual(office_phrases.match(app, phrase), key)
                        question = "Show me " + phrase + " in " + editors.NAMES[app]
                        self.assertEqual(navigation.named_app(question), app)
                        self.assertEqual(navigation.plan(question, app + ".exe"), ((app, key),))

    def test_voice_requests_route_in_the_named_app(self):
        spoken = set(voice.purpose_commands().values())
        for app, label in editors.OFFICE.items():
            questions = [line for line in spoken if line.endswith(" in " + label)]
            self.assertTrue(questions)
            for question in questions:
                goal = question.removeprefix("Show me ").removesuffix(" in " + label).lower()
                if goal.startswith("where can i "):
                    goal = "where to " + goal.removeprefix("where can i ")
                expected = office_phrases.match(app, goal)
                self.assertIn(expected, CASES[app], question)
                self.assertEqual(navigation.plan(question, app + ".exe"), ((app, expected),), question)

    def test_partial_ambiguous_and_out_of_scope_goals_abstain(self):
        for app, phrase in (("word", "the page margins"), ("code", "keyboard shortcuts"),
                            ("eeschema", "design rule violations"), ("pcbnew", "the circuit simulation"),
                            ("excel", "the slide aspect ratio"), ("winword", "where to keep rows visible"),
                            (None, "the paper size"), ([], "the paper size")):
            self.assertIsNone(office_phrases.match(app, phrase))
        for app in CASES:
            for phrase in ("", None, [], "layout", "change", "size", "dimensions", "preview", "rules",
                           "paper", "where to", "how to use", "the", "the margins in word", "the margins\n",
                           "the  margins", "the Margins", "the margins and page size", "not the page margins",
                           "where to use landscape mode then save", "where to find the password",
                           "where to run the simulator", "how to execute a script", "delete the slide",
                           "change the paper size", "use landscape mode", "keep rows visible", "freeze rows",
                           "adjust the slide aspect ratio", "simulate the circuit", "insert page numbers",
                           "edit symbol fields", "run drc", "the circuit simulation or bus syntax"):
                self.assertIsNone(office_phrases.match(app, phrase), (app, phrase))
