"""The screens people use while standing at a sewing line, in English or in Urdu.

One language at a time: the switch in the top bar sets it and the choice is kept on that
phone (a cookie), because a line's phone is shared. A page offers the switch by calling
`offer()`; pages that have not been translated stay in English, menu included, so no screen
mixes the two. To translate another page, call `offer()` in its view, wrap its text in
`tr()`, and add the words here. A phrase without Urdu shows in English.

Names a factory typed itself (sites, orders, its own stop reasons) are shown as typed.
"""

import re

from flask import g, has_app_context, has_request_context, request

COOKIE = "recalltrace-language"
LANGUAGES = {"en": "English", "ur": "اردو"}

WORDS = {
    # Home tiles
    "Record an hour": "گھنٹے کا کام لکھیں",
    "Line stopped": "لائن رک گئی",
    "Quality check": "کوالٹی چیک",
    "Scan a bundle": "بنڈل اسکین کریں",
    "Rolls and dye batches": "رول اور رنگائی",
    "Report a breakdown": "مشین کی خرابی بتائیں",
    "Maintenance jobs": "مرمت کے کام",
    "Factory map": "فیکٹری کا نقشہ",
    "Alerts": "انتباہ",
    "Planning board": "پلاننگ بورڈ",
    "Production orders": "پروڈکشن آرڈر",
    "Line balancing": "لائن بیلنسنگ",
    "Investigations": "تحقیقات",
    "Dashboard": "ڈیش بورڈ",
    "Team and access": "ٹیم اور رسائی",
    "Good pieces and rejects for your line.": "اپنی لائن کے اچھے اور خراب پیس۔",
    "Say why, and for how long.": "وجہ اور وقت بتائیں۔",
    "Pieces checked and defects found.": "کتنے پیس چیک کیے اور کیا خرابی ملی۔",
    "Issue a bundle to a line or mark it sewn.": "بنڈل لائن کو دیں یا سلا ہوا لکھیں۔",
    "Record rolls, load and finish batches.": "رول لکھیں، رنگائی شروع اور ختم کریں۔",
    "A machine stopped? Tell maintenance here.": "مشین رک گئی؟ مرمت والوں کو یہاں بتائیں۔",
    "Open tickets and preventive work due.": "جو مرمت باقی ہے اور جو سروس ہونی ہے۔",
    "Which department is full, and which orders are late.": "کون سا شعبہ بھرا ہے اور کون سے آرڈر لیٹ ہیں۔",
    "Add an order and see when it will finish.": "آرڈر ڈالیں اور دیکھیں کب مکمل ہوگا۔",
    "Share the work evenly on each sewing line.": "ہر لائن پر کام برابر بانٹیں۔",
    "Trace a problem lot to every shipment.": "خراب لاٹ کو ہر شپمنٹ تک ڈھونڈیں۔",
    "See every department working, live.": "ہر شعبے کا کام ابھی دیکھیں۔",
    "Capacity, efficiency, downtime and orders at risk.": "گنجائش، کارکردگی، رکا ہوا وقت اور لیٹ آرڈر۔",
    "Problems the factory checks found.": "فیکٹری میں ملنے والے مسئلے۔",
    "Give each person the right job role.": "ہر شخص کو اس کا کام دیں۔",
    "Hello, {name}": "سلام، {name}",
    "Hello": "سلام",
    "unresolved alerts": "مسئلے ابھی باقی ہیں",
    "unresolved alert": "مسئلہ ابھی باقی ہے",
    "machine problems": "مشینوں کے مسئلے",
    "machine problem": "مشین کا مسئلہ",
    "quality problems": "کوالٹی کے مسئلے",
    "quality problem": "کوالٹی کا مسئلہ",
    "problems on your line": "مسئلے آپ کی لائن پر",
    "problem on your line": "مسئلہ آپ کی لائن پر",
    "Choose your line": "اپنی لائن چنیں",
    "What would you like to do?": "آپ کیا کرنا چاہتے ہیں؟",
    "No job role yet": "ابھی کوئی کام نہیں دیا گیا",
    "Ask your administrator to give you a job role. Until then there is nothing to do here.": "اپنے ایڈمن سے کہیں کہ آپ کو کام دیں۔ تب تک یہاں کچھ نہیں ہے۔",
    # Job roles
    "Planner": "پلانر",
    "Floor supervisor": "فلور سپروائزر",
    "Maintenance technician": "مرمت کا کاریگر",
    "Quality inspector": "کوالٹی انسپکٹر",
    "Manager (dashboard only)": "مینیجر (صرف دیکھنے کے لیے)",
    "Company owner": "کمپنی کا مالک",
    "See what each job sees": "دیکھیں ہر کام والے کو کیا نظر آتا ہے",
    "Look at the menu and first screen as a job role. Your own access does not change.": "کسی بھی کام کا مینو اور پہلی سکرین دیکھیں۔ آپ کی اپنی رسائی نہیں بدلتی۔",
    "Back to my own view": "میری اپنی سکرین پر واپس",
    "Previewing as": "آپ یہ سکرین دیکھ رہے ہیں:",
    ": the menu and home page show only what this job sees.": "۔ مینو اور ہوم پر صرف وہی ہے جو اس کام والے کو نظر آتا ہے۔",
    # The menu and the bar at the top
    "Today": "آج",
    "Home": "ہوم",
    "Orders": "آرڈر",
    "Floor": "فلور",
    "Machines": "مشینیں",
    "Trace": "کھوج",
    "Setup": "سیٹ اپ",
    "Record": "اندراج",
    "Skip to content": "مواد پر جائیں",
    "Collapse the menu": "مینو چھوٹا کریں",
    "Close menu": "مینو بند کریں",
    "Open menu": "مینو کھولیں",
    "Main menu": "مین مینو",
    "Sign out": "سائن آؤٹ",
    "You are here": "آپ یہاں ہیں",
    "Search lots, investigations, items and partners": "لاٹ یا آئٹم تلاش کریں",
    "Jump to a page (Ctrl K)": "کسی صفحے پر جائیں (Ctrl K)",
    "Switch between dark and light theme": "روشن یا گہرا رنگ",
    "Switch theme": "رنگ بدلیں",
    "Language": "زبان",
    "More": "مزید",
    "Clients": "خریدار",
    "Recall overview": "واپسی کا خلاصہ",
    "What problems cost": "مسئلوں کا خرچ",
    "Trends": "رجحان",
    "Switch company": "کمپنی بدلیں",
    "Your account": "آپ کا اکاؤنٹ",
    "Search lots, investigations, items": "لاٹ یا آئٹم تلاش کریں",
    "Figures come from what people recorded in {company}.": "یہ اعداد {company} کے لوگوں کے اندراج سے ہیں۔",
    # Recording
    "Which line?": "کون سی لائن؟",
    "What do you want to record?": "کیا لکھنا ہے؟",
    "How many good pieces?": "کتنے اچھے پیس بنے؟",
    "Rejects": "خراب پیس",
    "Save": "محفوظ کریں",
    "Is this right?": "کیا یہ ٹھیک ہے؟",
    "good pieces": "اچھے پیس",
    "rejects": "خراب پیس",
    "pieces checked": "چیک کیے ہوئے پیس",
    "That is a lot. For this hour we expected about {n} at most.": "یہ بہت زیادہ ہے۔ اس گھنٹے میں زیادہ سے زیادہ تقریباً {n} کی توقع تھی۔",
    "Yes, save it": "ہاں، محفوظ کریں",
    "No, change it": "نہیں، بدلیں",
    "Same as last hour": "پچھلے گھنٹے جتنے",
    "Why did it stop?": "لائن کیوں رکی؟",
    "How many minutes?": "کتنے منٹ؟",
    "Who stopped?": "کس کا کام رکا؟",
    "Whole line": "پوری لائن",
    "One person": "ایک کاریگر",
    "How many pieces did you check?": "کتنے پیس چیک کیے؟",
    "Tap each defect you find": "جو خرابی ملے اس پر ٹیپ کریں",
    "Pieces with a defect": "خرابی والے پیس",
    "Where?": "کہاں؟",
    "End of the line": "لائن کے آخر میں",
    "On the line": "لائن کے اندر",
    # Reasons a line stops, by category
    "breakdown": "مشین خراب",
    "power": "بجلی بند",
    "no_feeding": "مال نہیں آیا",
    "changeover": "سٹائل کی تبدیلی",
    "needle_bobbin": "سوئی یا بوبن",
    "quality": "کوالٹی کا مسئلہ",
    "meeting": "میٹنگ",
    "other": "کوئی اور وجہ",
    # Defects
    "skip_stitch": "ٹانکا چھوٹ گیا",
    "broken_stitch": "ٹانکا ٹوٹ گیا",
    "open_seam": "سلائی کھل گئی",
    "puckering": "سلائی میں سلوٹ",
    "uneven_hem": "ترپائی ٹیڑھی",
    "needle_hole": "سوئی کا سوراخ",
    "oil_stain": "تیل کا داغ",
    "shade_variation": "رنگ میں فرق",
    "measurement": "ناپ غلط",
    "label_wrong": "لیبل غلط",
    # Around the questions
    "Back": "واپس",
    "Change line": "لائن بدلیں",
    "Sewing line {n}": "سلائی لائن {n}",
    "Unknown site": "نامعلوم جگہ",
    "1 hour today": "آج 1 گھنٹہ",
    "{n} hours today": "آج {n} گھنٹے",
    "No sewing lines yet.": "ابھی کوئی سلائی لائن نہیں ہے۔",
    "Today on this line": "آج اس لائن پر",
    "Good pieces each hour": "ہر گھنٹے کے اچھے پیس",
    "good pieces today": "اچھے پیس آج بنے",
    "of {n} planned so far": "اب تک کا پلان {n} تھا",
    "See or correct today's entries": "آج کا اندراج دیکھیں یا درست کریں",
    "Hour {n}. The plan is {plan} pieces.": "گھنٹہ {n}۔ پلان {plan} پیس کا ہے۔",
    "Hour {n}": "گھنٹہ {n}",
    "Order, hour and people": "آرڈر، گھنٹہ اور لوگ",
    "Order": "آرڈر",
    "Hour": "گھنٹہ",
    "People": "لوگ",
    "Minutes": "منٹ",
    "Clear": "صاف کریں",
    "Delete the last digit": "آخری ہندسہ مٹائیں",
    "One less": "ایک کم",
    "One more": "ایک زیادہ",
    "1 defect so far": "اب تک 1 خرابی",
    "{n} defects so far": "اب تک {n} خرابیاں",
    "No orders are released to the floor yet.": "ابھی فلور پر کوئی آرڈر نہیں آیا۔",
    "Every hour of today is recorded.": "آج کے سب گھنٹے لکھے جا چکے ہیں۔",
    "Add the reasons a line can stop under Factory setup first.": "پہلے فیکٹری سیٹ اپ میں لائن رکنے کی وجوہات ڈالیں۔",
    "Counting by tapping needs JavaScript.": "ٹیپ کر کے گننے کے لیے جاوا اسکرپٹ چاہیے۔",
    "Use the full form": "پورا فارم کھولیں",
    # The ready-made reasons, as a factory starts with them
    "Machine breakdown": "مشین خراب",
    "Power cut": "بجلی بند",
    "No feeding (waiting for bundles)": "مال نہیں آیا",
    "Style changeover": "سٹائل کی تبدیلی",
    "Needle or bobbin change": "سوئی یا بوبن کی تبدیلی",
    "Quality rework": "کوالٹی کا کام دوبارہ",
    "Line meeting": "لائن میٹنگ",
    "Other": "کوئی اور وجہ",
    # What the app answers after Save
    "Hour {hour} recorded: {good} good, {rejects} rejects.": "گھنٹہ {hour} محفوظ ہو گیا: {good} اچھے، {rejects} خراب۔",
    "{minutes} minutes of downtime recorded.": "لائن رکنے کے {minutes} منٹ محفوظ ہو گئے۔",
    "End-line check saved: {defects} defects in {pieces} pieces, {rate} per 100.": "لائن کے آخر کا چیک محفوظ ہو گیا: {pieces} پیس میں {defects} خرابیاں، ہر 100 میں {rate}۔",
    "In-line check saved: {defects} defects in {pieces} pieces, {rate} per 100.": "لائن کے اندر کا چیک محفوظ ہو گیا: {pieces} پیس میں {defects} خرابیاں، ہر 100 میں {rate}۔",
}

# What a person can get wrong on these screens. Services raise these sentences in English;
# one that is not listed here stays in English, because hiding the reason would be worse.
ANSWERS = {
    "Hour {n} is already recorded; correct it instead.": "گھنٹہ {n} پہلے ہی لکھا جا چکا ہے۔ اسے درست کریں۔",
    "{field} must be a whole number.": "{field}: پورا نمبر لکھیں۔",
    "{field} must be between {low} and {high}.": "{field}: {low} سے {high} کے درمیان ہونا چاہیے۔",
    "Pieces were made, so at least one operator was present.": "پیس بنے ہیں تو کم از کم ایک کاریگر موجود تھا۔",
    "Only orders released to the floor can receive output.": "صرف فلور پر آئے ہوئے آرڈر کا کام لکھا جا سکتا ہے۔",
    "The order's style has no sewing time yet.": "اس آرڈر کے سٹائل کا سلائی کا وقت ابھی نہیں ڈالا گیا۔",
    "Choose an active downtime reason.": "رکنے کی وجہ چنیں۔",
    "At least one operator was affected.": "کم از کم ایک کاریگر کا کام رکا ہوگا۔",
    "Say which defects were found.": "بتائیں کون سی خرابی ملی۔",
    "Each defective piece has at least one defect; add the defects found.": "ہر خراب پیس میں کم از کم ایک خرابی ہوتی ہے۔ ملی ہوئی خرابیاں لکھیں۔",
    "That entry already exists or changed at the same time; reload and try again.": "یہ اندراج پہلے سے موجود ہے یا ابھی بدلا ہے۔ صفحہ دوبارہ کھول کر کوشش کریں۔",
}
FIELDS = {
    "Good pieces": "اچھے پیس",
    "Rejects": "خراب پیس",
    "Operators": "لوگ",
    "Minutes worked": "منٹ",
    "Hour": "گھنٹہ",
    "Minutes lost": "منٹ",
    "Operators affected": "جن کا کام رکا",
    "Defect count": "خرابیوں کی تعداد",
    "Pieces checked": "چیک کیے ہوئے پیس",
    "Pieces with defects": "خرابی والے پیس",
}


def chosen():
    """The language picked on this device."""
    if has_request_context() and request.cookies.get(COOKIE) == "ur":
        return "ur"
    return "en"


def offer():
    """Mark the page being built as available in both languages."""
    g.page_has_urdu = True


def offered():
    return has_app_context() and bool(g.get("page_has_urdu"))


def language():
    """The language of the page being built."""
    return chosen() if offered() else "en"


def tr(text, **values):
    """This phrase in the page's language, with its {values} filled in."""
    if language() == "ur":
        text = WORDS.get(text, text)
    return text.format(**values) if values else text


def answer(text):
    """A sentence from a service, such as why something was not saved."""
    if language() != "ur":
        return text
    for english, urdu in ANSWERS.items():
        pattern = re.sub(r"\\{(\w+)\\}", r"(?P<\1>.+?)", re.escape(english))
        found = re.fullmatch(pattern, text)
        if found:
            values = found.groupdict()
            if "field" in values:
                values["field"] = FIELDS.get(values["field"], values["field"])
            return urdu.format(**values)
    return text


def register(app):
    """The helpers the page frame needs; the static preview (app/preview.py) uses them too."""
    app.add_template_global(tr, "tr")
    app.add_template_global(offered, "offers_urdu")
    app.add_template_global(language, "page_language")
    app.add_template_global(line_name, "line_name")


def line_name(name):
    """Lines named the usual way read in the page's language; any other name as typed."""
    found = re.fullmatch(r"Sewing line (\w+)", name)
    return tr("Sewing line {n}", n=found[1]) if found else name


def reason_names(reasons):
    """{reason id: name}. A factory's own reason takes its category's word only when no
    other reason would then read the same."""
    names = {}
    for reason in reasons:
        name = tr(reason.name)
        alone = sum(other.category == reason.category for other in reasons) == 1
        if language() == "ur" and name == reason.name and alone:
            name = tr(reason.category)
        names[reason.id] = name
    return names
