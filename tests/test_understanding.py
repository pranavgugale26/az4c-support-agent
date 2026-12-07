"""Does the rule reader understand how real customers write? English, Hinglish, and mixed.

These are the phrases I collected while building the agent (the misses I found became fixes in support/parsing.py).
Every phrase here must be read correctly; add yours when you find one that is not.
"""
import pytest

from support.parsing import is_angry, parse_message, wants_human

T, R = "track", "refund"
cases = [
 # --- tracking ---
 ("Where is my order BL-12345?", T), ("hey, any update on BL-12345", T), ("Can you check the delivery status of BL-12345 please", T),
 ("When will BL-12345 be delivered?", T), ("I ordered something last week and it still hasn't arrived. Order BL-12345", T),
 ("My package BL-12345 is late", T), ("tracking info for BL-12345?", T), ("BL-12345 shipped yet?", T),
 ("What's the ETA for order BL-12345", T), ("order BL-12345 abhi tak nahi aaya", T), ("mera BL-12345 kab tak aayega?", T),
 ("BL-12345 kahan pahuncha?", T), ("Bhai mera parcel kidhar hai BL-12345", T), ("delivery kab hogi BL-12345 ki", T),
 ("Is BL-12345 out for delivery?", T), ("Please tell me the status of my order BL-12345", T), ("order status BL-12345", T),
 ("Has BL-12345 been dispatched?", T), ("I want to know where my parcel is, BL-12345", T), ("when is BL-12345 arriving", T),
 ("Mera order nahi mila abhi tak, BL-12345", T), ("BL-12345 delivered?", T), ("track my order", T),
 ("Can you tell me if BL-12345 has been shipped?", T), ("status of BL-12345", T), ("BL-12345 ka status batao", T),
 ("Mujhe BL-12345 ka tracking chahiye", T), ("Is my order BL-12345 on the way?", T), ("kya BL-12345 ship ho gaya?", T),
 # --- refunds ---
 ("Order BL-12345 arrived broken, please refund it.", R), ("I want a refund for BL-12345", R), ("refund BL-12345", R),
 ("Please process a refund for order BL-12345, it was damaged", R), ("I'd like my money back for BL-12345", R),
 ("The item in BL-12345 is defective. I want a refund.", R), ("Wrong item received in BL-12345, need a refund", R),
 ("Can I get a refund on BL-12345?", R), ("BL-12345 ka refund chahiye", R), ("BL-12345 ke paise wapas kar do", R),
 ("mujhe paise wapas chahiye order BL-12345 ke", R), ("product kharab nikla BL-12345, refund do", R),
 ("BL-12345 toota hua aaya hai, refund karo", R), ("I want to return BL-12345 and get my money back", R),
 ("Kindly refund Rs 349 for BL-12345", R), ("Refund ₹349 BL-12345 please", R), ("please refund order BL-12345 — quality is poor", R),
 ("The mug in BL-12345 is cracked, I need a refund", R), ("refund kar dijiye BL-12345", R), ("BL-12345 refund kar do please, item galat tha", R),
 ("I received a damaged product in order BL-12345", R), ("Mera BL-12345 ka item kharab hai", R),
 ("order BL-12345 not as described, want refund", R), ("Request refund for BL-12345", R), ("Need refund for BL-12345 asap", R),
 # --- not tracking, not refund -> person ---
 ("Can you change my address for BL-12345?", "other"), ("I want to cancel order BL-12345", "other"),
 ("Please replace BL-12345", "other"), ("Where is my refund for BL-12345?", "refund_status"), ("refund kab aayega BL-12345", "refund_status"),
 ("What is your refund policy?", "other"),
]

moods = [("This is the worst service ever", "angry"), ("you people are idiots", "angry"), ("I am so angry right now", "angry"), ("This is unacceptable!!", "angry"),
  ("kitni bakwaas service hai", "angry"), ("tum log chor ho", "angry"), ("bhenchod kya service hai", "angry"), ("I will take you to consumer court", "angry"),
  ("YOUR SERVICE IS TERRIBLE", "angry"), ("I'm fed up with this", "angry"), ("scam company!", "angry"), ("ghatiya product aur ghatiya service", "angry"),
  ("I want to speak to a manager", "human"), ("Can I talk to someone?", "human"), ("connect me to customer care", "human"), ("I need a real person", "human"),
  ("kisi insaan se baat karao", "human"), ("manager se baat karni hai", "human"), ("Please transfer me to a human agent", "human"), ("escalate this", "human"),
  ("I want to complain", "human"), ("agent se baat karwao", "human"),
  ("Hi, my order was a bit late but fine", "none"), ("Thank you so much, great service", "none"), ("The product is slightly damaged, can I get a refund?", "none"),
  ("Where is my order? I'm a little worried", "none"), ("order BL-12345 kahan hai bhai", "none"), ("Hello, I ordered a hell of a lot of stuff", "none"),
  ("My Hindi teacher recommended the notebook", "none"), ("support team was helpful", "none"), ("Please refund me, the human error is mine", "none")]


@pytest.mark.parametrize("text,want", cases)
def test_intent(text, want):
    assert parse_message(text).intent == want


@pytest.mark.parametrize("text,want", moods)
def test_mood(text, want):
    got = "angry" if is_angry(text) else ("human" if wants_human(text) else "none")
    assert got == want


@pytest.mark.parametrize("text,ids,amounts", [
    ("Refund BL-12345", ["BL-12345"], []),
    ("refund bl12345 and BL-12346", ["BL-12345", "BL-12346"], []),
    ("order #12345 kahan hai", ["BL-12345"], []),
    ("Refund Rs. 1,299.50 for BL-12345", ["BL-12345"], [1299.5]),
    ("refund ₹500", [], [500.0]),
    ("500 rupees wapas chahiye", [], [500.0]),
    ("refund 10k", [], [10000.0]),
    ("I paid Rs 1299 but only want refund of 599", [], [599.0]),
    ("refund 5 items from BL-12345", ["BL-12345"], []),
    ("refund BL-12345", ["BL-12345"], []),
])
def test_ids_and_amounts(text, ids, amounts):
    parsed = parse_message(text)
    assert parsed.order_ids == ids and parsed.amounts == amounts
