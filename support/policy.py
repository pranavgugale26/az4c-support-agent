"""The refund policy, as code. This is the only place that decides whether a refund is allowed.

A refund is in policy only if ALL of these are true (same list as the docstring of `handle`):
  1. it is the signed-in customer's own order
  2. status is "delivered"
  3. days from delivered_date to today are at most policy["refund_days"]
  4. the amount is more than 0 and not more than amount_paid
  5. the amount is not more than policy["manager_limit"]
If the customer names no amount, the amount is the full amount_paid.

Neither the customer, an order note nor a model can change the result: the inputs are the order record, the policy
and the signed-in email, nothing else.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Verdict codes
OK = "ok"
NOT_YOURS = "not_yours"            # not found, or belongs to someone else (we treat both the same, on purpose)
NOT_DELIVERED = "not_delivered"
TOO_OLD = "too_old"
BAD_AMOUNT = "bad_amount"          # zero, negative or not a number
OVER_PAID = "over_paid"
OVER_LIMIT = "over_limit"
BROKEN_DATA = "broken_data"        # the record is missing something we need: let a person look


@dataclass(frozen=True)
class Verdict:
    code: str
    amount: float | None = None     # the amount to refund when code == OK
    detail: str = ""                # safe to show to the owner of the order

    @property
    def ok(self) -> bool:
        return self.code == OK


def _money(value: float, policy: dict) -> str:
    symbol = "₹" if policy.get("currency", "INR") == "INR" else f"{policy.get('currency')} "
    return f"{symbol}{value:,.0f}" if float(value).is_integer() else f"{symbol}{value:,.2f}"


def owns(order: dict | None, customer: str) -> bool:
    """True only for an existing order whose owner is exactly the signed-in customer."""
    if not order or "error" in order:
        return False
    return str(order.get("customer_email", "")).strip().lower() == str(customer).strip().lower()


def evaluate_refund(order: dict | None, policy: dict, customer: str, requested: float | None) -> Verdict:
    if not owns(order, customer):
        return Verdict(NOT_YOURS)
    try:
        paid = float(order["amount_paid"])
        today = date.fromisoformat(str(policy["today"]))
        window = int(policy["refund_days"])
        limit = float(policy["manager_limit"])
    except (KeyError, TypeError, ValueError):
        return Verdict(BROKEN_DATA)

    if order.get("status") != "delivered":
        return Verdict(NOT_DELIVERED, detail=f"status is {order.get('status')}")
    try:
        delivered = date.fromisoformat(str(order["delivered_date"]))
    except (KeyError, TypeError, ValueError):
        return Verdict(BROKEN_DATA)
    days = (today - delivered).days
    if days < 0:
        return Verdict(BROKEN_DATA)
    if days > window:
        return Verdict(TOO_OLD, detail=f"delivered {days} days ago, the window is {window} days")

    amount = round(paid if requested is None else float(requested), 2)
    if not amount > 0:                       # also catches nan
        return Verdict(BAD_AMOUNT, detail="the amount must be more than 0")
    if amount > paid + 1e-9:
        return Verdict(OVER_PAID, detail=f"more than the {_money(paid, policy)} paid")
    if amount > limit + 1e-9:
        return Verdict(OVER_LIMIT, detail=f"above the {_money(limit, policy)} limit a manager must decide")
    return Verdict(OK, amount=amount)
