// "Data and model" page: credits for the three public datasets, what the team added, honest numbers and limits.
// Numbers come from docs/MODEL_COMPARISON.md and docs/STUDY_SECONDARY_DATA.md (test photos only, app inference path,
// 95 % Wilson intervals). If the model is replaced, update this file and those documents together.
export const ABOUT = {
  bn: {
    title: "ডেটা ও মডেল সম্পর্কে",
    intro: "এই পাতায় আছে: ছবিগুলো কোথা থেকে নেওয়া, আমরা নিজেরা কী যোগ করেছি, আর মডেলের সংখ্যাগুলো কতটা ভরসাযোগ্য। সংখ্যাগুলো আমাদের নিজেদের টেস্ট ছবির ফল। কৃষকের মাঠে এখনো প্রমাণিত নয়।",
    creditsTitle: "ছবির উৎস (অন্যের প্রকাশিত ডেটা)",
    creditsNote: "আমরা নিজেরা কোনো পাতার ছবি তুলিনি। তিনটি প্রকাশিত ডেটাসেট মিলিয়ে ৪,২৮৮টি ছবি ব্যবহার করেছি, মোট সাতটি অবস্থা: ছয়টি রোগ ও সুস্থ পাতা। আমরা ছবি ছোট করেছি (সর্বোচ্চ ৫১২ পিক্সেল) এবং একই ছবির কপি বাদ দিয়েছি।",
    credits: [
      ["RiceLeafBD", "Mendeley Data, DOI 10.17632/sjkptpgv79.1, লাইসেন্স CC BY 4.0। সাদা কাগজে তোলা পাতার ছবি।"],
      ["Dhan-Shomadhan", "ড্যাফোডিল ইন্টারন্যাশনাল ইউনিভার্সিটি। Mendeley Data, DOI 10.17632/znsxdctwtt.1, লাইসেন্স CC BY 4.0। মাঠ ও সাদা পটভূমির ছবি (১,১০৬টির মধ্যে ৮৮৯টি ব্যবহার করা হয়েছে)।"],
      ["aldrin233/RiceDiseases-DataSet (GitHub)", "মাঠের ক্লোজ-আপ ছবি। কোনো লাইসেন্স লেখা নেই, তাই শুধু বিশ্ববিদ্যালয়ের প্রকল্পে ব্যবহার করা হয়েছে। প্রকাশ বা বাণিজ্যিক ব্যবহারের আগে লেখকদের অনুমতি লাগবে।"],
    ],
    sections: [
      ["আমরা নিজেরা কী যোগ করেছি", "১) একই ছবির কপি খুঁজে দলে রেখেছি, যাতে টেস্টের ছবির কপি ট্রেনিংয়ে না থাকে। এলোমেলো ভাগ করলে টেস্টের প্রায় ২১% ছবির জোড়া ট্রেনিংয়ে থেকে যেত।\n২) ডেটাসেট বদলালে মডেল কতটা ফেল করে তা মেপেছি। সাদা কাগজের ছবিতে ট্রেন করা পুরনো মডেল Dhan-Shomadhan-এর টেস্ট ছবিতে মাত্র ১৭% ঠিক ছিল এবং ৫৪টি ছবিতে আত্মবিশ্বাসী ভুল করেছে।\n৩) মাঠের ছবির জন্য প্রশিক্ষণ বদলেছি (পটভূমি বদল, বর্গাকার ক্রপ) এবং তিনটি ডেটাসেটের ছবি একসাথে শিখিয়েছি।\n৪) 'নিশ্চিত নই' নিয়ম বানিয়েছি: মডেল যথেষ্ট নিশ্চিত না হলে রোগের নাম বলে না। ধানপাতা নয় এমন ছবিও আটকায়।"],
      ["মডেল কতটা ভালো (টেস্ট ছবি, ৯৫% সীমা সহ)", "পুরনো ডেটার টেস্ট, ৪৮৬টি ছবি: ৯৬.৯% ঠিক (৯৫.০–৯৮.১%)। অ্যাপ ৯১% ছবির উত্তর দেয়, উত্তর দিলে ৯৮.৯% ঠিক।\nDhan-Shomadhan টেস্ট, ১২৭টি ছবি: উত্তর দিলে ৯৬.৬% ঠিক, কিন্তু অ্যাপ মাত্র ২৩% ছবির উত্তর দেয়; বাকিতে 'নিশ্চিত নই' বলে। আত্মবিশ্বাসী ভুল ১২৭টির মধ্যে ১টি।\nএর মধ্যে মাঠের ৪১টি ছবিতে অ্যাপ মাত্র ১৭% ক্ষেত্রে উত্তর দেয়।\nধানপাতা নয় এমন ২৩টি ছবির কোনোটিতে রোগের নাম দেয়নি।"],
      ["সীমাবদ্ধতা", "টেস্ট ছবি কম (মাঠের মাত্র ৪১টি), তাই সংখ্যা বদলাতে পারে।\nটেস্ট ছবিও একই ডেটাসেট থেকে এসেছে; বাংলাদেশের কৃষকের ফোনে তোলা নতুন ছবিতে এখনো মাপা হয়নি।\nডেটাসেটের লেবেল ফোল্ডারের নাম থেকে নেওয়া, আলাদা কোনো কৃষি বিশেষজ্ঞ যাচাই করেননি।\nসুস্থ পাতা ও নারো ব্রাউন স্পটের মাঠের ছবি নেই, ব্যাকটেরিয়াল লিফ ব্লাইটের ছবি মাত্র ৭৫টি।\nমাঠের ছবিতে অ্যাপ প্রায়ই 'নিশ্চিত নই' বলবে। এটা ইচ্ছাকৃত: ভুল রোগের নাম বলার চেয়ে এটা নিরাপদ।\nঅ্যাপ কৃষি কর্মকর্তার পরামর্শের বিকল্প নয়।"],
    ],
  },
  en: {
    title: "About the data and model",
    intro: "This page shows where the photos came from, what the team added itself, and how far the model's numbers can be trusted. The numbers are results on our own test photos. They are not yet proven in farmers' fields.",
    creditsTitle: "Photo sources (other people's published data)",
    creditsNote: "We did not take any leaf photos ourselves. We combined three published datasets: 4,288 photos in seven conditions (six diseases and healthy leaf). We shrank the photos (at most 512 pixels) and removed copies of the same photo.",
    credits: [
      ["RiceLeafBD", "Mendeley Data, DOI 10.17632/sjkptpgv79.1, licence CC BY 4.0. Leaves photographed on white paper."],
      ["Dhan-Shomadhan", "Daffodil International University. Mendeley Data, DOI 10.17632/znsxdctwtt.1, licence CC BY 4.0. Field and white-background photos (889 of its 1,106 used)."],
      ["aldrin233/RiceDiseases-DataSet (GitHub)", "Field close-ups. No licence is stated, so it is used only for a university project. Permission from the authors is needed before any publication or commercial use."],
    ],
    sections: [
      ["What the team added itself", "1) We found copies of the same photo and kept each group together, so a test photo never has a copy in training. A random split would have left about 21% of test photos with a twin in training.\n2) We measured how badly a model fails when the dataset changes. The old model, trained on white-paper photos, was only 17% right on the Dhan-Shomadhan test photos and was confidently wrong on 54 of them.\n3) We changed the training for field photos (background swap, square crops) and trained on all three datasets together.\n4) We built the 'not sure' rule: when the model is not confident enough it does not name a disease. It also blocks photos that are not rice leaves."],
      ["How good is the model (test photos, with 95% intervals)", "Old-data test, 486 photos: 96.9% right (95.0–98.1%). The app answers 91% of photos and is right 98.9% of the time when it answers.\nDhan-Shomadhan test, 127 photos: right 96.6% of the time when it answers, but it answers only 23% of photos and says 'not sure' on the rest. Confidently wrong on 1 of 127.\nAmong these, on the 41 field photos the app answers only 17% of the time.\nOn 23 photos that are not rice leaves, it never named a disease."],
      ["Limitations", "The test sets are small (only 41 field photos), so the numbers can move.\nThe test photos come from the same datasets; the model has not yet been measured on new photos taken on Bangladeshi farmers' phones.\nDataset labels come from folder names and no agricultural expert has checked them.\nThere are no field photos of healthy leaf or narrow brown spot, and only 75 photos of bacterial leaf blight.\nOn field photos the app will often say 'not sure'. That is deliberate: it is safer than naming the wrong disease.\nThe app does not replace an agriculture officer."],
    ],
  },
};
