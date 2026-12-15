import unittest

from telethon.tl import types

from spr.messages import (MAX_BUTTONS, TemplateError, parse_template,
                          preview, render_body)


def make_user(user_id=7, first_name="Ada", last_name="Lovelace", username="ada"):
    return types.User(
        id=user_id, first_name=first_name, last_name=last_name,
        username=username, access_hash=1, bot=False,
    )


def make_group(group_id=1001, title="Testers", username="testers"):
    return types.Channel(
        id=group_id, title=title, photo=types.ChatPhotoEmpty(),
        date=None, username=username, megagroup=True, access_hash=1,
    )


class ParseTemplateTest(unittest.TestCase):
    def test_plain_text_has_no_buttons(self):
        body, rows = parse_template("hello there")
        self.assertEqual(body, "hello there")
        self.assertEqual(rows, [])

    def test_button_line_is_removed_from_the_body(self):
        body, rows = parse_template("Join us\n[Rules - https://example.com/rules]")
        self.assertEqual(body, "Join us")
        self.assertEqual(rows, [[("Rules", "https://example.com/rules")]])

    def test_ampersand_keeps_buttons_on_one_row(self):
        _, rows = parse_template(
            "[A - https://a.example] && [B - https://b.example]\n[C - https://c.example]"
        )
        self.assertEqual(
            rows,
            [
                [("A", "https://a.example"), ("B", "https://b.example")],
                [("C", "https://c.example")],
            ],
        )

    def test_non_https_urls_are_rejected(self):
        for url in ("http://example.com", "tg://user?id=1", "javascript:alert(1)"):
            with self.subTest(url=url):
                with self.assertRaises(TemplateError):
                    parse_template(f"[x - {url}]")

    def test_empty_label_is_rejected(self):
        with self.assertRaises(TemplateError):
            parse_template("[ - https://example.com]")

    def test_too_many_buttons_are_rejected(self):
        text = "\n".join(f"[b{i} - https://e.example/{i}]" for i in range(MAX_BUTTONS + 1))
        with self.assertRaises(TemplateError):
            parse_template(text)

    def test_escaped_square_bracket_is_literal_text(self):
        body, rows = parse_template(r"literal \[not a button]")
        self.assertEqual(body, "literal [not a button]")
        self.assertEqual(rows, [])


class RenderBodyTest(unittest.TestCase):
    def test_every_variable_substitutes(self):
        html = render_body(
            "{ID} {NAME} {SURNAME} {NAMESURNAME} {USERNAME} {MENTION} "
            "{GROUPNAME} {RULES}",
            make_user(), make_group(), "Be nice.",
        )
        self.assertIn("7", html)
        self.assertIn("Ada", html)
        self.assertIn("Lovelace", html)
        self.assertIn("Ada Lovelace", html)
        self.assertIn("@ada", html)
        self.assertIn('href="tg://user?id=7"', html)
        self.assertIn("Testers", html)
        self.assertIn("Be nice.", html)

    def test_unknown_variables_stay_literal(self):
        self.assertEqual(render_body("{NOPE}", make_user(), make_group(), None), "{NOPE}")

    def test_rules_without_text_renders_empty(self):
        self.assertEqual(render_body("rules:{RULES}", make_user(), make_group(), None), "rules:")

    def test_admin_text_is_escaped(self):
        html = render_body("<b>x</b> & {NAME}", make_user(), make_group(), None)
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp;", html)
        self.assertNotIn("<b>x</b>", html)

    def test_user_without_username_or_last_name(self):
        user = types.User(id=9, first_name="Solo", username=None, access_hash=1, bot=False)
        html = render_body("{USERNAME}|{SURNAME}|{NAMESURNAME}", user, make_group(), None)
        self.assertEqual(html, "||Solo")


class PreviewTest(unittest.TestCase):
    def test_preview_returns_html_and_buttons(self):
        text, buttons = preview(
            "hi {NAME}\n[Rules - https://example.com]", make_user(), make_group(), None
        )
        self.assertIn("Ada", text)
        self.assertEqual(buttons[0][0].text, "Rules")
        self.assertEqual(buttons[0][0].type.url, "https://example.com")

    def test_preview_propagates_template_errors(self):
        with self.assertRaises(TemplateError):
            preview("[x - http://example.com]", make_user(), make_group(), None)
