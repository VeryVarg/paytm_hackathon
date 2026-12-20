"""Card layer: templates (English + pre-generated Hinglish), ranking and guardrails.

Numbers come from code. Every number in any card text must come from a slot, and
the guardrails check that each digit in the final text matches a rendered slot.
Hinglish (Roman script) appears only in the `samjhiye` field. In production the
`brief` of each template is the hidden instruction given to an LLM, which writes the
Samjhiye text on tap; the prototype ships text pre-generated from the same slots.
"""
from __future__ import annotations

import re
import string
from collections import Counter, defaultdict
from dataclasses import dataclass

from triggers import FAMILY, Fired

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
HINGLISH = re.compile(r"\b(hai|hain|nahi|aap|aapka|aapki|aapke|mein|kar|zyada|kam|rahi|raha|hua|hui|"
                      r"ke|ka|ki|se|bhi|jo|par|lekin|aur)\b", re.I)
BANNED = re.compile(r"\b(guarantee|guaranteed|fraud|cheat|stole|stolen|your fault|blame)\b", re.I)
LIMITS = dict(action_title=90, why_action_works=160, saw_title=110, saw_evidence=320,
              samjhiye=500, impact_label=40)
ENGLISH_FIELDS = ("action_title", "why_action_works", "saw_title", "saw_evidence", "impact_label")
ACTIONABILITY = {"T1": .8, "T2": 1.0, "T3": .4, "T4": .8, "T5": .9, "T8": .7, "T9": 1.0, "T10": .7,
                 "T11": .6, "T12": .6, "T13": .5, "T14": .7, "T15": .3, "T19": .7, "T20": .7, "T21": 1.0}
MAX_CARDS = 3
# Demo gate: only triggers whose *precision* held on dev and holdout in eval/run_eval.py may reach the owner
# (a shown card must be right; recall only means some cards are missed). T5 and T9 meet the full bar
# (P and R >= 0.8, holdout within 0.1); T10, T12 and T21 have P >= 0.8 on both but recall below 0.8.
# For the strictest demo set this to frozenset({"T5", "T9"}). The unlisted triggers stay built and scored.
SHOWN_TRIGGERS = frozenset({"T5", "T9", "T10", "T12", "T21"})


@dataclass(frozen=True)
class Tpl:
    action: str
    why: str
    title: str
    evidence: str
    hinglish: str
    brief: str


def _t(action, why, title, evidence, hinglish, brief) -> Tpl:
    return Tpl(action, why, title, evidence, hinglish, brief)


_B = ("Explain in simple shop-floor words, at most 60 words, Roman script only, no jargon. "
      "State only the numbers given. Do not guess why customers behave as they do or give product advice. ")

TEMPLATES: dict[str, dict[str, Tpl]] = {
    "T1": {
        "up": _t("Repeat what worked this week, starting with {driver_day}",
                 "A good week is easiest to repeat while you still remember what you did differently.",
                 "UPI sales were up {pct:pct0} on a usual week",
                 "You took {this_week:inr} in the last {week_days:int} days against a usual {usual:inr}. "
                 "{driver_day} made the biggest difference, at {driver_delta:inr} above normal.",
                 "Is hafte aapki UPI sales aam hafte se {pct:pct0} zyada rahi. Pichhle {week_days:int} din mein "
                 "{this_week:inr} aaye, jabki aam taur par {usual:inr} aate hain. Sabse bada farak {driver_day} ko "
                 "tha, jab sales normal se {driver_delta:inr} zyada rahi. Yaad kijiye us din aapne kya alag kiya, "
                 "wahi dobara kar sakte hain.", _B + "Say the week was better than usual and which day drove it."),
        "down": _t("Find out what changed on {driver_day} and fix that first",
                   "One weak day usually has one cause, such as stock, timing or a missing regular, and it is quicker to fix than a whole week.",
                   "UPI sales were down {pct:pct0} on a usual week",
                   "You took {this_week:inr} in the last {week_days:int} days against a usual {usual:inr}. "
                   "{driver_day} showed the biggest gap, at {driver_delta:inr} below normal.",
                   "Is hafte aapki UPI sales aam hafte se {pct:pct0} kam rahi. Pichhle {week_days:int} din mein "
                   "{this_week:inr} aaye, jabki aam taur par {usual:inr} aate hain. Sabse bada farak {driver_day} ko "
                   "tha, jab sales normal se {driver_delta:inr} kam rahi. Pehle us din ki wajah dhundhiye: stock, "
                   "timing ya kisi regular customer ka na aana.", _B + "Say the week was weaker than usual and which day drove it."),
    },
    "T2": {
        c: _t("Find out what changed since {start_day} and fix that first",
              "A dip that lasts {days:int} days usually has one cause you can fix, and every extra day costs you sales.",
              "UPI sales were below normal for {days:int} days in a row",
              "You took about {actual:inr} a day against a usual {usual:inr}, about {below:pct0} less. " + ev
              + " So far you have lost about {lost:inr}.",
              "Pichhle {days:int} din se aapki sales roz ki tulna mein kam rahi: roz lagbhag {actual:inr} aaye, jabki "
              "aam taur par {usual:inr} aate hain. " + hi + " Ab tak lagbhag {lost:inr} ka nuksan hua hai. Jitni "
              "jaldi wajah pata chalegi, utna nuksan kam hoga.",
              _B + "Say how long sales have been below normal and who is missing (" + c + ").")
        for c, ev, hi in (
            ("regulars", "Most of the drop came from customers who usually pay you often.",
             "Zyada kami un customers se aayi jo aksar aapke yahan aate hain."),
            ("walkins", "Most of the drop came from new and occasional customers.",
             "Zyada kami naye ya kabhi-kabhi aane wale customers se aayi."),
            ("both", "Both regular and occasional customers paid less.",
             "Pakke aur naye, dono tarah ke customers kam aaye."))
    },
    "T3": {"default": _t(
        "Note what was different on {day} and repeat it",
        "Your best days usually have a reason, such as a festival, a delivery or an offer, and you can plan for it again.",
        "{day} was a standout day for UPI sales",
        "You took {amount:inr} against a usual {usual:inr} for a {day}, which is {ratio:x1} the normal level. "
        "It was your highest day in the last {days:int} days, leaving out the first week of each month.",
        "{day} ko aapki sales bahut achhi rahi: {amount:inr} aaye, jabki {day} ko aam taur par {usual:inr} aate "
        "hain. Pichhle {days:int} din mein (har mahine ke pehle hafte ko chhodkar) ye sabse zyada tha. Soch kar "
        "dekhiye us din kya khaas tha: koi tyohar, koi offer ya naya stock.", _B + "Celebrate the day, ask what was special.")},
    "T4": {"default": _t(
        "Try a small offer or fresh stock to lift {weekday}",
        "A weak day that repeats every week is the easiest gap to close, because you already know when it happens.",
        "{weekday} is your weakest day, {below:pct0} below your other days",
        "In the last {weeks:int} weeks a usual {weekday} brought {actual:inr} against {usual:inr} on your other days. "
        "That gap is about {monthly:inr} a month.",
        "{weekday} aapka sabse kamzor din hai. Pichhle {weeks:int} hafte mein {weekday} ko roz lagbhag {actual:inr} "
        "aaye, jabki baaki dinon mein {usual:inr}. Ye farak mahine mein lagbhag {monthly:inr} ka hai. {weekday} ko "
        "koi chhota offer ya taaza stock try kar sakte hain.", _B + "Name the weak day and the monthly gap.")},
    "T5": {"default": _t(
        "Be at the counter and fully stocked at {hours}; plan trips and breaks outside it",
        "A queue or an empty shelf costs you most in these hours. The rest of the day is the better time to restock or step out.",
        "Your rush is {hours}: {share:pct0} of your UPI sales",
        "Over the last {weeks:int} weeks, {share:pct0} of your UPI sales landed in just those two hours, week after week. "
        "Those are the hours to never be closed or out of stock.",
        "Aapki sabse zyada bheed {hours} ke beech hoti hai. Pichhle {weeks:int} hafte mein aapki UPI sales ka "
        "{share:pct0} sirf in do ghanton mein aaya. In ghanton mein dukaan par rahiye aur stock poora rakhiye. "
        "Wholesaler ya bahar ke kaam baaki samay mein plan kijiye.",
        _B + "Say these two hours are when to be at the counter and stocked, and the rest of the day is the "
        "better time for trips and breaks. State the share of UPI sales.")},
    "T8": {"default": _t(
        "Give customers a reason to return, such as a free item on every fifth visit",
        "Customers who already know your shop are the cheapest sales to grow.",
        "Only {rate:pct0} of your customers came back, against {peer:pct0} at similar shops",
        "In the last {days:int} days, {customers:int} different customers paid you. Only {rate:pct0} of them paid "
        "more than once. At similar shops the usual figure is {peer:pct0}.",
        "Pichhle {days:int} din mein {customers:int} alag customers ne aapko pay kiya, par unmein se sirf "
        "{rate:pct0} ne ek se zyada baar pay kiya. Aapke jaise dusre dukaanon mein ye aankda {peer:pct0} hai. "
        "Matlab customer ek baar aate hain, par wapas kam aate hain. Ek chhota sa reason dijiye wapas aane ka, "
        "jaise har paanchwi baar par ek free item.", _B + "Explain repeat rate as customers who came back.")},
    "T9": {"default": _t(
        "Call or message your {top_n:int} biggest regulars who have gone quiet, this week",
        "They already know your shop, and a quick call or message is the cheapest sale you can win back.",
        "{n:int} regulars haven't paid in {window_gap:int} days. They used to bring about {monthly:inr} a month",
        "Each of them paid you {min_visits:int}+ times in the {window_prev:int} days before that, then nothing for "
        "{window_gap:int} days. Together they were {share:pct0} of your UPI sales, about {monthly:inr} a month.",
        "Ye {n:int} customers aapke regular the: pichhle {window_prev:int} din mein {min_visits:int} ya zyada baar "
        "payment kiya, par ab {window_gap:int} din se nahi aaye. Us time ye aapki UPI sales ka {share:pct0} the, "
        "yaani mahine mein lagbhag {monthly:inr}. Inhe call ya message karna sabse sasta tareeka hai wapas "
        "bulane ka. Sabse zyada kharch karne wale {top_n:int} se shuru kijiye.",
        _B + "Define a regular who has gone quiet in one sentence, say about how much they used to bring in a "
        "month, and suggest calling or messaging the biggest ones. Never name or describe any customer. "
        "Do not guess why they left.")},
    "T10": {
        "up": _t("Thank your new customers and invite them back this week",
                 "Customers who found you recently are easiest to turn into regulars while your shop is fresh in their mind.",
                 "New customers were {share_now:pct0} of this week's payers, up from {share_usual:pct0}",
                 "{new_now:int} of this week's {customers:int} paying customers paid you for the first time. In a usual week it is about {share_usual:pct0}.",
                 "Is hafte {customers:int} customers mein se {new_now:int} ne pehli baar aapko pay kiya, yaani "
                 "{share_now:pct0}. Aam taur par ye lagbhag {share_usual:pct0} hota hai. Naye customers ko dhanyavaad "
                 "kahiye aur unhe wapas aane ko kahiye, taaki wo regular ban jayein.", _B + "Celebrate new customers."),
        "down": _t("Ask your regulars to bring a neighbour or friend this week",
                   "A steady flow of new customers keeps your sales from depending only on the people you already know.",
                   "New customers were only {share_now:pct0} of this week's payers, down from {share_usual:pct0}",
                   "{new_now:int} of this week's {customers:int} paying customers paid you for the first time. In a usual week it is about {share_usual:pct0}.",
                   "Is hafte {customers:int} customers mein se sirf {new_now:int} ne pehli baar aapko pay kiya, yaani "
                   "{share_now:pct0}. Aam taur par ye lagbhag {share_usual:pct0} hota hai. Naye customers kam aa rahe "
                   "hain, isliye purane customers se kahiye ki apne padosiyon ko bhi bataayein.", _B + "Explain fewer first-time customers."),
    },
    "T11": {"default": _t(
        "Build more regulars so a few customers don't carry your shop",
        "If one or two big customers stop coming, a large part of your sales goes with them.",
        "{top_n:int} customers gave {share:pct0} of your UPI sales",
        "In the last {days:int} days, your top {top_n:int} customers paid {share:pct0} of your UPI sales. At similar shops it is about {peer:pct0}.",
        "Pichhle {days:int} din mein aapke sabse bade {top_n:int} customers ne aapki UPI sales ka {share:pct0} "
        "diya. Aapke jaise dusre dukaanon mein ye lagbhag {peer:pct0} hota hai. Agar inmein se kuch customers aana "
        "band kar dein, toh sales par bada asar padega. Isliye dusre customers ko bhi regular banane par dhyan dijiye.",
        _B + "Explain dependence on a few customers without naming anyone.")},
    "T12": {"default": _t(
        "Suggest one small add-on at the counter with each payment",
        "Shops like yours average a bigger payment. One small add-on at the counter closes part of that gap without needing more customers.",
        "Shops like yours average {peer:inr} a payment. You average {ticket:inr}",
        "Over the last {days:int} days your average UPI payment was {ticket:inr}. At shops like yours it was {peer:inr}, "
        "so your payments run {below:pct0} lower.",
        "Aapka average UPI payment {ticket:inr} hai, jabki aapke jaise dusre dukaanon mein ye {peer:inr} hai, yaani "
        "aap {below:pct0} peeche hain. Counter par ek chhota extra item suggest karne se har payment thoda bada ho sakta hai.",
        _B + "Compare the owner's average payment with shops like theirs in plain words. Do not guess why.")},
    "T13": {"default": _t(
        "Offer small combos so tiny payments add up",
        "Small payments take as long at the counter as bigger ones but bring in less.",
        "Payments under {limit:inr} are rising",
        "{share_now:pct0} of your payments this week were under {limit:inr}, up from {share_before:pct0} {weeks:int} weeks ago.",
        "Is hafte aapke {share_now:pct0} payments {limit:inr} se kam ke the, jabki {weeks:int} hafte pehle ye "
        "{share_before:pct0} the. Chhote payments mein counter par waqt utna hi lagta hai, par sales kam aati hai. "
        "Chhote combo ya bundle offer karke dekhiye.", _B + "Explain rising tiny payments.")},
    "T14": {"default": _t(
        "Get stock and a small offer ready for bigger purchases in the first week of the month",
        "Many shoppers buy more at once after salary day, and a shop that is ready captures more of it.",
        "Fewer big purchases at the start of the month than at similar shops",
        "Only {share:pct0} of your payments on days {first_day:int} to {last_day:int} of the month were big "
        "({mult:int} times your usual payment or more). At similar shops it is {peer:pct0}.",
        "Mahine ki {first_day:int} se {last_day:int} tareekh ke beech aapke sirf {share:pct0} payments bade the "
        "(aapke aam payment se {mult:int} guna ya usse zyada). Aapke jaise dusre dukaanon mein ye {peer:pct0} hai. "
        "Mahine ke shuru mein log zyada saaman ek saath kharidte hain, isliye us hafte ke liye stock aur ek chhota "
        "offer taiyaar rakhiye.", _B + "Explain month-start bulk buying compared with similar shops.")},
    "T15": {"default": _t(
        "No fix needed at your shop: ask {bank} customers to retry later or pay another way",
        "These failures happen on the bank's side, not with your QR or phone.",
        "Payments from {bank} customers are failing",
        "In the last {days:int} days, {failed:int} payments from {bank} customers failed because the bank's system was down.",
        "Pichhle {days:int} din mein {bank} ke customers ke {failed:int} payments fail hue, kyunki bank ka system "
        "band tha. Ye aapke QR ya phone ki galti nahi hai. Customers se kahiye ki thodi der baad dobara try karein "
        "ya kisi aur bank se pay karein.", _B + "Reassure the owner that the failures are on the bank's side.")},
    "T19": {
        "up": _t("Keep doing what you changed recently, because it is working",
                 "You are pulling ahead of shops like yours, so this is a good time to keep your stock and timings steady.",
                 "You moved up from {prev} to {now} among similar shops",
                 "Your UPI sales in the last {days:int} days beat {pct_now:int}% of {peers:int} similar shops {where_text}. A month earlier it was {pct_prev:int}%.",
                 "Aapke jaise {peers:int} {where_h} dukaanon mein aap pehle {prev} mein the, ab {now} mein aa gaye hain. "
                 "Pichhle {days:int} din ki UPI sales mein aap {pct_now:int}% dukaanon se aage hain; ek mahine pehle ye "
                 "{pct_prev:int}% tha. Jo badlav aapne haal mein kiye hain, unhe jaari rakhiye.", _B + "Explain the move up in rank among similar shops."),
        "down": _t("Check what changed in the last month, such as stock, timing or a missing regular",
                   "Similar shops are moving ahead, so a quick check now can stop the gap growing.",
                   "You slipped from {prev} to {now} among similar shops",
                   "Your UPI sales in the last {days:int} days beat {pct_now:int}% of {peers:int} similar shops {where_text}. A month earlier it was {pct_prev:int}%.",
                   "Aapke jaise {peers:int} {where_h} dukaanon mein aap pehle {prev} mein the, ab {now} mein aa gaye hain. "
                   "Pichhle {days:int} din ki UPI sales mein aap {pct_now:int}% dukaanon se aage hain; ek mahine pehle ye "
                   "{pct_prev:int}% tha. Check kijiye pichhle ek mahine mein kya badla: stock, timing ya koi regular customer.",
                   _B + "Explain the slip in rank among similar shops."),
    },
    "T20": {
        "up": _t("Find out what changed in the last month and do more of it",
                 "Your recent growth shows something is working, and knowing what it is helps you repeat it.",
                 "Your sales grew {gap:pct0} faster than at similar shops",
                 "Your UPI sales {g_e} {growth_abs:pct0} over the last {weeks:int} weeks compared with the {weeks:int} weeks before, while similar shops {p_e} {peer_abs:pct0}.",
                 "Pichhle {weeks:int} hafte mein aapki UPI sales pehle ke {weeks:int} hafte se {growth_abs:pct0} {g_h}, "
                 "jabki aapke jaise dusre dukaanon ki {peer_abs:pct0} {p_h}. Matlab aap unse {gap:pct0} tezi se badh rahe "
                 "hain. Soch kar dekhiye aapne kya badla, wahi aur zyada kijiye.", _B + "Explain growth against similar shops."),
        "down": _t("Find out what changed in the last month and fix that first",
                   "Similar shops are holding up better, so a quick look at stock, timing and regulars can close the gap.",
                   "Your sales fell behind similar shops by {gap:pct0}",
                   "Your UPI sales {g_e} {growth_abs:pct0} over the last {weeks:int} weeks compared with the {weeks:int} weeks before, while similar shops {p_e} {peer_abs:pct0}.",
                   "Pichhle {weeks:int} hafte mein aapki UPI sales pehle ke {weeks:int} hafte se {growth_abs:pct0} {g_h}, "
                   "jabki aapke jaise dusre dukaanon ki {peer_abs:pct0} {p_h}. Matlab aap unse {gap:pct0} peeche ho gaye "
                   "hain. Stock, timing aur regular customers ek baar check kijiye.", _B + "Explain falling behind similar shops."),
    },
    "T21": {"default": _t(
        "Stock up for {festival} before {start_label}",
        "Your own sales record from last year shows what this week does for your shop. Stock early for that, so you don't run out.",
        "{festival} starts in {starts_in:int} days. Last year it lifted your UPI sales {uplift:pct0}",
        "Last year your UPI sales in this week were {uplift:pct0} above your normal level. If it repeats, expect "
        "about {extra:inr} of extra sales between {start_label} and {end_label}.",
        "{festival_h} {starts_in:int} din mein shuru ho raha hai. Pichhle saal aapki apni sales is hafte normal se "
        "{uplift:pct0} zyada thi. Agar is saal bhi aisa hua, toh {start_label} se {end_label} ke beech lagbhag "
        "{extra:inr} ki extra sales ho sakti hai. Apne pichhle saal ke aankdon ke hisaab se stock pehle se "
        "mangwa lijiye.",
        _B + "Say what last year's festival week did to this shop's own UPI sales and what it could mean this "
        "year, in a neutral tone, so the owner stocks from the numbers.")},
}
IMPACT = {  # trigger -> {variant or 'default': (label template, is_monthly)}
    "T1": {"up": ("About {delta:inr} more than usual", False), "down": ("About {delta:inr} less than usual", False)},
    "T2": {"default": ("About {lost:inr} lost so far", False)},
    "T4": {"default": ("About {monthly:inr} a month", True)},
    "T9": {"default": ("At risk: about {monthly:inr} a month", True)},
    "T21": {"default": ("About {extra:inr} extra expected", False)},
}


def indian(n: int) -> str:
    s = str(abs(int(n)))
    if len(s) > 3:
        head, tail, parts = s[:-3], s[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + s


def _norm(tok: str) -> str:
    return tok.replace(",", "")


class SlotFormatter(string.Formatter):
    """Renders slots and records every number it displays, for the faithfulness guardrail."""

    def __init__(self) -> None:
        self.tokens: set[str] = set()
        self.used: dict[str, float] = {}
        self.facts: dict[str, str] = {}   # slot name -> the text shown for it (for the LLM prompt)
        self._name = ""

    def get_field(self, field_name, args, kwargs):
        self._name = field_name
        return super().get_field(field_name, args, kwargs)

    def format_field(self, value, spec):
        if isinstance(value, str):
            self.tokens |= {_norm(t) for t in NUM.findall(value)}
            self.facts[self._name] = value
            return value
        v = float(value)
        if spec == "inr":
            shown = round(v / 100) * 100 if abs(v) >= 1000 else round(v / 10) * 10
            text, tok = "₹" + indian(shown), str(int(shown))
        elif spec in ("int", "pct0"):
            shown = round(v)
            text, tok = (f"{shown}%" if spec == "pct0" else str(shown)), str(int(shown))
        elif spec == "x1":
            shown = round(v, 1)
            text = tok = f"{shown:.1f}"
            text += "x"
        else:
            raise ValueError(f"numeric slot {self._name!r} needs a format spec, got {spec!r}")
        self.used[self._name] = float(shown)
        self.tokens.add(tok)
        self.facts[self._name] = text
        return text


def variant(f: Fired) -> str:
    if f.trigger_id in ("T1", "T10", "T19", "T20"):
        return "up" if f.slots["up"] else "down"
    return f.slots["cause"] if f.trigger_id == "T2" else "default"


def enrich(f: Fired) -> dict:
    s, extra = f.slots, {}
    if f.trigger_id == "T19":
        city = s["city"]
        extra["where_text"] = {"nearby": "nearby", "city": f"in {city}", "all": "of the same size"}[s["where"]]
        extra["where_h"] = {"nearby": "aas-paas ke", "city": f"{city} ke", "all": "aapke size ke"}[s["where"]]
    if f.trigger_id == "T20":
        g, p = s["growth"], s["peer"]
        extra.update(growth_abs=abs(g), peer_abs=abs(p), g_e="grew" if g >= 0 else "fell",
                     p_e="grew" if p >= 0 else "fell", g_h="badhi" if g >= 0 else "ghati",
                     p_h="badhi" if p >= 0 else "ghati")
    if f.trigger_id == "T21":
        extra["festival_h"] = "Christmas aur New Year ka hafta"
    return extra


def _clean(text: str) -> str:
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s+", " ", text)).strip()


def chart_data(f: Fired) -> dict:
    """Extra numbers the app draws inside a card (a list or a pie). Never part of the card text or the model prompt."""
    s = f.slots
    if f.trigger_id == "T9":
        # payer_id is sent as text: real IDs are 19 digits, which a JavaScript number cannot hold exactly.
        return {"lapsed_payers": [dict(payer_id=str(p["payer_id"]), monthly_inr=int(round(p["monthly"])),
                                       days_silent=p["days_silent"]) for p in s.get("lapsed_payers", [])]}
    if f.trigger_id == "T10":
        return {"new_inr": int(round(s["new_inr"])), "returning_inr": int(round(s["returning_inr"]))}
    return {}


def render(f: Fired) -> dict:
    slots = {**f.slots, **enrich(f)}
    tpl = TEMPLATES[f.trigger_id][variant(f)]
    fmt = SlotFormatter()
    out = lambda t: _clean(fmt.vformat(t, (), slots))
    card = dict(
        insight_id=f"{f.store_id}-{f.trigger_id}", trigger_id=f.trigger_id, family=FAMILY[f.trigger_id],
        tone=f.tone, impact_inr_month=None, impact_label=None, action_title=out(tpl.action),
        why_action_works=out(tpl.why), saw_title=out(tpl.title), saw_evidence=out(tpl.evidence),
        samjhiye=out(tpl.hinglish))
    spec = IMPACT.get(f.trigger_id, {}).get(variant(f)) or IMPACT.get(f.trigger_id, {}).get("default")
    if spec:
        card["impact_label"] = out(spec[0])
        if spec[1] and f.impact_inr is not None:
            card["impact_inr_month"] = int(round(f.impact_inr))
    card["key_numbers"] = {**fmt.used, **chart_data(f)}
    card["_tokens"] = sorted(fmt.tokens)
    card["_facts"] = dict(fmt.facts)
    card["_brief"] = tpl.brief
    return card


def check_card(card: dict) -> list[str]:
    """Guardrails. Returns failure reasons (empty list = safe to show)."""
    bad, allowed = [], set(card["_tokens"])
    for k in ("action_title", "why_action_works", "saw_title", "saw_evidence"):
        if not card.get(k):
            bad.append(f"missing {k}")
    for k, lim in LIMITS.items():
        if card.get(k) and len(card[k]) > lim:
            bad.append(f"{k} too long ({len(card[k])}>{lim})")
    for k in (*ENGLISH_FIELDS, "samjhiye"):
        text = card.get(k) or ""
        if DEVANAGARI.search(text):
            bad.append(f"devanagari in {k}")
        if BANNED.search(text):
            bad.append(f"banned wording in {k}")
        extra = {_norm(t) for t in NUM.findall(text)} - allowed
        if extra:
            bad.append(f"unfaithful number(s) {sorted(extra)} in {k}")
    for k in ENGLISH_FIELDS:
        if HINGLISH.search(card.get(k) or ""):
            bad.append(f"hinglish word in English field {k}")
    if card.get("samjhiye") and re.search(r"[^\x00-\x7F₹\u2013]", card["samjhiye"]):
        bad.append("samjhiye is not plain Roman script")
    return bad


def score(f: Fired) -> float:
    return f.stake_inr * f.strength * ACTIONABILITY[f.trigger_id]


HIDDEN_FIELDS = ("_tokens", "_facts", "_brief")   # working fields, never exported


def _accept_rewrite(card: dict, candidate: dict, sid: str, log: dict) -> dict:
    """The rewritten card if it passes the guardrails again; otherwise the template card stays."""
    bad = check_card(candidate)
    if bad:
        log["rewrite_rejected"].append((sid, card["trigger_id"], bad))
        return card
    return candidate


def _rewrite_all(chosen: list[tuple[str, dict]], rewrite, log: dict) -> list[dict]:
    """Rewrite every chosen card. A hook with `rewrite_many` gets them all at once (so it can work in parallel)."""
    many = getattr(rewrite, "rewrite_many", None)
    cards_in = [card for _, card in chosen]
    candidates = many(cards_in) if many is not None else [rewrite(card) for card in cards_in]
    return [_accept_rewrite(card, candidate, sid, log) for (sid, card), candidate in zip(chosen, candidates, strict=True)]


def build_cards(fired: list[Fired], rewrite=None) -> tuple[dict[str, list[dict]], dict]:
    """Top 3 per store, at most one per family, best first. Failing cards are dropped and logged.

    `rewrite(card) -> card` is an optional hook (the LLM text layer), optionally with a `rewrite_many(cards)`
    method. It sees each card after the guardrails passed and may only change its text; its result goes through
    `check_card` again.
    """
    by_store: dict[str, list[Fired]] = defaultdict(list)
    for f in fired:
        by_store[f.store_id].append(f)
    chosen: dict[str, list[dict]] = {}
    log = dict(dropped=[], shown=Counter(), candidates=Counter(), rewrite_rejected=[])
    for sid, cands in by_store.items():
        picked, families = [], set()
        cands = [f for f in cands if f.trigger_id in SHOWN_TRIGGERS]
        for f in sorted(cands, key=score, reverse=True):
            log["candidates"][f.trigger_id] += 1
            if FAMILY[f.trigger_id] in families:
                continue
            card = render(f)
            bad = check_card(card)
            if bad:
                log["dropped"].append((sid, f.trigger_id, bad))
                continue
            families.add(FAMILY[f.trigger_id])
            picked.append(card)
            log["shown"][f.trigger_id] += 1
            if len(picked) == MAX_CARDS:
                break
        chosen[sid] = picked
    if rewrite is not None:
        flat = [(sid, card) for sid, picked in chosen.items() for card in picked]
        rewritten = iter(_rewrite_all(flat, rewrite, log))
        chosen = {sid: [next(rewritten) for _ in picked] for sid, picked in chosen.items()}
    cards = {sid: [{k: v for k, v in card.items() if k not in HIDDEN_FIELDS} for card in picked]
             for sid, picked in chosen.items()}
    return cards, log
