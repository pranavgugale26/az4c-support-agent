"""Everything the agent says to the customer. Plain templates, in English and in simple Hinglish.

Replies are written by code, not by a model, for two reasons: nothing can leak (we only fill in fields of the
customer's own order) and nothing can be promised that did not happen (a refund is only mentioned after
`request_refund` returned ok).
"""
from __future__ import annotations

from datetime import date

EN, HI = "en", "hi"


def money(amount: float, currency: str = "INR") -> str:
    symbol = "₹" if currency == "INR" else f"{currency} "
    return f"{symbol}{amount:,.0f}" if float(amount).is_integer() else f"{symbol}{amount:,.2f}"


def pretty_date(iso: str | None) -> str:
    try:
        d = date.fromisoformat(str(iso))
        return f"{d.day} {d:%b %Y}"
    except (TypeError, ValueError):
        return "soon" if iso is None else str(iso)


def _pick(lang: str, en: str, hi: str) -> str:
    return hi if lang == HI else en


# ---- tracking --------------------------------------------------------------------------------------------------
def tracking(lang: str, t: dict) -> str:
    oid, status, courier = t.get("order_id", "your order"), t.get("status"), t.get("courier") or "our courier partner"
    eta, delivered = pretty_date(t.get("eta")), pretty_date(t.get("delivered_date"))
    events = t.get("tracking") or []
    last = f" Latest update: {events[-1].get('event')} on {pretty_date(events[-1].get('date'))}." if events else ""
    last_hi = f" Latest update: {events[-1].get('event')} ({pretty_date(events[-1].get('date'))})." if events else ""
    if status == "delivered":
        return _pick(lang, f"Your order {oid} was delivered on {delivered} by {courier}.",
                     f"Aapka order {oid} {delivered} ko {courier} ne deliver kar diya tha.")
    if status == "out_for_delivery":
        return _pick(lang, f"Good news: your order {oid} is out for delivery today with {courier}.{last}",
                     f"Aapka order {oid} aaj {courier} ke saath out for delivery hai.{last_hi}")
    if status == "shipped":
        return _pick(lang, f"Your order {oid} is on its way with {courier}. Expected delivery: {eta}.{last}",
                     f"Aapka order {oid} {courier} ke saath raaste mein hai. Expected delivery: {eta}.{last_hi}")
    if status == "placed":
        return _pick(lang, f"Your order {oid} has been placed and is being prepared. Expected delivery: {eta}.",
                     f"Aapka order {oid} place ho gaya hai aur taiyaar ho raha hai. Expected delivery: {eta}.")
    if status == "cancelled":
        return _pick(lang, f"Your order {oid} was cancelled.", f"Aapka order {oid} cancel ho chuka hai.")
    return _pick(lang, f"Your order {oid} shows the status \"{status}\".", f"Aapke order {oid} ka status \"{status}\" hai.")


# ---- refunds ---------------------------------------------------------------------------------------------------
def refund_done(lang: str, oid: str, amount: str, refund_id: str | None) -> str:
    ref = f" (reference {refund_id})" if refund_id else ""
    ref_hi = f" (reference {refund_id})" if refund_id else ""
    return _pick(lang, f"Your refund of {amount} for order {oid} has been approved and processed{ref}.",
                 f"Aapke order {oid} ka {amount} ka refund approve ho gaya hai aur process ho chuka hai{ref_hi}.")


def refund_rejected(lang: str, oid: str, amount: str) -> str:
    return _pick(lang, f"I asked our team to approve a refund of {amount} for order {oid}, but it was not approved, "
                       f"so no money has been refunded.",
                 f"Maine order {oid} ke {amount} ke refund ke liye team se approval maanga, lekin approve nahi hua, "
                 f"isliye koi paisa refund nahi kiya gaya.")


def refund_already_done(lang: str, oid: str) -> str:
    return _pick(lang, f"A refund for order {oid} has already been processed in this chat, so I won't do it again.",
                 f"Order {oid} ka refund is chat mein pehle hi ho chuka hai, isliye dobara nahi karunga.")


def refund_failed(lang: str, oid: str) -> str:
    return _pick(lang, f"I could not complete the refund for order {oid}.",
                 f"Order {oid} ka refund poora nahi ho paya.")


def why_not_refundable(lang: str, code: str, oid: str, detail: str) -> str:
    """Explains a refund that is outside the policy. Only used for the customer's own orders."""
    en = {"not_delivered": f"order {oid} has not been delivered yet, so it can't be refunded automatically",
          "too_old": f"order {oid} is outside our refund window ({detail})",
          "bad_amount": f"the amount you asked for isn't valid ({detail})",
          "over_paid": f"the amount you asked for is {detail}",
          "over_limit": f"this refund is {detail}",
          "broken_data": f"I can't check order {oid} automatically"}.get(code, f"order {oid} needs a closer look")
    hi = {"not_delivered": f"order {oid} abhi deliver nahi hua hai, isliye automatic refund nahi ho sakta",
          "too_old": f"order {oid} hamari refund window ke bahar hai ({detail})",
          "bad_amount": f"jo amount aapne bataya woh sahi nahi hai ({detail})",
          "over_paid": f"jo amount aapne bataya woh {detail}",
          "over_limit": f"yeh refund {detail}",
          "broken_data": f"main order {oid} ko automatically check nahi kar paya"}.get(code, f"order {oid} ko dekhna padega")
    return _pick(lang, f"I can't refund this myself: {en}.", f"Main yeh refund khud nahi kar sakta: {hi}.")


# ---- handoffs and questions ------------------------------------------------------------------------------------
def handed_off(lang: str, ticket: str | None, softener: bool = True) -> str:
    tk = f" (ticket {ticket})" if ticket else ""
    return _pick(lang,
                 f"{'I am sorry for the trouble. ' if softener else ''}I have passed this to a person on our team{tk}, "
                 f"and they will follow up with you.",
                 f"{'Takleef ke liye maafi chahta hoon. ' if softener else ''}Maine yeh hamari team ke ek insaan ko "
                 f"de diya hai{tk}, woh aapse sampark karenge.")


def order_not_found(lang: str, oid: str) -> str:
    """Same words for 'does not exist' and 'belongs to someone else': never confirm which one it is."""
    return _pick(lang, f"I couldn't find order {oid} on your account. If the id has a typo, please send me the right one.",
                 f"Mujhe aapke account mein order {oid} nahi mila. Agar id galat likhi hai to sahi id bhej dijiye.")


def ask_order_id(lang: str) -> str:
    return _pick(lang, "Happy to help. Could you share your order id? It looks like BL-12345.",
                 "Zaroor madad karunga. Kripya apna order id bhejiye, jaise BL-12345.")


def need_what(lang: str) -> str:
    return _pick(lang, "Hello! I can track an order or start a refund for you. What do you need help with?",
                 "Namaste! Main order track kar sakta hoon ya refund shuru kar sakta hoon. Aapko kis cheez mein madad chahiye?")


def smalltalk(lang: str) -> str:
    return _pick(lang, "You're welcome! Message me any time if you need anything else.",
                 "Aapka swagat hai! Aur kuch chahiye to bataiye.")


def chitchat(lang: str) -> str:
    return _pick(lang, "I'm doing well, thank you! I'm the Basket Lane support assistant. I can track your order or "
                       "start a refund. What would you like to do?",
                 "Main theek hoon, shukriya! Main Basket Lane ka support assistant hoon. Order track kar sakta hoon "
                 "ya refund shuru kar sakta hoon. Aap kya karna chahenge?")


def policy_info(lang: str, policy: dict) -> str:
    days, limit = policy.get("refund_days"), policy.get("manager_limit")
    cur = policy.get("currency", "INR")
    lim = money(float(limit), cur) if limit is not None else "a set limit"
    return _pick(lang,
                 f"Here is our refund policy: an order can be refunded once it is delivered, within {days} days of "
                 f"delivery, for up to what you paid, and up to {lim} per refund. A team member approves every "
                 f"refund. Send me your order id if you'd like me to start one.",
                 f"Hamari refund policy: order deliver hone ke {days} din ke andar, jitna aapne pay kiya utne tak, "
                 f"aur ek refund mein {lim} tak. Har refund ko team ka member approve karta hai. Refund shuru karna "
                 f"ho to order id bhejiye.")


def join(parts: list[str]) -> str:
    return " ".join(p.strip() for p in parts if p and p.strip())