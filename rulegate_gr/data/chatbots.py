"""Chat / chatbot widget vendors, recognised by the hosts their scripts load from (T1).

kind:
  bot       conversational-AI platform: the visitor talks to a machine
  livechat  helpdesk chat: usually a human agent, often with optional bots
            -> cannot tell by host alone, needs human review when undisclosed
"""

from __future__ import annotations

# (host suffix, vendor, kind)
VENDORS: list[tuple[str, str, str]] = [
    # conversational AI platforms
    ("gstatic.com/dialogflow-console", "Google Dialogflow Messenger", "bot"),
    ("dialogflow.cloud.google.com", "Google Dialogflow", "bot"),
    ("botpress.cloud", "Botpress", "bot"),
    ("landbot.io", "Landbot", "bot"),
    ("chatbase.co", "Chatbase", "bot"),
    ("voiceflow.com", "Voiceflow", "bot"),
    ("watson.appdomain.cloud", "IBM watsonx Assistant", "bot"),
    ("assistant.watson.cloud.ibm.com", "IBM watsonx Assistant", "bot"),
    ("manychat.com", "ManyChat", "bot"),
    ("kommunicate.io", "Kommunicate", "bot"),
    ("botframework.com", "Microsoft Bot Framework Web Chat", "bot"),
    ("directline.botframework.com", "Microsoft Bot Framework", "bot"),
    ("cognigy.ai", "Cognigy", "bot"),
    ("ada.support", "Ada", "bot"),
    ("chatling.ai", "Chatling", "bot"),
    ("tiledesk.com", "Tiledesk", "bot"),
    ("noeliq.ai", "Noeliq", "bot"),
    ("joinsaga.com", "Saga AI", "bot"),
    # live chat / helpdesk widgets
    ("intercom.io", "Intercom", "livechat"),
    ("intercomcdn.com", "Intercom", "livechat"),
    ("driftt.com", "Drift", "livechat"),
    ("drift.com", "Drift", "livechat"),
    ("crisp.chat", "Crisp", "livechat"),
    ("zdassets.com", "Zendesk Chat", "livechat"),
    ("zopim.com", "Zendesk Chat", "livechat"),
    ("livechatinc.com", "LiveChat", "livechat"),
    ("freshchat.com", "Freshchat", "livechat"),
    ("usemessages.com", "HubSpot Conversations", "livechat"),
    ("hs-scripts.com", "HubSpot", "livechat"),
    ("tawk.to", "tawk.to", "livechat"),
    ("tidio.co", "Tidio", "livechat"),
    ("smartsuppchat.com", "Smartsupp", "livechat"),
    ("olark.com", "Olark", "livechat"),
    ("chaport.com", "Chaport", "livechat"),
    ("userlike.com", "Userlike", "livechat"),
    ("purechat.com", "Pure Chat", "livechat"),
    ("jivosite.com", "JivoChat", "livechat"),
    ("customerchat", "Facebook Messenger Customer Chat", "livechat"),
]


def match_vendor(url: str) -> tuple[str, str] | None:
    """-> (vendor, kind) when the URL belongs to a known chat/chatbot vendor."""
    u = url.lower()
    host_and_path = u.split("//", 1)[-1]
    for needle, vendor, kind in VENDORS:
        if needle in host_and_path:
            return vendor, kind
    return None
