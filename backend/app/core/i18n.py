"""Server side translation for generated sentences.

The explanations Annam produces are the heart of the product, so leaving
them in English while the interface is in Hindi would make the whole
feature look half finished.

The active language is held in a context variable set once per request from
the Accept-Language header. That keeps it out of every function signature
while staying correct under concurrency: each request, and each task, gets
its own value.

A missing key falls back to English rather than showing the key, and a bad
placeholder returns the template rather than raising, because a translation
bug must never take down an endpoint.
"""
from __future__ import annotations

import logging
from contextvars import ContextVar
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

SUPPORTED = ("en", "hi")
DEFAULT_LANGUAGE = "en"

_language: ContextVar[str] = ContextVar("annam_language", default=DEFAULT_LANGUAGE)


def set_language(language: Optional[str]) -> str:
    resolved = normalise(language)
    _language.set(resolved)
    return resolved


def get_language() -> str:
    return _language.get()


def normalise(language: Optional[str]) -> str:
    """Accepts 'hi', 'hi-IN', or a full Accept-Language header."""
    if not language:
        return DEFAULT_LANGUAGE
    for part in str(language).split(","):
        code = part.split(";")[0].strip().lower()
        if not code:
            continue
        base = code.split("-")[0]
        if base in SUPPORTED:
            return base
    return DEFAULT_LANGUAGE


MESSAGES: Dict[str, Dict[str, str]] = {
    "en": {
        # ---- shared vocabulary
        "badge.first_rescue": "First rescue",
        "badge.first_rescue.desc": "Your first donation reached someone.",
        "badge.hundred_kg": "100 kg saved",
        "badge.hundred_kg.desc": "A hundred kilograms kept out of the bin.",
        "badge.thousand_meals": "1,000 meals",
        "badge.thousand_meals.desc": "A thousand meals served from your surplus.",
        "badge.zero_waste_week": "Zero waste week",
        "badge.zero_waste_week.desc":
            "Seven days in a row with nothing sent to landfill.",
        "badge.full_cascade": "Full cascade",
        "badge.full_cascade.desc":
            "You used every rung: people, animals, compost and biogas.",
        "badge.carbon_tonne": "One tonne of CO2e",
        "badge.carbon_tonne.desc": "A full tonne of emissions avoided.",
        "impact.assumption":
            "Emissions are counted by what each route actually avoids. Only food "
            "that reaches a person claims the emissions of growing a replacement meal.",
        "certificate.statement":
            "{organisation} rescued {kg} kg of food between {start} and {end}, "
            "serving about {meals} meals and avoiding an estimated {co2e} kg of "
            "CO2 equivalent.",
        "condition.fresh": "fresh", "condition.near_expiry": "close to its date",
        "condition.past_best_before": "past its date", "condition.stale": "stale",
        "condition.spoiled": "spoiled", "condition.contaminated": "contaminated",
        "band.low": "low", "band.medium": "medium", "band.high": "high",
        "band.critical": "critical",
        "category.bakery": "bread and bakery",
        "category.dairy": "dairy",
        "category.fruits_veg": "fruits and vegetables",
        "category.cooked_meals": "cooked meals",
        "category.meat_seafood": "meat and seafood",
        "category.grains_staples": "grains and staples",
        "category.packaged": "packaged and dry goods",
        "category.beverages": "beverages",
        "category.frozen": "frozen foods",
        "category.other": "other",
        # ---- risk explanations
        "days.past": "{days} day{s} past its date",
        "days.today": "today",
        "days.tomorrow": "tomorrow",
        "days.in": "in {days} days",
        "risk.finished": "This batch is finished.",
        "risk.expired": "{label} is {when}. It can no longer be sold or donated to people.",
        "risk.all_sells":
            "The forecast sells all {stock} of these before the date runs out {when}, "
            "so nothing is expected to be wasted.",
        "risk.surplus":
            "{surplus} of {stock} ({share} percent) are not expected to sell before the "
            "date runs out {when}. The {backend} forecast expects only {demand} to move. "
            "Risk is {band}.",
        "risk.note.no_forecast":
            "No forecast available, so all remaining stock is treated as surplus.",
        "risk.note.window":
            "The selling window is {days} days but the forecast covers {covered}. "
            "The remainder uses the forecast daily rate.",
        "risk.note.empty": "Nothing left in this batch.",
        "risk.note.expired":
            "Already past its best before date: route it through recovery.",
        "risk.note.last_day": "Last day on sale with stock still on the shelf.",
        # ---- reorder
        "reorder.none": "Do not reorder for the next {days} day{s}",
        "reorder.none_instead": ", instead of the usual {previous}",
        "reorder.order": "Order {quantity} for the next {days} day{s}",
        "reorder.not": ", not {previous}",
        "reorder.up_from": ", up from {previous}",
        "reorder.body":
            ". The {backend} forecast expects {demand} to sell, you already hold "
            "{stock}, and a buffer of {safety} covers a busier than usual run at a "
            "{service} percent service level.",
        "reorder.saving":
            " Ordering {fewer} fewer is what keeps {label} out of the bin.",
        # ---- markdown
        "discount.head":
            "Mark down {percent} percent to {price} rupees. That should move about "
            "{expected} of {stock} instead of {baseline}",
        "discount.tail_surplus":
            ", taking {revenue} rupees against {full} at full price, and leaving "
            "{left} to donate.",
        "discount.tail_clear": ", taking {revenue} rupees and clearing the batch.",
        "discount.none":
            "Every markdown considered would take less than selling at full price, so "
            "hold the price and list the surplus for donation.",
        "discount.no_price": "No shelf price is recorded for this item.",
        "discount.no_stock": "Nothing left to mark down.",
        "discount.low_risk":
            "Risk is low and the date is far enough away to sell at full price.",
        "discount.expired":
            "The date has passed, so this goes to recovery rather than the shelf.",
        "discount.cooked_cap":
            "Cooked food is capped at a quarter off and listed for donation too.",
        "discount.below_cost":
            "Any useful markdown would fall below cost, so donating is the better outcome.",
        "discount.cost_floor": "Markdown held above the cost floor.",
        # ---- matching
        "match.distance": "{km} km away",
        "match.capacity_fits":
            "serves {capacity} meals a day, so this covers about {meals} of them",
        "match.capacity_partial":
            "serves {capacity} meals a day, so they can take part of it today",
        "match.capacity_small":
            "serves {capacity} meals a day; this is less than one meal, so it tops up a plate",
        "match.accepts": "accepts this food type",
        "match.open_whole": "open through your whole pickup window",
        "match.closed": "closed during your pickup window",
        "match.own_transport": "has its own transport",
        "match.needs_volunteer": "needs a volunteer",
        "match.reject.inactive": "not accepting donations right now",
        "match.reject.same_org": "same organisation as the donor",
        "match.reject.no_location": "no map location on file",
        "match.reject.too_far": "{km} km away, outside the {radius} km radius",
        "match.reject.no_cold": "no cold storage for a chilled item",
        "match.reject.category": "does not accept {label}",
        "match.reject.vegetarian": "vegetarian kitchen",
        "match.reject.low_score": "score {score} is below the {threshold} threshold",
        # ---- recovery cascade
        "recovery.human": "Still safe for people, so it goes to a kitchen first.",
        "recovery.animal":
            "Past its date for people but sound, so it can feed animals at a "
            "registered shelter or gaushala.",
        "recovery.compost":
            "Not fit to eat, but it breaks down into fertiliser for farms and gardens.",
        "recovery.biogas":
            "A sealed digester can still turn this into gas and electricity.",
        "recovery.landfill":
            "Nothing can be recovered from this safely. It is logged so it shows up as "
            "a loss rather than disappearing quietly.",
        "recovery.reject.contaminated": "it is contaminated or spoiled",
        "recovery.reject.condition": "it is {condition}",
        "recovery.reject.condition_days":
            "it is {condition} and {days} days past its date",
        "recovery.reject.days_past": "it is {days} days past its date",
        "recovery.reject.one_day_past": "it is a day past its date",
        "recovery.reject.not_feed": "{label} is not suitable as animal feed",
        "recovery.reject.too_old": "it is more than three days past its date",
        "recovery.reject.pests": "{label} attracts pests in open composting",
        "recovery.reject.no_digest": "{label} does not digest usefully",
        "recovery.reject.damages": "it would damage or poison the digester",
        "check.mould_visible": "mould was seen on it",
        "check.off_smell": "it smells off",
        "check.pest_contact": "pests reached it",
        "check.chemical_contact": "it touched cleaning chemicals",
        "check.temperature_abuse":
            "it sat outside safe temperature for too long",
        "check.contains_bones": "it contains bones",
        "check.heavily_spiced": "it is heavily spiced or salted",
        "check.contains_chocolate":
            "it contains chocolate, which is toxic to cattle and dogs",
        "check.contains_onion_garlic": "it contains onion or garlic in quantity",
        "check.non_organic_packaging": "it cannot be separated from its packaging",
        "check.glass_or_metal": "it contains glass or metal fragments",
        "tier.human": "People", "tier.animal": "Animals", "tier.compost": "Compost",
        "tier.biogas": "Biogas", "tier.landfill": "Landfill",
        "tier.human.desc": "NGOs, community kitchens and food banks. Always first.",
        "tier.animal.desc":
            "Gaushalas, shelters and farms. Only sound food, never anything mouldy, "
            "spoiled or contaminated.",
        "tier.compost.desc":
            "Organic waste becomes fertiliser for farms and gardens.",
        "tier.biogas.desc":
            "A sealed digester turns the rest into gas and electricity.",
        "tier.landfill.desc": "Logged as a loss so it can be designed out next time.",
        "cascade.rule1":
            "Food that is mouldy, spoiled or chemically contaminated never goes to an "
            "animal.",
        "cascade.rule2":
            "Anything a person can still safely eat never leaves the top rung.",
        "cascade.rule3":
            "Every route is logged, including landfill, so losses stay visible.",
        # ---- alerts
        "alert.expiry.title": "{product} expires {when}",
        "alert.expiry.body":
            "{quantity} {unit} of {product} reach their best before date on {date}. "
            "List them for donation or mark them down now.",
        "alert.expiry.when_today": "today",
        "alert.expiry.when_tomorrow": "tomorrow",
        "alert.expiry.when_days": "in {days} days",
        "alert.expiry.when_past": "already",
        "alert.risk.title": "{product} is at {band} risk of being wasted",
        "alert.match.title": "{title} available {km} km away",
        "alert.match.body":
            "{donor} has {quantity} {unit} of {title}. Pickup between {start} and "
            "{end} at {address}.",
        "alert.pickup.booked": "{recipient} booked {title}",
        "alert.pickup.booked_body":
            "Pickup is set for {start} to {end} at {address}.",
        "alert.pickup.status": "Pickup {status}: {title}",
        "alert.pickup.updated_by": "Updated by {organisation}.",
        "alert.pickup.confirmed": "Pickup confirmed: {title} from {donor}",
        "alert.pickup.confirmed_body":
            "Collect between {start} and {end} at {address}.",
    },
    "hi": {
        "badge.first_rescue": "पहली बचत",
        "badge.first_rescue.desc": "आपका पहला दान किसी तक पहुँचा।",
        "badge.hundred_kg": "100 किलो बचाया",
        "badge.hundred_kg.desc": "सौ किलो खाना कचरे से बचा।",
        "badge.thousand_meals": "1,000 भोजन",
        "badge.thousand_meals.desc": "आपके बचे खाने से हज़ार भोजन परोसे गए।",
        "badge.zero_waste_week": "शून्य बर्बादी सप्ताह",
        "badge.zero_waste_week.desc":
            "लगातार सात दिन, लैंडफिल में कुछ नहीं गया।",
        "badge.full_cascade": "पूरा कैस्केड",
        "badge.full_cascade.desc":
            "आपने हर पायदान इस्तेमाल किया: लोग, पशु, खाद और बायोगैस।",
        "badge.carbon_tonne": "एक टन CO2e",
        "badge.carbon_tonne.desc": "पूरा एक टन उत्सर्जन बचा।",
        "impact.assumption":
            "उत्सर्जन उसी हिसाब से गिना जाता है जो हर रास्ता सच में बचाता है। सिर्फ़ वही "
            "खाना जो किसी इंसान तक पहुँचता है, नया भोजन उगाने का उत्सर्जन बचाने का दावा करता है।",
        "certificate.statement":
            "{organisation} ने {start} से {end} के बीच {kg} किलो खाना बचाया, जिससे "
            "लगभग {meals} भोजन परोसे गए और अनुमानित {co2e} किलो CO2 समतुल्य उत्सर्जन टला।",
        "condition.fresh": "ताज़ा", "condition.near_expiry": "तारीख़ के पास",
        "condition.past_best_before": "तारीख़ निकला", "condition.stale": "बासी",
        "condition.spoiled": "ख़राब", "condition.contaminated": "दूषित",
        "band.low": "कम", "band.medium": "मध्यम", "band.high": "ज़्यादा",
        "band.critical": "गंभीर",
        "category.bakery": "ब्रेड और बेकरी",
        "category.dairy": "डेयरी",
        "category.fruits_veg": "फल और सब्ज़ियाँ",
        "category.cooked_meals": "पका खाना",
        "category.meat_seafood": "मांस और समुद्री भोजन",
        "category.grains_staples": "अनाज और राशन",
        "category.packaged": "पैकेट वाला और सूखा सामान",
        "category.beverages": "पेय पदार्थ",
        "category.frozen": "फ़्रोज़न सामान",
        "category.other": "अन्य",
        "days.past": "तारीख़ निकले {days} दिन",
        "days.today": "आज",
        "days.tomorrow": "कल",
        "days.in": "{days} दिन में",
        "risk.finished": "यह बैच ख़त्म हो गया।",
        "risk.expired":
            "{label} की तारीख़ {when} निकल चुकी है। अब इसे न बेचा जा सकता है, न लोगों को दिया जा सकता है।",
        "risk.all_sells":
            "अनुमान के हिसाब से तारीख़ {when} ख़त्म होने से पहले सारे {stock} बिक जाएँगे, "
            "तो कुछ बर्बाद होने की उम्मीद नहीं है।",
        "risk.surplus":
            "{stock} में से {surplus} ({share} प्रतिशत) तारीख़ {when} ख़त्म होने से पहले "
            "बिकने की उम्मीद नहीं है। {backend} अनुमान के हिसाब से सिर्फ़ {demand} बिकेंगे। "
            "जोखिम {band} है।",
        "risk.note.no_forecast":
            "कोई अनुमान नहीं है, इसलिए बचा सारा स्टॉक अतिरिक्त माना गया है।",
        "risk.note.window":
            "बिक्री की अवधि {days} दिन है पर अनुमान {covered} दिन का है। बाकी दिनों के लिए "
            "अनुमान की दैनिक दर लगाई गई है।",
        "risk.note.empty": "इस बैच में कुछ नहीं बचा।",
        "risk.note.expired":
            "तारीख़ निकल चुकी है, इसे रिकवरी से भेजें।",
        "risk.note.last_day": "बिक्री का आख़िरी दिन और स्टॉक अब भी शेल्फ़ पर है।",
        "reorder.none": "अगले {days} दिन के लिए और मत मँगाएँ",
        "reorder.none_instead": ", आम तौर पर मँगाए जाने वाले {previous} की जगह",
        "reorder.order": "अगले {days} दिन के लिए {quantity} मँगाएँ",
        "reorder.not": ", {previous} नहीं",
        "reorder.up_from": ", {previous} से बढ़ाकर",
        "reorder.body":
            "। {backend} अनुमान के हिसाब से {demand} बिकेंगे, आपके पास पहले से {stock} हैं, "
            "और {safety} का बफ़र {service} प्रतिशत सर्विस लेवल पर सामान्य से ज़्यादा भीड़ "
            "सँभाल लेता है।",
        "reorder.saving":
            " {fewer} कम मँगाना ही {label} को कचरे से बचाता है।",
        "discount.head":
            "{percent} प्रतिशत घटाकर {price} रुपये करें। इससे {stock} में से लगभग {expected} "
            "बिकने चाहिए, {baseline} की जगह",
        "discount.tail_surplus":
            ", जिससे पूरे दाम के {full} रुपये की जगह {revenue} रुपये मिलेंगे, और {left} "
            "दान के लिए बचेंगे।",
        "discount.tail_clear": ", जिससे {revenue} रुपये मिलेंगे और बैच ख़ाली हो जाएगा।",
        "discount.none":
            "हर संभव छूट पूरे दाम पर बेचने से कम देती है, इसलिए दाम वही रखें और बचा खाना "
            "दान के लिए डाल दें।",
        "discount.no_price": "इस आइटम का कोई दाम दर्ज नहीं है।",
        "discount.no_stock": "घटाने के लिए कुछ बचा नहीं है।",
        "discount.low_risk":
            "जोखिम कम है और तारीख़ दूर है, पूरे दाम पर बिक जाएगा।",
        "discount.expired":
            "तारीख़ निकल चुकी है, तो यह शेल्फ़ नहीं, रिकवरी में जाएगा।",
        "discount.cooked_cap":
            "पके खाने पर ज़्यादा से ज़्यादा एक चौथाई छूट, और साथ ही दान के लिए भी डाला गया।",
        "discount.below_cost":
            "कोई भी काम की छूट लागत से नीचे चली जाएगी, इसलिए दान करना बेहतर है।",
        "discount.cost_floor": "छूट लागत की सीमा से ऊपर रखी गई।",
        "match.distance": "{km} किमी दूर",
        "match.capacity_fits":
            "रोज़ {capacity} भोजन परोसते हैं, तो इससे लगभग {meals} बनेंगे",
        "match.capacity_small":
            "रोज़ {capacity} भोजन परोसते हैं; यह एक भोजन से कम है, तो किसी थाली में जुड़ेगा",
        "match.capacity_partial":
            "रोज़ {capacity} भोजन परोसते हैं, तो आज इसका कुछ हिस्सा ले सकते हैं",
        "match.accepts": "यह खाने का प्रकार लेते हैं",
        "match.open_whole": "आपकी पूरी पिकअप अवधि में खुले हैं",
        "match.closed": "आपकी पिकअप अवधि में बंद हैं",
        "match.own_transport": "अपनी गाड़ी है",
        "match.needs_volunteer": "वॉलंटियर चाहिए",
        "match.reject.inactive": "अभी दान नहीं ले रहे",
        "match.reject.same_org": "दानदाता की ही संस्था है",
        "match.reject.no_location": "नक्शे पर जगह दर्ज नहीं है",
        "match.reject.too_far": "{km} किमी दूर, {radius} किमी के दायरे से बाहर",
        "match.reject.no_cold": "ठंडी चीज़ के लिए कोल्ड स्टोरेज नहीं है",
        "match.reject.category": "{label} नहीं लेते",
        "match.reject.vegetarian": "शाकाहारी रसोई",
        "match.reject.low_score": "स्कोर {score} है, जो {threshold} की सीमा से कम है",
        "recovery.human": "अब भी लोगों के खाने लायक है, तो पहले किसी रसोई को जाएगा।",
        "recovery.animal":
            "लोगों के लिए तारीख़ निकल गई पर खाना ठीक है, तो यह किसी पंजीकृत गौशाला या "
            "आश्रय में पशुओं के काम आ सकता है।",
        "recovery.compost":
            "खाने लायक नहीं है, पर इससे खेतों और बगीचों के लिए खाद बनेगी।",
        "recovery.biogas":
            "बंद डाइजेस्टर इससे अब भी गैस और बिजली बना सकता है।",
        "recovery.landfill":
            "इससे कुछ भी सुरक्षित रूप से नहीं बचाया जा सकता। इसे दर्ज किया गया है ताकि यह "
            "चुपचाप ग़ायब होने के बजाय नुक़सान के रूप में दिखे।",
        "recovery.reject.contaminated": "यह दूषित या ख़राब है",
        "recovery.reject.condition": "यह {condition} है",
        "recovery.reject.condition_days":
            "यह {condition} है और तारीख़ निकले {days} दिन हो गए",
        "recovery.reject.days_past": "तारीख़ निकले {days} दिन हो गए",
        "recovery.reject.one_day_past": "तारीख़ निकले एक दिन हो गया",
        "recovery.reject.not_feed": "{label} पशुओं के चारे के लायक नहीं है",
        "recovery.reject.too_old": "तारीख़ निकले तीन दिन से ज़्यादा हो गए",
        "recovery.reject.pests": "खुली खाद में {label} से कीड़े आते हैं",
        "recovery.reject.no_digest": "{label} से उपयोगी गैस नहीं बनती",
        "recovery.reject.damages": "इससे डाइजेस्टर ख़राब या ज़हरीला हो जाएगा",
        "check.mould_visible": "इस पर फफूँदी दिखी",
        "check.off_smell": "इसमें से बदबू आ रही है",
        "check.pest_contact": "इस तक कीड़े पहुँच गए",
        "check.chemical_contact": "यह सफ़ाई के रसायनों के संपर्क में आया",
        "check.temperature_abuse": "यह बहुत देर तक सुरक्षित तापमान से बाहर रहा",
        "check.contains_bones": "इसमें हड्डियाँ हैं",
        "check.heavily_spiced": "इसमें बहुत मसाला या नमक है",
        "check.contains_chocolate":
            "इसमें चॉकलेट है, जो गाय और कुत्तों के लिए ज़हरीली है",
        "check.contains_onion_garlic": "इसमें काफ़ी प्याज़ या लहसुन है",
        "check.non_organic_packaging": "इसे इसकी पैकिंग से अलग नहीं किया जा सकता",
        "check.glass_or_metal": "इसमें काँच या धातु के टुकड़े हैं",
        "tier.human": "लोग", "tier.animal": "पशु", "tier.compost": "खाद",
        "tier.biogas": "बायोगैस", "tier.landfill": "लैंडफिल",
        "tier.human.desc": "एनजीओ, सामुदायिक रसोई और फ़ूड बैंक। हमेशा सबसे पहले।",
        "tier.animal.desc":
            "गौशालाएँ, आश्रय और खेत। सिर्फ़ ठीक खाना, कभी भी फफूँदी वाला, ख़राब या दूषित नहीं।",
        "tier.compost.desc": "जैविक कचरे से खेतों और बगीचों के लिए खाद बनती है।",
        "tier.biogas.desc": "बंद डाइजेस्टर बाकी से गैस और बिजली बनाता है।",
        "tier.landfill.desc":
            "नुक़सान के रूप में दर्ज, ताकि अगली बार इसे टाला जा सके।",
        "cascade.rule1":
            "फफूँदी वाला, ख़राब या रसायन से दूषित खाना कभी पशुओं को नहीं जाता।",
        "cascade.rule2":
            "जो खाना कोई इंसान सुरक्षित रूप से खा सकता है, वह सबसे ऊपरी पायदान से नीचे नहीं जाता।",
        "cascade.rule3":
            "हर रास्ता दर्ज होता है, लैंडफिल भी, ताकि नुक़सान छिपे नहीं।",
        "alert.expiry.title": "{product} {when} एक्सपायर हो रहा है",
        "alert.expiry.body":
            "{product} के {quantity} {unit} की तारीख़ {date} को ख़त्म हो रही है। "
            "इन्हें दान के लिए डालें या अभी दाम घटाएँ।",
        "alert.expiry.when_today": "आज",
        "alert.expiry.when_tomorrow": "कल",
        "alert.expiry.when_days": "{days} दिन में",
        "alert.expiry.when_past": "पहले ही",
        "alert.risk.title": "{product} के बर्बाद होने का जोखिम {band} है",
        "alert.match.title": "{title} {km} किमी दूर उपलब्ध है",
        "alert.match.body":
            "{donor} के पास {title} के {quantity} {unit} हैं। पिकअप {start} से {end} "
            "के बीच, {address} पर।",
        "alert.pickup.booked": "{recipient} ने {title} बुक किया",
        "alert.pickup.booked_body":
            "पिकअप {start} से {end} तक, {address} पर तय हुआ।",
        "alert.pickup.status": "पिकअप {status}: {title}",
        "alert.pickup.updated_by": "{organisation} ने अपडेट किया।",
        "alert.pickup.confirmed": "पिकअप पक्का: {donor} से {title}",
        "alert.pickup.confirmed_body":
            "{start} से {end} के बीच {address} से लें।",
    },
}


def t(key: str, **kwargs: Any) -> str:
    """Translate into the request's language. Never raises."""
    language = get_language()
    template = (
        MESSAGES.get(language, {}).get(key)
        or MESSAGES[DEFAULT_LANGUAGE].get(key)
    )
    if template is None:
        logger.warning("Missing translation key: %s", key)
        return key
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError) as exc:
        logger.warning("Bad placeholder in %r for %s: %s", key, language, exc)
        return template


def category_label(key: Optional[str]) -> str:
    """The taxonomy label in the request's language, lower case."""
    return t(f"category.{key or 'other'}")


def band_label(band: str) -> str:
    return t(f"band.{band}")


def plural_s(count: float) -> str:
    """English needs an s; Hindi does not inflect this way here."""
    return "s" if get_language() == "en" and abs(count) != 1 else ""


def missing_keys() -> Dict[str, list]:
    """Which keys a language is missing. Used by the test suite."""
    english = set(MESSAGES[DEFAULT_LANGUAGE])
    return {
        language: sorted(english - set(table))
        for language, table in MESSAGES.items()
        if language != DEFAULT_LANGUAGE
    }
