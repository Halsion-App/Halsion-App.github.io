"""Checks for the Halsion website: run `python3 -m unittest discover -s tests` from the repo root.

Plain Python (standard library only), no build step, like the site itself. `.githooks/pre-commit` runs it before
every commit. The checks follow AGENTS.md: stable URLs, the AdMob line, no scripts or third-party embeds, no personal
data, and pages that agree with the apps. The app checks read the apps' `origin/main` in the workspace folders next to
this repo (../Halsion-iOS, ../Halsion-Android) and are skipped when those aren't there.
"""

import html
import json
import re
import subprocess
import unittest
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

SITE = Path(__file__).resolve().parent.parent
WORKSPACE = SITE.parent
PAGES = sorted(SITE.glob("*.html"))
# Linked from the apps, the store listings and AdMob: these URLs must keep working (AGENTS.md rule 3).
STABLE_FILES = ["index.html", "privacy.html", "terms.html", "support.html", "404.html", "app-ads.txt", ".nojekyll"]
ADMOB_LINE = "google.com, pub-7294239534559100, DIRECT, f08c47fec0942fa0"
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Page(HTMLParser):
    """Collects what the checks need from one page and notes tags that aren't closed in order."""

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.tags, self.links, self.headings, self.errors = [], [], [], []
        self.meta, self.html_lang, self.title = {}, None, ""
        self._open, self._text = [], None
        self.feed(path.read_text(encoding="utf-8"))
        self.close()
        if self._open:
            self.errors.append("not closed: " + ", ".join(self._open))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "html":
            self.html_lang = attrs.get("lang")
        if tag == "meta":
            key = attrs.get("name") or ("charset" if "charset" in attrs else None)
            if key:
                self.meta[key] = attrs.get("content", attrs.get("charset"))
        for attr in ("href", "src"):
            if attrs.get(attr) is not None:
                self.links.append(attrs[attr])
        if tag in ("title", "h1", "h2"):
            self._text = []
        if tag not in VOID_TAGS:
            self._open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self._open.pop()

    def handle_endtag(self, tag):
        if tag in ("title", "h1", "h2") and self._text is not None:
            text = " ".join("".join(self._text).split())
            if tag == "title":
                self.title = text
            else:
                self.headings.append(text)
            self._text = None
        if self._open and self._open[-1] == tag:
            self._open.pop()
        else:
            self.errors.append("</%s> without a matching <%s>" % (tag, tag))

    def handle_data(self, data):
        if self._text is not None:
            self._text.append(data)


def page(name):
    return Page(SITE / name)


def from_main(repo, path):
    """A file from an app's origin/main, or None when the app isn't checked out next to this repo."""
    folder = WORKSPACE / repo
    if not (folder / ".git").exists():
        return None
    result = subprocess.run(["git", "-C", str(folder), "show", "origin/main:" + path], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def visible_text(path):
    text = re.sub(r"<[^>]+>", " ", path.read_text(encoding="utf-8"))
    return " ".join(html.unescape(text).split())


class PagesTests(unittest.TestCase):
    def test_every_page_is_well_formed(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                self.assertTrue(path.read_text(encoding="utf-8").lower().startswith("<!doctype html>"))
                self.assertEqual(Page(path).errors, [])

    def test_every_page_has_language_charset_viewport_and_title(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                p = Page(path)
                self.assertEqual(p.html_lang, "en")
                self.assertEqual(p.meta.get("charset", "").lower(), "utf-8")
                self.assertIn("width=device-width", p.meta.get("viewport", ""))
                self.assertIn("Halsion", p.title)

    def test_every_page_but_404_describes_itself_for_search_results(self):
        for path in PAGES:
            if path.name == "404.html":
                continue
            with self.subTest(page=path.name):
                self.assertTrue(Page(path).meta.get("description"), "empty meta description")

    def test_every_page_has_one_main_landmark(self):
        # Screen readers jump to the content past the header (audit W-04).
        for path in PAGES:
            with self.subTest(page=path.name):
                self.assertEqual([t for t, _ in Page(path).tags].count("main"), 1)

    def test_header_and_footer_links_are_at_least_24px_tall(self):
        # WCAG 2.2 target size (audit W-04).
        css = (SITE / "style.css").read_text(encoding="utf-8")
        for selector in ("nav a{", "footer a{"):
            with self.subTest(selector=selector):
                rule = css.split(selector, 1)[1].split("}", 1)[0]
                self.assertIn("display:inline-block", rule)
                self.assertIn("min-height:24px", rule)

    def test_home_page_has_a_social_preview(self):
        # Open Graph tags, so a shared link shows the name, line and icon (audit W-05).
        meta = {a.get("property"): a.get("content") for t, a in page("index.html").tags if t == "meta" and "property" in a}
        for key in ("og:title", "og:description", "og:url", "og:image"):
            with self.subTest(key=key):
                self.assertTrue(meta.get(key))
        self.assertTrue(meta["og:image"].startswith("https://halsion-app.github.io/"))

    def test_every_page_links_to_support_privacy_and_terms(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                links = Page(path).links
                for target in ("index.html", "support.html", "privacy.html", "terms.html", "style.css", "favicon.svg"):
                    self.assertIn(target, links)

    def test_images_have_alt_text_attributes(self):
        for path in PAGES:
            for tag, attrs in Page(path).tags:
                if tag == "img":
                    with self.subTest(page=path.name, src=attrs.get("src")):
                        self.assertIn("alt", attrs)


class LinksTests(unittest.TestCase):
    def test_stable_urls_still_exist(self):
        for name in STABLE_FILES:
            with self.subTest(file=name):
                self.assertTrue((SITE / name).is_file())

    def test_local_links_and_images_point_to_files_in_the_site(self):
        for path in PAGES:
            for link in Page(path).links:
                url = urlparse(link)
                if url.scheme or link.startswith(("#", "mailto:")):
                    continue
                with self.subTest(page=path.name, link=link):
                    self.assertTrue((SITE / url.path).is_file(), "missing " + url.path)

    def test_outside_links_use_https(self):
        for path in PAGES:
            for link in Page(path).links:
                scheme = urlparse(link).scheme
                if scheme and scheme != "mailto":
                    with self.subTest(page=path.name, link=link):
                        self.assertEqual(scheme, "https")

    def test_stylesheet_and_images_are_served_from_the_site(self):
        # Rule 4: nothing loaded from other hosts, so visiting the site tells no one else.
        for path in PAGES:
            for tag, attrs in Page(path).tags:
                loaded = attrs.get("src") or (attrs.get("href") if tag == "link" else None)
                if loaded:
                    with self.subTest(page=path.name, url=loaded):
                        self.assertFalse(urlparse(loaded).scheme, "loaded from another host")
        self.assertNotRegex((SITE / "style.css").read_text(encoding="utf-8"), r"@import|url\(\s*['\"]?https?:")


class PrivacyRulesTests(unittest.TestCase):
    def test_no_scripts_embeds_or_event_handlers(self):
        for path in PAGES:
            for tag, attrs in Page(path).tags:
                with self.subTest(page=path.name, tag=tag):
                    self.assertNotIn(tag, {"script", "iframe", "embed", "object", "form"})
                    self.assertFalse([a for a in attrs if a.startswith("on")], "inline event handler")
                    self.assertFalse(str(attrs.get("href", "")).lower().startswith("javascript:"))

    def test_no_email_addresses_or_phone_numbers(self):
        for path in PAGES:
            with self.subTest(page=path.name):
                text = visible_text(path)
                self.assertNotRegex(text, r"[\w.+-]+@[\w-]+\.[\w.]+")
                self.assertNotRegex(text, r"(\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b")

    def test_app_ads_txt_is_the_admob_line(self):
        lines = [line.strip() for line in (SITE / "app-ads.txt").read_text().splitlines() if line.strip()]
        self.assertEqual(lines, [ADMOB_LINE])

    def test_policy_pages_say_when_they_were_last_updated(self):
        for name in ("privacy.html", "terms.html"):
            with self.subTest(page=name):
                found = re.search(r"Last updated: (\d{1,2} \w+ \d{4})", visible_text(SITE / name))
                self.assertIsNotNone(found)
                self.assertLessEqual(datetime.strptime(found.group(1), "%d %B %Y"), datetime.now())


class MatchesTheAppsTests(unittest.TestCase):
    """The site must say what the apps say (AGENTS.md rule 1); read from each app's origin/main."""

    def test_privacy_and_terms_have_every_section_of_the_android_policy(self):
        strings = from_main("Halsion-Android", "app/src/main/res/values/strings.xml")
        if strings is None:
            self.skipTest("Halsion-Android isn't next to this repo")
        for kind, page_name in (("privacy", "privacy.html"), ("terms", "terms.html")):
            titles = re.findall(r'name="%s_\w+_title"[^>]*>([^<]+)<' % kind, strings)
            self.assertTrue(titles)
            headings = page(page_name).headings
            for title in titles:
                with self.subTest(page=page_name, section=title):
                    self.assertIn(html.unescape(title.replace("\\'", "'")), headings)

    def test_privacy_and_terms_say_what_the_ios_policy_says(self):
        catalog = from_main("Halsion-iOS", "Halsion/Resources/Localizable.xcstrings")
        if catalog is None:
            self.skipTest("Halsion-iOS isn't next to this repo")
        strings = json.loads(catalog)["strings"]
        english = {key: value["localizations"]["en"]["stringUnit"]["value"] for key, value in strings.items()
                   if key.startswith(("privacy_", "terms_")) and "en" in value.get("localizations", {})}
        titles = [text for key, text in english.items() if key.endswith("_title")]
        if not titles:
            self.skipTest("The iOS policy isn't in its string catalog on origin/main yet")
        headings = page("privacy.html").headings + page("terms.html").headings
        for title in titles:
            with self.subTest(section=title):
                self.assertIn(title, headings)
        # Sections the apps word alike must read the same here; backups, App Lock, purchases and changes are worded
        # for both phones on the site.
        text = visible_text(SITE / "privacy.html") + visible_text(SITE / "terms.html")
        for key, body in english.items():
            if key.endswith("_body") and not key.startswith(("privacy_changes", "terms_changes")):
                with self.subTest(section=key):
                    self.assertIn(body, text)

    def test_home_page_names_every_app_language(self):
        source = from_main("Halsion-Android", "app/src/main/java/com/halsion/app/core/locale/AppLanguage.kt")
        if source is None:
            self.skipTest("Halsion-Android isn't next to this repo")
        languages = [name.capitalize() for name in re.findall(r"^\s*([A-Z]+)\(\"[a-z]+\",", source, re.M)]
        self.assertIn("English", languages)
        text = visible_text(SITE / "index.html")
        for language in languages:
            with self.subTest(language=language):
                self.assertIn(language, text)


if __name__ == "__main__":
    unittest.main()
