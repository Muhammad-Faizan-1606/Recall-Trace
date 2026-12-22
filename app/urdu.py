"""Urdu beside English on the screens people use while standing at a sewing line.

Only short labels are translated, and the English always stays: a supervisor and an auditor
read the same screen. A phrase without a translation shows in English alone.
"""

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
    # Recording
    "Which line?": "کون سی لائن؟",
    "What do you want to record?": "کیا لکھنا ہے؟",
    "How many good pieces?": "کتنے اچھے پیس بنے؟",
    "Rejects": "خراب پیس",
    "Save": "محفوظ کریں",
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
}


def urdu(phrase):
    return WORDS.get(phrase, "")
