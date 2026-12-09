"""Class names and plain-language messages.

Bangla names/wording below are a DRAFT: the team must check them against BRRI / DAE
material before the final demo. No treatment advice or pesticide doses are given here;
advice will come only from the reviewed knowledge base (planned).
"""
DISEASES = {
    "Blast": {"en": "Rice blast", "bn": "ব্লাস্ট"},
    "Narrow_Brown_Spot": {"en": "Narrow brown leaf spot", "bn": "সরু বাদামি দাগ"},
    "Normal_Leaf": {"en": "Healthy leaf (no disease seen)", "bn": "সুস্থ পাতা (রোগ দেখা যায়নি)"},
    "Sheath_Blight": {"en": "Sheath blight", "bn": "শিথ ব্লাইট"},
    "Tungro": {"en": "Tungro", "bn": "টুংরো"},
    # Added from a second (GitHub) dataset, see ml/merge_external.py. Bangla = draft, to be checked with BRRI / DAE.
    "Brown_Spot": {"en": "Brown spot", "bn": "বাদামি দাগ (ব্রাউন স্পট)"},
    "Bacterial_Leaf_Blight": {"en": "Bacterial leaf blight (BLB)", "bn": "ব্যাকটেরিয়াজনিত পাতা পোড়া (BLB)"},
    "Leaf_Scald": {"en": "Leaf scald", "bn": "লিফ স্ক্যাল্ড"},
}

MESSAGES = {
    "ok": {
        "en": "This is a possible match, not a final diagnosis. If you are worried, talk to an agriculture officer.",
        "bn": "এটি সম্ভাব্য ফল, চূড়ান্ত রোগ নির্ণয় নয়। চিন্তিত হলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।",
    },
    "not_sure": {
        "en": "I am not sure about this photo. Try a clearer photo of one leaf, or ask an agriculture officer.",
        "bn": "এই ছবি নিয়ে আমি নিশ্চিত নই। একটি পাতার আরও পরিষ্কার ছবি তুলুন, অথবা কৃষি কর্মকর্তার সঙ্গে কথা বলুন।",
    },
    "not_rice_leaf": {
        "en": "This does not look like a rice-leaf photo. Please photograph one rice leaf, close up, in daylight.",
        "bn": "এটি ধানের পাতার ছবি মনে হচ্ছে না। দিনের আলোয় একটি ধানের পাতার কাছ থেকে ছবি তুলুন।",
    },
    "bad_photo": {
        "en": "The photo is not good enough to check. Please take a sharper, brighter photo of one leaf.",
        "bn": "ছবিটি পরীক্ষার জন্য যথেষ্ট ভালো নয়। একটি পাতার আরও পরিষ্কার ও উজ্জ্বল ছবি তুলুন।",
    },
}
DISCLAIMER = {
    "en": "Decision support only. Not a replacement for an agriculture expert.",
    "bn": "এটি শুধু সহায়তা। কৃষি বিশেষজ্ঞের বিকল্প নয়।",
}
