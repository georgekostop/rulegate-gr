import pytest

from rulegate_gr import scan
from rulegate_gr.ai import _same_url
from rulegate_gr.cli import main
from rulegate_gr.data.chatbots import match_vendor

# (fixture site, expected T1 status) — ground truth
# FAIL only for an OPEN conversation UI of a bot without disclosure (AI Act 50(1) + 50(5): the
# information is due at the latest at the first interaction; a closed launcher is not one yet).
CASES = [
    ("t1_no_chat", "pass"),
    ("t1_bot_disclosed", "pass"),
    ("t1_bot_open_undisclosed", "fail"),
    ("t1_bot_open_implicit_name", "warn"),   # "AI" inside the name (mAIgov): implicit, left to the human
    ("t1_bot_undisclosed", "warn"),          # closed launcher of a bot
    ("t1_livechat_unknown", "warn"),         # generic live chat, maybe a human
    ("t1_launcher_visibility_override", "warn"),  # visible launcher inside a visibility:hidden holder
    ("t1_bot_vendor_script", "warn"),        # bot platform loaded, launcher closed
    ("t1_disclosure_in_iframe", "pass"),
    ("t1_article_mentions_ai", "warn"),      # the article's words are not a disclosure; launcher closed
    ("t1_article_image_chatgpt", "pass"),
    ("t1_headline_mentions_chatbot", "pass"),   # news cards about chatbots are not widgets
    ("t1_shadow_bot_open_undisclosed", "fail"), # a bot rendered in an open shadow root is still found
]


def _scan(server, site, settle=400):
    return scan(f"{server}/{site}/", settle_ms=settle, stub_external=True, interact=False)


@pytest.mark.parametrize("site,expected", CASES)
def test_t1_fixtures(local_server, site, expected):
    assert _scan(local_server, site).result("T1") == expected


def test_t1_vendor_is_named(local_server):
    rep = _scan(local_server, "t1_livechat_unknown")
    assert rep.meta["chat_vendors"] == ["Intercom"]
    (f,) = rep.get("T1").findings
    assert f.detail["vendors"][0]["kind"] == "livechat" and "Intercom" in f.message


def test_t1_open_bot_is_blocking(local_server):
    rep = _scan(local_server, "t1_bot_open_undisclosed")
    assert [r.rule_id for r in rep.blockers] == ["T1"]
    (f,) = rep.get("T1").findings
    assert f.detail["open"] is True and "ανοιχτό" in f.message


def test_t1_closed_launcher_is_only_a_warning(local_server):
    rep = _scan(local_server, "t1_bot_vendor_script")
    assert rep.result("T1") == "warn" and not rep.blockers
    assert rep.meta["chat_vendors"] == ["Botpress"]
    (f,) = rep.get("T1").findings
    assert "50(5)" in f.message and f.detail["open"] is False


def test_t1_undisclosed_widget_detail(local_server):
    (f,) = _scan(local_server, "t1_bot_undisclosed").get("T1").findings
    (w,) = f.detail["widgets"]
    assert w["botty"] is True and w["disclosed"] is False and w["open"] is False
    assert "chatbot" in w["hint"]


def test_t1_other_fixtures_have_no_chat(local_server):
    for site in ("p1_clean", "a11y_clean", "p4_accept_reject"):
        assert _scan(local_server, site).result("T1") == "pass", site


def test_gate_blocks_on_t1(local_server, monkeypatch):
    import rulegate_gr.cli as cli
    monkeypatch.setattr(cli, "scan", lambda url, **kw: scan(
        url, kw["settle_ms"], stub_external=True, interact=False))
    assert main(["gate", f"{local_server}/t1_bot_open_undisclosed/", "--settle", "300"]) == 1
    assert main(["gate", f"{local_server}/t1_bot_undisclosed/", "--settle", "300"]) == 0  # WARN


@pytest.mark.parametrize("url,expected", [
    ("https://widget.intercom.io/widget/abc", ("Intercom", "livechat")),
    ("https://cdn.botpress.cloud/webchat/v1/inject.js", ("Botpress", "bot")),
    ("https://www.gstatic.com/dialogflow-console/fast/messenger/bootstrap.js", ("Google Dialogflow Messenger", "bot")),
    ("https://embed.tawk.to/abc/default", ("tawk.to", "livechat")),
    ("https://www.google-analytics.com/collect", None),
    ("https://cdnjs.cloudflare.com/x.js", None),
])
def test_match_vendor(url, expected):
    assert match_vendor(url) == expected


@pytest.mark.parametrize("src,frame_url,same", [
    ("https://aibot.gov.gr?lang=el", "https://aibot.gov.gr/?lang=el", True),   # browser adds the slash
    ("https://x.gr/chat/", "https://x.gr/chat", True),
    ("https://x.gr/chat?a=1", "https://x.gr/chat?a=2", False),
    ("https://x.gr/chat", "https://y.gr/chat", False),
    ("http://localhost:1/_thirdparty/chat.html", "http://localhost:1/_thirdparty/chat.html", True),
])
def test_same_url(src, frame_url, same):
    assert _same_url(src, frame_url) is same


def test_t1_vendors_seen_in_blind_check():
    assert match_vendor("https://app.noeliq.ai/widget.js") == ("Noeliq", "bot")
    assert match_vendor("https://cdn.joinsaga.com/chat.js") == ("Saga AI", "bot")
