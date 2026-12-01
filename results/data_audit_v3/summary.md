# Data audit

## Folder structure (image counts)

- Bacterial_Leaf_Blight: 96
- Blast: 1072
- Brown_Spot: 239
- Narrow_Brown_Spot: 476
- Normal_Leaf: 834
- Sheath_Blight: 909
- Tungro: 689

## Summary

- images_found: 4315
- corrupt_files: 0
- exact_duplicate_files: 43
- near_duplicate_pairs: 1177
- near_duplicate_threshold_bits_of_256: 20
- groups_with_more_than_one_image: 481
- images_in_such_groups: 1186
- cross_class_pairs_to_review: 9
- review_threshold_bits: 12
- excluded_images: {'exact_duplicate_copy': 24, 'manual_review': 3}

## Per class

| class                 |   count |   width_median |   height_median |   blur_median |   brightness_median |   in_duplicate_groups |
|:----------------------|--------:|---------------:|----------------:|--------------:|--------------------:|----------------------:|
| Bacterial_Leaf_Blight |      96 |            300 |             300 |         352   |               116.2 |                    38 |
| Blast                 |    1072 |            300 |             300 |         151.7 |               214.2 |                   419 |
| Brown_Spot            |     239 |            240 |             512 |         154.3 |               138.9 |                     0 |
| Narrow_Brown_Spot     |     476 |            300 |             300 |         138   |               223   |                   162 |
| Normal_Leaf           |     834 |            300 |             300 |         134.8 |               209.8 |                   310 |
| Sheath_Blight         |     909 |            300 |             300 |         201.6 |               179.9 |                   117 |
| Tungro                |     689 |            300 |             300 |         103.8 |               193.4 |                   140 |
