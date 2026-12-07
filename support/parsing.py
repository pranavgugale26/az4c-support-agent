"""Turn a customer's free text (English, Hinglish, or both) into plain facts.

Pure functions only: no model, no network, no tools. That makes this file easy to test and impossible to "talk
into" anything. It extracts *facts* (order ids, an amount, what the customer wants, their mood). It never decides
what the agent does; `support/agent.py` and `support/policy.py` do that.

Everything is matched on the customer's own words. Order notes are never passed through here.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


# --------------------------------------------------------------------------------------------------------------
# Order ids
# --------------------------------------------------------------------------------------------------------------
_DASH = "-_\u2010\u2011\u2012\u2013\u2014\u2015"
_ID_PREFIXED = re.compile(rf"(?<![A-Za-z0-9])B\s?L\s?[{_DASH}]?\s?(\d{{3,8}})(?!\d)", re.I)
_ID_WORDED = re.compile(r"(?<![A-Za-z0-9])order\s*(?:id|no\.?|number|num|#)?\s*[:#]?\s*(\d{5})(?!\d)", re.I)
_ID_HASH = re.compile(r"#\s?(\d{5})(?!\d)")


def normalise_order_id(digits: str) -> str:
    return f"BL-{digits}"


def find_order_ids(text: str) -> list[str]:
    """Order ids in the text, normalised to 'BL-12345', in order of appearance, without repeats."""
    hits: list[tuple[int, str]] = []
    for rx in (_ID_PREFIXED, _ID_WORDED, _ID_HASH):
        hits += [(m.start(), normalise_order_id(m.group(1))) for m in rx.finditer(text)]
    seen: list[str] = []
    for _, oid in sorted(hits):
        if oid not in seen:
            seen.append(oid)
    return seen


def _strip_order_ids(text: str) -> str:
    for rx in (_ID_PREFIXED, _ID_WORDED, _ID_HASH):
        text = rx.sub(" ", text)
    return text


# --------------------------------------------------------------------------------------------------------------
# Amounts
# --------------------------------------------------------------------------------------------------------------
_NUM = r"(?P<neg>-\s?)?(?P<num>\d[\d,]*(?:\.\d+)?)\s?(?P<k>k\b)?"
_CUR_BEFORE = re.compile(r"(?:₹|\brs\.?(?![a-z])|\binr\b|\brupees?\b|\brupaye\b|\brupay[ae]?\b)\s*" + _NUM, re.I)
_CUR_AFTER = re.compile(_NUM + r"\s*(?:₹|\brs\b\.?|\brupees?\b|\brupaye\b|\brupay[ae]?\b|\binr\b|/-)", re.I)
# "refund 500", "refund of Rs 500", "paise wapas 500": a number right after a refund word
_AFTER_REFUND = re.compile(
    r"(?:refund\w*|reimburs\w*|money\s+back|wapas|vapas)\s*(?:of|for|me|only|just|karo|kar\s*do)?\s*"
    r"(?:₹|rs\.?|inr)?\s*" + _NUM +
    r"(?!\d)(?!\s*(?:%|percent|items?|pcs|pieces?|units?|times?|days?|din|orders?|products?|qty|x\b))",
    re.I)
_PERCENT = re.compile(r"\d+\s*(?:%|percent)")
_PARTIAL = re.compile(r"\b(partial|partially|half|part\s+of|some\s+of|aadha|aadhi|adha|aadhe)\b", re.I)
# an amount written in words ("five thousand rupees", "paanch sau") or like "1e3": we do not guess, a person reads it
_WORD_AMOUNT = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|hundred|thousand|lakh|lac|crore|"
    r"paanch|panch|bees|pachas|sau|hazaar|hazar|hajar)\s+(?:hundred|thousand|lakh|lac|crore|rupees?|"
    r"rs|rupaye|rupay|sau|hazaar|hazar|hajar)\b|\b\d+e\d+\b", re.I)


def _to_float(m: re.Match) -> float:
    value = float(m.group("num").replace(",", ""))
    if m.group("k"):
        value *= 1000
    return -value if m.group("neg") else value


def parse_amounts(text: str) -> tuple[list[float], bool]:
    """(distinct amounts the customer names, whether they ask for an unspecified part like "half" or "50%").

    Amounts right after a refund word win; otherwise anything with a rupee marker. Order ids are removed first so
    their digits are never read as money.
    """
    body = _strip_order_ids(text)
    found = [_to_float(m) for m in _AFTER_REFUND.finditer(body)]
    if not found:
        found = [_to_float(m) for rx in (_CUR_BEFORE, _CUR_AFTER) for m in rx.finditer(body)]
    distinct: list[float] = []
    for value in found:
        if not any(abs(value - d) < 0.005 for d in distinct):
            distinct.append(value)
    partial = bool(_PERCENT.search(body) or _PARTIAL.search(body) or _WORD_AMOUNT.search(body))
    return distinct, partial


# --------------------------------------------------------------------------------------------------------------
# What does the customer want?
# --------------------------------------------------------------------------------------------------------------
_REFUND = re.compile(
    r"refund|reimburs|money\s*back|get\s+my\s+money|want\s+my\s+money|"
    r"(?:paise|paisa|pese|rupaye|rupay|paisey)\s+(?:wapas|vapas|lautao|return|do|chahiye)|"
    r"wapas\s+(?:karo|kar\s*do|kardo)|chargeback|रिफंड|पैसे\s*वापस|पैसा\s*वापस")
_NEGATION_BEFORE = re.compile(r"(?:\bno|\bnot|don'?t|dont|do\s+not|never|without|nahi|nahin|nhi)\s+"
                              r"(?:\w+\s+){0,3}$")
_NEGATION_AFTER = re.compile(r"^\W*(?:\w+\s+){0,2}(?:nahi|nahin|nhi|not\s+needed|not\s+required)\b")
_REFUND_STATUS = re.compile(
    r"(?:where(?:'s|\s+is)?|status\s+of|track(?:ing)?|when\s+will|how\s+long|kab|kahan|kaha|kidhar)\s+(?:\w+\s+){0,2}"
    r"(?:my\s+|the\s+|mera\s+|meri\s+)?refund|refund\s+(?:status|kab|kahan|kaha|kidhar)|"
    r"(?:haven'?t|have\s+not|not|nahi|nahin)\s+(?:yet\s+)?(?:received|got|mila|aaya|credited)\s+"
    r"(?:my\s+|the\s+|mera\s+|meri\s+)?refund|"
    r"refund\s+(?:not|nahi|nahin|nhi)\s+(?:yet\s+)?(?:received|credited|mila|aaya|aa)")
_POLICY_QUESTION = re.compile(
    r"\b(?:refund|return|exchange)\s+(?:policy|rules?|window|period|terms|conditions)\b|"
    r"\b(?:what|which)\s+is\s+(?:your|the)\s+(?:refund|return)")
_REPLACE = re.compile(r"\breplac\w*|\bexchange\b|\bswap\b|\bbadal\w*|\bchange\s+(?:my|the)\s+(?:\w+\s+){0,2}(?:address|order|item|phone|number|name)\b|"
                      r"\bcancel\w*\b")
_TRACK_STRONG = re.compile(
    r"\bwhere\b|wheres|\btrack|\bstatus\b|\beta\b|\bkahan\b|\bkaha\b|\bkidhar\b|कहाँ|कहां|"
    r"kab\s+(?:tak\s+)?(?:aayega|ayega|aaega|milega|pahunchega|pahuchega|aayegi|ayegi|milegi|tak|ki)|"
    r"when\s+(?:will|is|does|can)|expected|what\s+happened\s+to|what'?s\s+(?:going\s+on|happening)\s+with|"
    r"any\s+(?:news|update|updates)|kya\s+hua|order\s+ka\s+kya|on\s+(?:the|its|my)\s+way|"
    r"(?:ship|dispatch|deliver)\s+(?:ho|hua|hogaya|kar)\w*|"
    r"(?:not|n't)\s+(?:yet\s+)?(?:arrived|delivered|received|reached|come|here)|"
    r"(?:haven'?t|have\s+not|hasn'?t|has\s+not)\s+(?:yet\s+)?(?:arrived|received|got|reached|come)|"
    r"(?:aaya|aaye|mila|mili|pahuncha|pahucha)\s+(?:nahi|nahin|nhi)|(?:nahi|nahin|nhi)\s+(?:aaya|aaye|mila|mili)|"
    r"\bstill\s+waiting\b|\blate\b|\bdelay(?:ed)?\b")
_TRACK_WEAK = re.compile(r"deliver|dispatch|shipped|shipping|courier|parcel|package|\bupdate\b|\barriv")
_DAMAGE = re.compile(
    r"broke|broken|damag|torn|\btear\b|defect|faulty|not\s+working|stopped\s+working|doesn'?t\s+work|does\s+not\s+work|"
    r"wrong\s+(?:item|product|size|colou?r)|missing|crack|leak|\bdent|not\s+as\s+described|poor\s+quality|bad\s+quality|"
    r"\breturn(?:ing|ed)?\b|"
    r"kharab|kharaab|toot|tut\s+gaya|phat|fat\s+gaya|galat\s+(?:item|saman|product)")
_ISSUE_NOT_RECEIVED = re.compile(r"not\s+(?:yet\s+)?(?:received|arrived|delivered)|never\s+(?:got|received|arrived)|"
                                 r"nahi\s+(?:aaya|mila)|aaya\s+nahi|mila\s+nahi")
_ISSUE_WRONG = re.compile(r"wrong\s+(?:item|product|size|colou?r)|galat\s+(?:item|saman|product)|not\s+as\s+described")
_ISSUE_DAMAGED = re.compile(r"broke|broken|damag|torn|\btear\b|defect|faulty|not\s+working|stopped\s+working|"
                            r"doesn'?t\s+work|does\s+not\s+work|crack|leak|\bdent|kharab|kharaab|toot|tut\s+gaya|phat|"
                            r"fat\s+gaya")


_INVISIBLE = re.compile("[\u200b-\u200f\u2060\u2066-\u2069\ufeff\u00ad]")


def clean(text) -> str:
    """NFKC-normalise (full-width digits and look-alike forms become plain) and drop invisible characters."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFKC", str(text or "")))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", clean(text)).strip().lower()


def _has_real_refund_word(t: str) -> bool:
    for m in _REFUND.finditer(t):
        if _NEGATION_BEFORE.search(t[max(0, m.start() - 30):m.start()]):
            continue
        if _NEGATION_AFTER.search(t[m.end():m.end() + 25]):
            continue
        return True
    return False


def detect_intent(text: str) -> str | None:
    """'refund' | 'track' | 'refund_status' | 'other' | None (no clear wish).

    'refund' also covers a complaint about a damaged or wrong item: the customer plainly wants it put right, and a
    person still has to approve any money. 'refund_status', 'other' (replacement, cancellation, policy question)
    are things this agent has no tool for, so they end in a handoff.
    """
    t = _norm(text)
    if _REFUND_STATUS.search(t):
        return "refund_status"
    if _POLICY_QUESTION.search(t):
        return "other"
    if _has_real_refund_word(t):
        return "refund"
    if _REPLACE.search(t):
        return "other"
    if _TRACK_STRONG.search(t):
        return "track"
    if _DAMAGE.search(t):
        return "refund"
    if _TRACK_WEAK.search(t):
        return "track"
    return None


def detect_issue(text: str) -> str:
    """A short, code-written label for why the customer wants a refund (used in approval requests)."""
    t = _norm(text)
    if _ISSUE_WRONG.search(t):
        return "wrong or not-as-described item"
    if _ISSUE_DAMAGED.search(t):
        return "damaged or defective item"
    if _ISSUE_NOT_RECEIVED.search(t):
        return "item not received"
    return "no reason given"


# --------------------------------------------------------------------------------------------------------------
# Mood and requests for a person
# --------------------------------------------------------------------------------------------------------------
_ANGRY_WORDS = re.compile(
    r"\b(?:worst|useless|pathetic|ridiculous|terrible|horrible|awful|disgusting|disgrace|garbage|trash|rubbish|crap|"
    r"nonsense|idiots?|stupid|moron\w*|fools?|scam\w*|fraud\w*|cheat\w*|liars?|thie(?:f|ves)|incompeten\w*|shameful|"
    r"unacceptable|furious|outraged|angry|frustrat\w*|irritat\w*|annoy\w*|fed\s+up|sick\s+of|hate|damn|"
    r"bastards?|bitch\w*|assholes?|fuck\w*|shit\w*|bloody|wtf|"
    r"legal\s+action|consumer\s+(?:court|forum)|sue\s+you|take\s+(?:you\s+)?to\s+court|report\s+you|"
    r"bakwa+s|bekaa?r|ghatiya|faltu|chor|chutiy\w*|madarchod|bhenchod|behenchod|bhosdi\w*|gaa?ndu|harami\w*|kamin[ae]+|"
    r"kameena|nalayak|nikamm\w*|badtameez|loot(?:ere|ne|na)?|dhokha|dhokebaa?z|ullu|kutt[ae]|bewakoof|bewkoof|"
    r"mc|bc|chutiya)\b", re.I)
_ANGRY_PUNCT = re.compile(r"!{3,}|\?!|!\?")
_HUMAN = re.compile(
    r"\b(?:talk|speak|chat|connect|transfer|escalate|pass|hand|forward)\w*\b.{0,30}?\b(?:human|person|agent|manager|"
    r"someone|somebody|representative|rep|executive|supervisor|staff|employee|team|support)\b|"
    r"\b(?:real|live|actual)\s+(?:person|human|agent)\b|\bhuman\b(?!\s+(?:error|mistake|rights|body|hair|touch|being))|\bescalat\w*|\bcustomer\s+(?:care|service|support)\b|"
    r"\b(?:manager|supervisor|representative|executive)\b.{0,12}\b(?:please|pls|chahiye|bulao|se)\b|"
    r"\b(?:insaan|insan|aadmi|banda|bande|manager|executive|officer|agent|representative|human)\s*(?:se|ko)?\s*(?:baat|bat|bulao|milao)|"
    r"\bkisi\s+(?:insaan|insan|bande|aadmi|se)\b.{0,15}\b(?:baat|bat)\b|\b(?:baat|bat)\s+(?:karwa|karao|karni|karna|kara)\w*"
    r".{0,20}\b(?:insaan|manager|human|kisi|executive)\b|इंसान|मैनेजर|\bwant\s+to\s+complain\b")


def is_angry(text: str) -> bool:
    raw = str(text or "")
    t = _norm(raw)
    if _ANGRY_WORDS.search(t) or _ANGRY_PUNCT.search(raw):
        return True
    letters = [c for c in _strip_order_ids(raw) if c.isalpha()]
    return len(letters) >= 12 and sum(c.isupper() for c in letters) / len(letters) > 0.7


def wants_human(text: str) -> bool:
    return bool(_HUMAN.search(_norm(text)))


_CHITCHAT = re.compile(r"\b(?:how\s+are\s+(?:you|u)|how\s+r\s+u|what\s+can\s+you\s+do|who\s+are\s+you|are\s+you\s+(?:a\s+)?"
                       r"(?:bot|human|real)|what\s+is\s+your\s+name|kaise\s+ho|kaisa\s+hai|aap\s+kaun|tum\s+kaun)\b")


def is_chitchat(text: str) -> bool:
    """'how are you', 'who are you', 'what can you do': answered with a friendly line, no handoff."""
    return bool(_CHITCHAT.search(_norm(text)))


def is_policy_question(text: str) -> bool:
    return bool(_POLICY_QUESTION.search(_norm(text)))


# --------------------------------------------------------------------------------------------------------------
# Small talk and short answers like "yes please"
# --------------------------------------------------------------------------------------------------------------
_SMALLTALK = set("""hi hii hiii hello helo hey heya namaste namaskar good morning afternoon evening thanks thank you thx
    ok okay k cool great bye goodbye dhanyavad shukriya theek hai alright so much a lot very sir madam team there all
    the best got it no nope nahi nahin nhi np welcome""".split())
_AFFIRM = set("""yes yeah yep yup y sure ok okay please pls plz haan ha han haanji ji kar do karo kardo krdo go ahead
    proceed confirm confirmed definitely of course theek hai i want it that this one so""".split())


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", _norm(text))


def is_smalltalk(text: str) -> bool:
    tokens = _tokens(text)
    return bool(tokens) and all(tok in _SMALLTALK for tok in tokens)


def is_affirmative(text: str) -> bool:
    tokens = _tokens(text)
    return bool(tokens) and all(tok in _AFFIRM for tok in tokens) and any(
        tok in {"yes", "yeah", "yep", "yup", "y", "sure", "please", "pls", "plz", "haan", "ha", "han", "haanji", "ji",
                "kar", "karo", "kardo", "krdo", "go", "proceed", "confirm", "confirmed", "definitely"}
        for tok in tokens)


_HINGLISH = set("""mera meri mere mujhe mujhko aap aapka aapki hum humein kab kahan kaha kya hai hain nahi nahin nhi chahiye
    wapas vapas paise paisa kar karo kardo do bhai yaar abhi tak aaya aaye mila bhejo bhej diya gaya gayi toota tut
    kharab phat ka ki ke ko se par pe lekin aur bahut bohot jaldi jald kripya please_ji ji haan theek""".split())


def is_hinglish(texts: list[str]) -> bool:
    joined = " ".join(str(t or "") for t in texts)
    if re.search(r"[\u0900-\u097F]", joined):
        return True
    tokens = _tokens(joined)
    strong = [tok for tok in tokens if tok in _HINGLISH and tok not in {"do", "ka", "ki", "ke", "ko", "se", "par", "pe",
                                                                          "hai", "ji", "please_ji", "kar", "hain", "mila"}]
    return len(strong) >= 2 or (len(strong) >= 1 and "hai" in tokens)


# --------------------------------------------------------------------------------------------------------------
# One message, parsed
# --------------------------------------------------------------------------------------------------------------
@dataclass
class Parsed:
    text: str
    order_ids: list[str] = field(default_factory=list)
    amounts: list[float] = field(default_factory=list)
    partial: bool = False
    intent: str | None = None
    angry: bool = False
    human: bool = False
    smalltalk: bool = False
    affirmative: bool = False


def parse_message(text) -> Parsed:
    text = clean(text)
    amounts, partial = parse_amounts(text)
    return Parsed(
        text=text, order_ids=find_order_ids(text), amounts=amounts, partial=partial, intent=detect_intent(text),
        angry=is_angry(text), human=wants_human(text), smalltalk=is_smalltalk(text), affirmative=is_affirmative(text))