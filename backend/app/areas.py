"""Upazilas offered in the demo (a short list; the real country has ~495). Grouped by district."""
UPAZILAS = [
    ("Dhaka", "Savar"), ("Dhaka", "Dhamrai"), ("Dhaka", "Keraniganj"), ("Dhaka", "Nawabganj"),
    ("Gazipur", "Gazipur Sadar"), ("Gazipur", "Kaliakair"),
    ("Mymensingh", "Mymensingh Sadar"), ("Mymensingh", "Bhaluka"), ("Mymensingh", "Muktagacha"),
    ("Bogura", "Bogura Sadar"), ("Bogura", "Shibganj"),
    ("Rangpur", "Rangpur Sadar"), ("Rangpur", "Mithapukur"),
    ("Dinajpur", "Dinajpur Sadar"), ("Rajshahi", "Godagari"),
    ("Cumilla", "Cumilla Sadar"), ("Sylhet", "Sylhet Sadar"), ("Barishal", "Barishal Sadar"),
    ("Khulna", "Dumuria"), ("Jashore", "Jashore Sadar"),
]
DISTRICT_OF = {u: d for d, u in UPAZILAS}
DISEASES = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]
REPORTABLE = [d for d in DISEASES if d != "Normal_Leaf"]


def district_of(upazila):
    return DISTRICT_OF.get(upazila)
