# Data folder

The photos are **not** stored in git (size, licences).

1. RiceLeafBD - Mendeley Data, DOI 10.17632/sjkptpgv79.1, CC BY 4.0. Unzip to `data/riceleafbd/RiceLeafBD/<class>/...`.
2. GitHub `aldrin233/RiceDiseases-DataSet` (brown spot, bacterial leaf blight, blast field close-ups). No licence
   stated: use only for this university project, credit the authors, ask before publication.
3. (recommended next) Dhan-Shomadhan - DOI 10.17632/znsxdctwtt.1, CC BY 4.0, 1,106 photos, field + white background.

`python -m ml.merge_external` copies (resized) photos of extra datasets into `data/merged/<Class>/` and prints what it did.
Then run the audit, split and train steps listed in the main README.
