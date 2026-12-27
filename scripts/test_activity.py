from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from collections import Counter
from xml.etree import ElementTree
import activity as app


def hit(subject, sha, login=app.OWNER, private=False):
    return {"commit": {"message": subject, "author": {"date": "2026-12-02T02:00:00Z"}},
            "author": {"login": login}, "repository": {"private": private}, "sha": sha}


class ActivityTests(unittest.TestCase):
    def test_public_only_and_pagination(self):
        def get(path, **params):
            if path.endswith("/repos"):
                repo = {"private": False, "owner": {"login": app.OWNER}, "language": "Python"}
                if params["page"] == 1:
                    return [repo]*100
                return [dict(repo, private=True), dict(repo, language=None)]
            self.assertIn("is:public", params["q"])
            if path == "search/commits":
                return {"items": [hit("secret", "s", private=True),
                                  hit("bot", "b", "github-actions[bot]"),
                                  hit(app.BOT_MESSAGE, "a"), hit("first\nbody", "1"),
                                  hit("dup", "1"), hit("second", "2"),
                                  hit("third", "3"), hit("fourth", "4")]}
            return {"total_count": {"is:open": 1, "is:merged": 2, "is:unmerged": 3}[params["q"].split()[-1]]}
        languages, commits, counts = app.collect(get)
        self.assertEqual(languages, {"Python": 100, "Unclassified": 1})
        self.assertEqual(commits, [("DEC 01", title) for title in ("first", "second", "third")])
        self.assertEqual(counts, [1, 2, 3])

    def test_idempotence_and_escaping(self):
        data = (Counter({"C#": 12, "A&B": 4, "Go": 2, "C": 1, "HTML": 1}),
                [("DEC 23", "<script>&" + "W"*120)], [12, 123, 0])
        with TemporaryDirectory() as tmp:
            original = app.render(data, app.ROOT / "assets")
            for path, value in original.items():
                self.assertNotIn("<script>", value)
                (Path(tmp) / path.name).write_text(value)
            again = app.render(data, Path(tmp))
            for path, value in original.items():
                self.assertEqual(value, again[Path(tmp) / path.name])
            self.assertIn("Other 2", original[app.ROOT / "assets/activity-repositories.svg"])

    def test_empty(self):
        for svg in app.render((Counter(), [], [0, 0, 0]), app.ROOT / "assets").values():
            ElementTree.fromstring(svg)
            self.assertNotIn("NaN", svg)

class LayoutTests(unittest.TestCase):
    def test_layouts_match_sources(self):
        from card_layout import ASSETS, SKILLS, layouts
        for group, keys in (("skills", SKILLS), ("activity", ("repositories", "commits", "pulls"))):
            cards = [(ASSETS / f"{group}-{key}.svg").read_text() for key in keys]
            for name, svg in layouts(group, cards).items():
                self.assertEqual((ASSETS / name).read_text(), svg)
                self.assertIn("assets/" + name, (app.ROOT / "README.md").read_text())
                root = ElementTree.fromstring(svg)
                self.assertEqual(len(root), len(cards))
                ids = [el.get("id") for el in root.iter() if el.get("id")]
                self.assertEqual(len(ids), len(set(ids)))
                for el in root.iter():
                    for ref in el.get("aria-labelledby", "").split():
                        self.assertIn(ref, ids)
