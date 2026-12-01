from backend.app.diseases import DISEASES

# class folder names used when training on RiceLeafBD + the GitHub field dataset (see ml/merge_external.py)
SEVEN = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]


def test_every_trained_class_has_an_english_and_bangla_name():
    for c in SEVEN:
        assert DISEASES[c]["en"].strip() and DISEASES[c]["bn"].strip(), c
