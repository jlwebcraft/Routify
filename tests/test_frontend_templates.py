"""Static contract checks for the Phase 10 HTML/CSS presentation layer."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
REQUIRED_PAGES = {
    "index.html", "login.html", "register.html", "profile.html", "planner.html",
    "directory.html", "routes.html", "history.html", "favourites.html", "admin.html",
}
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
PROHIBITED = (
    "react", "next.js", "node.js", "flask", "fastapi", "django", "mongodb",
    "commuter_type", "civic issue reporting", "community reporting",
    "footpath condition monitoring", "accessibility scoring", "user ratings and reviews",
)


class TemplateParser(HTMLParser):
    """Small deterministic structural and label checker for authored templates."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.ids: set[str] = set()
        self.labels: set[str] = set()
        self.local_links: list[str] = []
        self.tags: list[str] = []
        self.scripts: list[dict[str, str | None]] = []
        self.body_page: str | None = None
        self.h1_count = 0
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        self.tags.append(tag)
        if tag == "h1":
            self.h1_count += 1
        if tag == "body":
            self.body_page = values.get("data-page")
        if tag == "script":
            self.scripts.append(values)
        if "id" in values and values["id"]:
            identifier = values["id"]
            if identifier in self.ids:
                self.errors.append(f"duplicate id: {identifier}")
            self.ids.add(identifier)
        if tag == "label" and values.get("for"):
            self.labels.add(values["for"] or "")
        if tag == "a" and values.get("href"):
            href = values["href"] or ""
            if not href.startswith(("https://", "http://", "mailto:", "#")):
                self.local_links.append(href)
        if tag not in VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_ELEMENTS:
            self.errors.append(f"void element has closing tag: {tag}")
            return
        if not self.stack:
            self.errors.append(f"unexpected closing tag: {tag}")
        elif self.stack[-1] != tag:
            self.errors.append(f"closing {tag} while {self.stack[-1]} is open")
            if tag in self.stack:
                while self.stack and self.stack[-1] != tag:
                    self.stack.pop()
                if self.stack:
                    self.stack.pop()
        else:
            self.stack.pop()


class FrontendTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pages = {path.name: path for path in FRONTEND.glob("*.html")}
        cls.source = "\n".join(path.read_text(encoding="utf-8") for path in cls.pages.values())
        cls.style_path = FRONTEND / "css" / "styles.css"
        cls.styles = cls.style_path.read_text(encoding="utf-8")

    def test_all_phase10_pages_and_shared_stylesheet_exist(self) -> None:
        self.assertEqual(set(self.pages), REQUIRED_PAGES)
        self.assertTrue(self.style_path.is_file())
        self.assertTrue((FRONTEND / "favicon.svg").is_file())
        for name, path in self.pages.items():
            markup = path.read_text(encoding="utf-8")
            with self.subTest(page=name):
                self.assertIn('href="favicon.svg"', markup)
                self.assertIn('class="brand-mark"', markup)
                self.assertNotIn("service integration pending", markup.lower())
                self.assertNotIn("api integration pending", markup.lower())
                self.assertNotIn("this phase 10 frontend", markup.lower())

    def test_each_page_has_valid_semantic_shell_and_local_links(self) -> None:
        for name, path in self.pages.items():
            with self.subTest(page=name):
                markup = path.read_text(encoding="utf-8")
                parser = TemplateParser()
                parser.feed(markup)
                parser.close()
                self.assertEqual(parser.errors, [], "; ".join(parser.errors))
                self.assertEqual(parser.stack, [], f"unclosed elements: {parser.stack}")
                self.assertEqual(parser.h1_count, 1)
                for landmark in ("header", "nav", "main", "footer"):
                    self.assertIn(landmark, parser.tags)
                self.assertIn('name="viewport"', markup)
                self.assertIn('href="css/styles.css"', markup)
                for link in parser.local_links:
                    target = (FRONTEND / link.split("#", 1)[0]).resolve()
                    self.assertTrue(target.is_file(), f"broken local link {link} in {name}")
                if name == "planner.html":
                    self.assertEqual(
                        parser.scripts,
                        [
                            {
                                "src": "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js",
                                "integrity": "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=",
                                "crossorigin": "",
                            },
                            {"type": "module", "src": "js/main.js"},
                        ],
                        f"unexpected script tags in {name}: {parser.scripts}",
                    )
                else:
                    self.assertEqual(parser.scripts, [{"type": "module", "src": "js/main.js"}],
                                     f"unexpected script tags in {name}: {parser.scripts}")
                self.assertTrue(parser.body_page, f"missing data-page on body in {name}")
                self.assertTrue((FRONTEND / "js" / "main.js").is_file())

    def test_labels_reference_existing_unique_controls(self) -> None:
        for name, path in self.pages.items():
            parser = TemplateParser()
            parser.feed(path.read_text(encoding="utf-8"))
            parser.close()
            with self.subTest(page=name):
                self.assertTrue(parser.labels.issubset(parser.ids),
                                f"labels reference missing ids: {parser.labels - parser.ids}")

    def test_headers_show_context_without_claiming_client_side_authorization(self) -> None:
        for name, path in self.pages.items():
            markup = path.read_text(encoding="utf-8")
            with self.subTest(page=name):
                if name == "admin.html":
                    self.assertIn("Administrator view", markup)
                    self.assertIn("administrator authorization", markup.lower())
                else:
                    self.assertIn("Commuter view", markup)
        self.assertIn("role labels are visual context only", (ROOT / "docs" / "FRONTEND_GUIDE.md").read_text(encoding="utf-8").lower())

    def test_registration_and_profile_match_account_contract(self) -> None:
        registration = self.pages["register.html"].read_text(encoding="utf-8").lower()
        profile = self.pages["profile.html"].read_text(encoding="utf-8").lower()
        self.assertIn('name="full_name"', registration)
        self.assertIn('name="email"', registration)
        self.assertIn('name="password"', registration)
        self.assertIn('name="confirm_password"', registration)
        self.assertNotIn('name="role"', registration)
        for field in ("weight_duration", "weight_cost", "weight_walking", "weight_transfers", "weight_stability"):
            self.assertIn(f'name="{field}"', profile)
        self.assertIn('name="uses_smart_card"', profile)
        self.assertIn('data-action="logout"', profile)
        self.assertIn('data-action="logout"', self.pages["admin.html"].read_text(encoding="utf-8").lower())
        for name, path in self.pages.items():
            if name != "admin.html":
                with self.subTest(page=name):
                    self.assertIn('href="profile.html"', path.read_text(encoding="utf-8").lower())

    def test_planner_exposes_approved_comparison_fields(self) -> None:
        planner = self.pages["planner.html"].read_text(encoding="utf-8")
        for text in (
            "origin",
            "destination",
            "PEAK",
            "OFF_PEAK",
            "smart-card",
            "planner-overview",
            "recommendations-list",
            "journey-detail-view",
            "Recommended journeys",
            "Compare journeys",
            "unavailable fares",
            "stability",
        ):
            self.assertIn(text.lower(), planner.lower())
        # Old 8-column technical results table must be removed from the commuter-facing planner view
        self.assertNotIn("<table", planner.lower())

    def test_administration_forms_keep_provenance_and_extended_times(self) -> None:
        admin = self.pages["admin.html"].read_text(encoding="utf-8").lower()
        for record_type in ("stop", "route", "timetable", "fare rule"):
            self.assertIn(record_type, admin)
        self.assertGreaterEqual(admin.count('name="source_record_id"'), 4)
        self.assertIn("values may exceed 24:00:00", admin)
        self.assertNotIn('type="time"', admin)
        self.assertIn("administrator authorization", admin)
        self.assertIn("review status must follow the source evidence", admin)
        for field in ("is_active", "origin_stop_id", "destination_stop_id", "timetable_id", "fare_rule_id"):
            self.assertIn(f'name=\"{field}\"', admin)
        for category in ("ADULT", "CHILD", "LUGGAGE", "STANDARD"):
            self.assertIn(f"<option>{category.lower()}</option>", admin)
        self.assertNotIn("<div class=\"form-grid\"></div>", admin)
        self.assertIn('name="headway_minutes" type="number" min="1" max="360"', admin)
        self.assertNotIn("openstreetmap", admin[admin.index('id="fare-origin"'):admin.index('id="fare-source"')])

    def test_stylesheet_has_mobile_and_tablet_responsive_rules(self) -> None:
        self.assertIn("@media (max-width: 575.98px)", self.styles)
        self.assertIn("@media (max-width: 991.98px)", self.styles)
        self.assertIn(":focus-visible", self.styles)
        self.assertIn("prefers-reduced-motion", self.styles)

    def test_prohibited_frameworks_demographics_and_features_are_absent(self) -> None:
        source = (self.source + "\n" + self.styles).lower()
        for term in PROHIBITED:
            with self.subTest(term=term):
                self.assertNotIn(term, source)


if __name__ == "__main__":
    unittest.main()
