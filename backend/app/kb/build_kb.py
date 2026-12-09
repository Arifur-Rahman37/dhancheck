"""Builds passages.json and sources.json (the reviewed-knowledge-base data) from the tables below.

Every passage is a SHORT PARAPHRASE of what a source page says (pages read on 2026-11-27, see docs/KB_SOURCES.md).
Rules kept on purpose: no pesticide/fungicide product names, no doses, no spray schedules. Where a source mentions
chemical control, the passage only says that it exists and that the local agriculture officer gives the approved
product and dose. text_bn is an AI-written draft translation and must be checked by a person (review_status).
Run:  python -m backend.app.kb.build_kb
"""
import json
from pathlib import Path

ACCESSED = "2026-11-27"
SOURCES = [
    ("S1", "How to Identify a Disease and Its Causes (Major diseases of the rice plant)", "PhilRice / IRRI Rice Knowledge Bank",
     "https://www.philrice.gov.ph/wp-content/uploads/2023/02/Major-diseases-of-the-rice-plant-in-the-Philippines.pdf",
     "Blast, bacterial leaf blight, sheath blight, tungro: favouring conditions and management."),
    ("S2", "Diseases Information - Rice", "BAMIS, Department of Agricultural Extension (DAE), Bangladesh",
     "https://www.bamis.gov.bd/en/diseases/1/all/76/",
     "Bangladesh weather conditions that favour each disease and the crop stage at risk. The page has no symptom text."),
    ("S3", "Brown spot (Rice Research and Development Institute disease notes)", "Department of Agriculture, Sri Lanka",
     "https://doa.gov.lk/?p=25372", "Brown spot: cause, symptoms, seed-borne spread, favouring conditions, cultural management."),
    ("S4", "Narrow brown leaf spot (Rice Research and Development Institute disease notes)", "Department of Agriculture, Sri Lanka",
     "https://doa.gov.lk/?p=25430", "Narrow brown leaf spot: cause, symptoms, management."),
    ("S5", "Rice blast (fact sheet 252)", "Pacific Pests, Pathogens & Weeds (ACIAR / Pacific Community), Lucid Central",
     "https://apps.lucidcentral.org/pppw_v10/text/web_full/entities/rice_blast_252.htm", "Blast: cause, symptoms, spread, survival, conditions, management."),
    ("S6", "Rice bacterial leaf blight (fact sheet 418)", "Pacific Pests, Pathogens & Weeds (ACIAR / Pacific Community), Lucid Central",
     "https://apps.lucidcentral.org/ppp_v9/pdf/web_full/rice_bacterial_leaf_blight_418.pdf", "Bacterial leaf blight: cause, symptoms, spread, survival, management."),
    ("S7", "Rice green leafhopper (fact sheet 417)", "Pacific Pests, Pathogens & Weeds (ACIAR / Pacific Community), Lucid Central",
     "https://apps.lucidcentral.org/ppp_v9/pdf/web_full/rice_green_leafhopper_417.pdf", "Green leafhopper and how it spreads tungro; cultural management."),
    ("S8", "Rice Sheath Blight (The Plant Health Instructor, vol. 18)", "American Phytopathological Society (Texas A&M AgriLife Research)",
     "https://apsnet.org/edcenter/pdlessons/Pages/RiceSheath.aspx", "Sheath blight: cause, symptoms, survival, conditions, management."),
    ("PLATFORM", "DhanCheck platform guidance (written by the project team, not an external source)", "DhanCheck project team",
     "", "Photo tips and when to talk to an officer. To be confirmed with an agriculture officer."),
]
D = "draft_needs_expert_review"
# (id, disease, topic, text_en, text_bn, source_id)
P = [
 # ---------------- Blast ----------------
 ("blast-01", "Blast", "symptoms", "Blast leaf spots are oval or diamond-shaped with dark borders and often a yellow halo; as they age the centre turns whitish-grey. Spots can join and the leaves die, so a badly hit field looks scorched.",
  "ব্লাস্টের পাতার দাগ ডিম্বাকার বা রম্বসের মতো, কিনারা গাঢ় বাদামি, অনেক সময় চারপাশে হলুদ আভা থাকে। পুরনো দাগের মাঝখান সাদাটে-ধূসর হয়ে যায়। দাগ জুড়ে গেলে পাতা মরে যায়, তখন মাঠ পোড়া পোড়া দেখায়।", "S5"),
 ("blast-02", "Blast", "symptoms", "Blast leaf spots are elliptical or spindle-shaped with brown borders and grey centres. The disease can also cause rot at the leaf collar and nodes and on the neck, and dark lesions on the panicle that leave grains unfilled.",
  "ব্লাস্টের পাতার দাগ লম্বাটে, মাঝখান সরু (টাকুর মতো), কিনারা বাদামি আর মাঝখান ধূসর। পাতার গোড়া, গিঁট ও শীষের গলায় পচন এবং শীষে কালচে দাগ হতে পারে, তাতে দানা চিটা থাকে।", "S1"),
 ("blast-03", "Blast", "symptoms", "Neck rot makes the panicle only partly filled, giving 'whiteheads'. Node rot can kill the plant if the stem breaks. Plants can be killed up to the tillering stage, or grain yield and quality are reduced.",
  "গলা পচলে শীষ আংশিক ভরা থাকে, সাদা শীষ (হোয়াইট হেড) দেখা যায়। গিঁট পচে ডাঁটা ভেঙে গেলে গাছ মরে যেতে পারে। কুশি অবস্থা পর্যন্ত গাছ মরতে পারে, নয়তো ফলন ও দানার মান কমে।", "S5"),
 ("blast-04", "Blast", "cause", "Blast is caused by a fungus called Magnaporthe oryzae.",
  "ব্লাস্ট রোগ হয় ম্যাগনাপোর্থে ওরাইজি নামের একটি ছত্রাক থেকে।", "S5"),
 ("blast-05", "Blast", "favouring_conditions", "Blast is favoured by frequent, long showers and temperatures of about 24-28°C. Leaves must stay wet for about 6-8 hours for the spores to germinate, and humidity near 100 per cent helps infection.",
  "ঘন ঘন দীর্ঘ বৃষ্টি আর প্রায় ২৪-২৮°C তাপমাত্রায় ব্লাস্ট বাড়ে। স্পোর গজাতে পাতা প্রায় ৬-৮ ঘণ্টা ভেজা থাকা দরকার, আর আর্দ্রতা প্রায় শতভাগ হলে সংক্রমণ সহজ হয়।", "S5"),
 ("blast-06", "Blast", "favouring_conditions", "Blast is also favoured by a susceptible variety, cloudy skies with on-and-off rain, long dew periods, too much nitrogen and potassium, and dry (non-flooded) soil. In Bangladesh the DAE weather service lists cool nights (about 16-20°C), warm days (25-30°C), humidity above 90 per cent and cloudy weather as favouring blast.",
  "রোগ-প্রবণ জাত, মেঘলা আকাশ ও থেমে থেমে বৃষ্টি, দীর্ঘ শিশির, বেশি নাইট্রোজেন ও পটাশ এবং জমিতে পানি না থাকলে ব্লাস্ট বাড়ে। বাংলাদেশে কৃষি সম্প্রসারণ অধিদপ্তরের আবহাওয়া সেবা অনুযায়ী ঠান্ডা রাত (প্রায় ১৬-২০°C), গরম দিন (২৫-৩০°C), ৯০ শতাংশের বেশি আর্দ্রতা ও মেঘলা আবহাওয়ায় ব্লাস্ট হয়।", "S2"),
 ("blast-07", "Blast", "spread", "Blast spores spread in irrigation water and over short and long distances on the wind. The fungus survives between crops in straw and stubble, in or on seed, on volunteer rice plants and on some grasses.",
  "ব্লাস্টের স্পোর সেচের পানিতে এবং বাতাসে কাছে-দূরে ছড়ায়। খড়-নাড়া, বীজ, ঝরে পড়া ধানের চারা ও কিছু ঘাসে ছত্রাকটি এক মৌসুম থেকে আরেক মৌসুমে বেঁচে থাকে।", "S5"),
 ("blast-08", "Blast", "prevention", "Using a resistant or tolerant variety is the main way to control blast.",
  "ব্লাস্ট দমনের প্রধান উপায় হলো রোগ-সহনশীল বা প্রতিরোধী জাত লাগানো।", "S5"),
 ("blast-09", "Blast", "prevention", "Split the nitrogen into parts instead of applying it all at once, and avoid too much nitrogen and potassium. Follow the local fertiliser recommendation.",
  "নাইট্রোজেন একবারে না দিয়ে কয়েকবারে ভাগ করে দিন, আর বেশি নাইট্রোজেন ও পটাশ এড়িয়ে চলুন। স্থানীয় সার সুপারিশ মানুন।", "S5"),
 ("blast-10", "Blast", "prevention", "Space plants so air and sunlight can pass, transplant seedlings instead of broadcasting seed, avoid dense planting, and avoid water stress.",
  "গাছের মাঝে বাতাস ও আলো চলাচলের জায়গা রাখুন, ছিটিয়ে না বুনে চারা রোপণ করুন, ঘন করে লাগাবেন না এবং পানির টানাপোড়েন এড়ান।", "S5"),
 ("blast-11", "Blast", "prevention", "Plant at a time when flowering will not fall in a humid, wet spell, and avoid overlapping crops.",
  "এমন সময়ে রোপণ করুন যেন ফুল আসার সময় ভেজা ও আর্দ্র আবহাওয়ায় না পড়ে, আর পাশাপাশি আলাদা বয়সের ধান এড়ান।", "S5"),
 ("blast-12", "Blast", "management", "Collect and burn or bury crop residue and stubble soon after harvest, and destroy infected residue. Wet-bed seedlings and adding silica to the soil are also listed as management measures.",
  "ফসল কাটার পর খড়-নাড়া জড়ো করে পুড়িয়ে ফেলুন বা মাটিতে পুঁতে দিন, আক্রান্ত অবশেষ নষ্ট করুন। সিলিকা মাটিতে মেশানো ও ভেজা বীজতলা করাও ব্যবস্থাপনার অংশ হিসেবে বলা আছে।", "S1"),
 ("blast-13", "Blast", "management", "Chemical control of blast exists in the official guidelines, but it is costly for small farmers. Ask your local agriculture officer which approved product and dose is right, and do not spray on your own.",
  "ব্লাস্টের জন্য সরকারি নির্দেশিকায় রাসায়নিক দমনের কথা আছে, তবে ছোট কৃষকের জন্য তা ব্যয়বহুল। কোন অনুমোদিত ওষুধ কত মাত্রায় লাগবে তা স্থানীয় কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন, নিজে থেকে স্প্রে করবেন না।", "S5"),
 ("blast-14", "Blast", "see_officer", "Talk to an agriculture officer soon if grey-centred spots are spreading fast, if you see neck or panicle lesions around heading, or if many plants in the field are affected.",
  "ধূসর মাঝখানের দাগ দ্রুত ছড়ালে, শীষ আসার সময় গলা বা শীষে দাগ দেখা দিলে, অথবা মাঠের অনেক গাছ আক্রান্ত হলে দ্রুত কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 # ---------------- Brown spot ----------------
 ("brownspot-01", "Brown_Spot", "symptoms", "Brown spot makes brown, round-to-oval spots on the leaves, from tiny dark dots to larger ovals with a dark brown edge and a lighter centre. Spots are smaller on young leaves. Leaf sheaths and grain husks can show similar spots.",
  "ব্রাউন স্পটে পাতায় বাদামি গোল থেকে ডিম্বাকার দাগ পড়ে, ছোট কালো ফোঁটা থেকে শুরু করে গাঢ় বাদামি কিনারা ও হালকা মাঝখানওয়ালা বড় দাগ পর্যন্ত। কচি পাতায় দাগ ছোট হয়। পাতার খোল ও দানার খোসায়ও একই রকম দাগ হতে পারে।", "S3"),
 ("brownspot-02", "Brown_Spot", "symptoms", "Infected grain husks can turn black. Attack on young florets can stop grain filling or give light or chalky grains. Early infection can cause seedling blight, with a thin stand of weak plants.",
  "আক্রান্ত দানার খোসা কালো হয়ে যেতে পারে। কচি ফুলে আক্রমণ হলে দানা ভরে না, দানা হালকা বা খড়িওঠা হয়। শুরুতে আক্রমণ হলে চারা ঝলসে গিয়ে পাতলা, দুর্বল গাছ হয়।", "S3"),
 ("brownspot-03", "Brown_Spot", "symptoms", "Leaf spots alone are probably not very damaging. The big economic losses come when the panicle and grain are attacked.",
  "শুধু পাতার দাগে সম্ভবত খুব বেশি ক্ষতি হয় না। বড় অর্থনৈতিক ক্ষতি হয় যখন শীষ ও দানা আক্রান্ত হয়।", "S3"),
 ("brownspot-04", "Brown_Spot", "cause", "Brown spot is caused by a fungus, Cochliobolus miyabeanus (also called Bipolaris oryzae).",
  "ব্রাউন স্পট হয় কক্লিওবোলাস মিয়াবিনাস (বাইপোলারিস ওরাইজি) নামের একটি ছত্রাক থেকে।", "S3"),
 ("brownspot-05", "Brown_Spot", "spread", "The brown spot fungus is carried on seed. Spots appear at seedling emergence but become more common as plants near maturity and the leaves begin to age.",
  "ব্রাউন স্পটের ছত্রাক বীজের মাধ্যমে বাহিত হয়। চারা গজানোর সময়ই দাগ দেখা দিতে পারে, তবে গাছ পাকার দিকে গেলে ও পাতা বুড়ো হলে দাগ বেশি হয়।", "S3"),
 ("brownspot-06", "Brown_Spot", "favouring_conditions", "Brown spot is favoured by warm weather (roughly 16-36°C), very high humidity, poor soil with low nutrients, salty soil or iron toxicity, and drought. The DAE weather service lists about 28-30°C, high humidity and cloudy weather for Bangladesh.",
  "গরম আবহাওয়া (প্রায় ১৬-৩৬°C), খুব বেশি আর্দ্রতা, পুষ্টি কম বা লবণাক্ত মাটি, আয়রন বিষক্রিয়া এবং খরায় ব্রাউন স্পট বাড়ে। কৃষি সম্প্রসারণ অধিদপ্তরের আবহাওয়া সেবা বাংলাদেশের জন্য প্রায় ২৮-৩০°C, উচ্চ আর্দ্রতা ও মেঘলা আবহাওয়ার কথা বলে।", "S3"),
 ("brownspot-07", "Brown_Spot", "prevention", "Use certified, disease-free seed, treat seed with hot water, and do not add straw from an infected crop to the field.",
  "প্রত্যয়িত রোগমুক্ত বীজ ব্যবহার করুন, বীজ গরম পানিতে শোধন করুন, আর আক্রান্ত ফসলের খড় জমিতে মেশাবেন না।", "S3"),
 ("brownspot-08", "Brown_Spot", "prevention", "Feed the crop using the recommended urea rates or a leaf colour chart, add organic fertiliser to improve poor soil, manage weeds, level the land properly and rotate crops.",
  "সুপারিশকৃত ইউরিয়া বা পাতার রঙের চার্ট দেখে সার দিন, দুর্বল মাটিতে জৈব সার দিন, আগাছা দমন করুন, জমি সমান করুন এবং ফসল পর্যায়ক্রমে বদলান।", "S3"),
 ("brownspot-09", "Brown_Spot", "management", "A protective seed treatment with a chemical is mentioned in official notes. Ask your agriculture officer which approved product and dose to use; do not choose one yourself.",
  "সরকারি নোটে রাসায়নিক দিয়ে বীজ শোধনের কথা আছে। কোন অনুমোদিত ওষুধ কত মাত্রায় ব্যবহার করবেন তা কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন, নিজে বেছে নেবেন না।", "S3"),
 ("brownspot-10", "Brown_Spot", "see_officer", "Talk to an agriculture officer if spots are on the panicle or grains, if the seedlings are thin and weak, or if the soil is poor, salty or very dry.",
  "শীষ বা দানায় দাগ দেখলে, চারা পাতলা ও দুর্বল হলে, অথবা মাটি দুর্বল, লবণাক্ত বা খুব শুকনো হলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 # ---------------- Narrow brown spot ----------------
 ("nbs-01", "Narrow_Brown_Spot", "symptoms", "Narrow brown leaf spot makes light to dark brown, narrow, line-shaped lesions running along the leaf veins, about 2-10 mm long and 1-1.5 mm wide, on leaf blades and upper leaf sheaths.",
  "সরু বাদামি দাগ রোগে পাতা ও উপরের খোলে হালকা থেকে গাঢ় বাদামি, সরু, শিরার সমান্তরাল দাগ পড়ে, দৈর্ঘ্য প্রায় ২-১০ মিলিমিটার ও প্রস্থ ১-১.৫ মিলিমিটার।", "S4"),
 ("nbs-02", "Narrow_Brown_Spot", "symptoms", "On very susceptible varieties the lesions can grow and join into brown, line-shaped dead areas. Lesions can also appear on grain husks and on the small stalks of the panicle. Leaf sheaths can show a net-like discolouration.",
  "খুব সংবেদনশীল জাতে দাগ বড় হয়ে জুড়ে গিয়ে বাদামি রেখার মতো মরা অংশ তৈরি করতে পারে। দানার খোসা ও শীষের ছোট বোঁটায়ও দাগ হতে পারে। পাতার খোলে জালের মতো বিবর্ণতা দেখা যেতে পারে।", "S4"),
 ("nbs-03", "Narrow_Brown_Spot", "cause", "Narrow brown leaf spot is caused by a fungus, Sphaerulina oryzina (also listed as Cercospora janseana).",
  "সরু বাদামি দাগ রোগ হয় স্ফেরুলিনা ওরাইজিনা (সার্কোস্পোরা জানসেনা নামেও উল্লেখ আছে) ছত্রাক থেকে।", "S4"),
 ("nbs-04", "Narrow_Brown_Spot", "favouring_conditions", "How bad narrow brown leaf spot gets changes from year to year and with the variety, and it increases as the plants approach maturity. Severe attacks can cause leaf death, early ripening, lower yield and lodging.",
  "সরু বাদামি দাগ কতটা গুরুতর হবে তা বছর ও জাত ভেদে বদলায়, আর গাছ পাকার কাছাকাছি গেলে বাড়ে। গুরুতর আক্রমণে পাতা মরে যায়, আগেভাগে পেকে যায়, ফলন কমে এবং গাছ হেলে পড়ে।", "S4"),
 ("nbs-05", "Narrow_Brown_Spot", "prevention", "Use certified, disease-free seed, manage weeds, and do not add diseased straw to the field. Feed the crop with urea at the recommended rate or by the leaf colour chart.",
  "প্রত্যয়িত রোগমুক্ত বীজ ব্যবহার করুন, আগাছা দমন করুন এবং রোগাক্রান্ত খড় জমিতে মেশাবেন না। সুপারিশকৃত মাত্রায় বা পাতার রঙের চার্ট দেখে ইউরিয়া দিন।", "S4"),
 ("nbs-06", "Narrow_Brown_Spot", "prevention", "If the last crop was infected, add organic fertiliser and burnt paddy husk to the soil when preparing the land for the next crop.",
  "আগের ফসল আক্রান্ত হলে পরের ফসলের জমি তৈরির সময় মাটিতে জৈব সার ও পোড়া ধানের তুষ মেশান।", "S4"),
 ("nbs-07", "Narrow_Brown_Spot", "see_officer", "Talk to an agriculture officer if the line-shaped spots join up, cover many leaves, or if you are not sure whether it is narrow brown spot or brown spot.",
  "সরু দাগ জুড়ে গেলে, অনেক পাতা ঢেকে গেলে, অথবা এটা সরু বাদামি দাগ না ব্রাউন স্পট সে বিষয়ে নিশ্চিত না হলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 # ---------------- Bacterial leaf blight ----------------
 ("blb-01", "Bacterial_Leaf_Blight", "symptoms", "Bacterial leaf blight starts as grey-green streaks at the leaf tips and edges. The streaks turn yellowish-white with wavy edges, and the leaves wilt, dry out and die.",
  "ব্যাকটেরিয়াজনিত পাতা পোড়া শুরু হয় পাতার ডগা ও কিনারায় ধূসর-সবুজ রেখা দিয়ে। রেখা হলুদাভ-সাদা হয়ে যায়, কিনারা ঢেউ খেলানো থাকে, আর পাতা নেতিয়ে শুকিয়ে মরে যায়।", "S6"),
 ("blb-02", "Bacterial_Leaf_Blight", "symptoms", "In young transplanted rice the infection can spread through the whole plant (called kresek): the leaves wilt and the plant may die. From tillering to heading, water-soaked stripes along the leaf edges turn yellow and spread across the leaf blade.",
  "রোপা ধানের কচি অবস্থায় সংক্রমণ পুরো গাছে ছড়িয়ে যেতে পারে (ক্রেসেক): পাতা নেতিয়ে পড়ে এবং গাছ মরে যেতে পারে। কুশি থেকে শীষ আসা পর্যন্ত পাতার কিনারায় পানি-ভেজা ডোরা হলুদ হয়ে পাতার পুরো ফলকে ছড়ায়।", "S1"),
 ("blb-03", "Bacterial_Leaf_Blight", "symptoms", "Milky drops of bacterial ooze can form on the streaks and dry into a crust. Wavy leaf margins help to tell it from similar diseases with straight margins.",
  "রেখার উপর দুধের মতো ব্যাকটেরিয়ার ফোঁটা জমে শুকিয়ে আস্তরণ হতে পারে। ঢেউ খেলানো কিনারা দেখে একে সোজা কিনারার অন্য রোগ থেকে আলাদা করা যায়।", "S6"),
 ("blb-04", "Bacterial_Leaf_Blight", "cause", "Bacterial leaf blight is caused by a bacterium, Xanthomonas oryzae pv. oryzae, not by a fungus.",
  "ব্যাকটেরিয়াজনিত পাতা পোড়া রোগ হয় জ্যান্থোমোনাস ওরাইজি পিভি ওরাইজি নামের ব্যাকটেরিয়া থেকে, ছত্রাক থেকে নয়।", "S6"),
 ("blb-05", "Bacterial_Leaf_Blight", "spread", "The bacteria spread inside a field through irrigation water, flood water and wind-driven rain, and enter through wounds. Over long distances they probably travel on seed. They survive in seed and on weeds such as Leersia, and for only about a month in dry soil or crop residue.",
  "ব্যাকটেরিয়া মাঠের ভেতরে সেচের পানি, বন্যার পানি এবং বাতাসে ওড়া বৃষ্টির ছিটায় ছড়ায় এবং ক্ষত দিয়ে ঢোকে। দূরে সম্ভবত বীজের মাধ্যমে যায়। বীজ ও লিয়ার্সিয়া জাতীয় আগাছায় বেঁচে থাকে, আর শুকনো মাটি বা অবশেষে মাত্র প্রায় এক মাস টিকে।", "S6"),
 ("blb-06", "Bacterial_Leaf_Blight", "favouring_conditions", "The disease is favoured by temperatures of about 25-34°C, humidity above 70 per cent, cloudy and rainy weather, too much nitrogen, and continuous flooding. The DAE weather service lists about 28-30°C, 80-90 per cent humidity and heavy rain for Bangladesh.",
  "প্রায় ২৫-৩৪°C তাপমাত্রা, ৭০ শতাংশের বেশি আর্দ্রতা, মেঘলা ও বৃষ্টির আবহাওয়া, বেশি নাইট্রোজেন এবং একটানা জলাবদ্ধতায় রোগটি বাড়ে। কৃষি সম্প্রসারণ অধিদপ্তরের আবহাওয়া সেবা বাংলাদেশের জন্য প্রায় ২৮-৩০°C, ৮০-৯০ শতাংশ আর্দ্রতা ও ভারী বৃষ্টির কথা বলে।", "S6"),
 ("blb-07", "Bacterial_Leaf_Blight", "prevention", "Use resistant or tolerant varieties and seed from healthy plants or certified seed. Handle seedlings gently when transplanting, because wounds let the bacteria in.",
  "রোগ-সহনশীল জাত এবং সুস্থ গাছের বা প্রত্যয়িত বীজ ব্যবহার করুন। চারা রোপণের সময় আলতো হাতে নিন, কারণ ক্ষত দিয়েই ব্যাকটেরিয়া ঢোকে।", "S6"),
 ("blb-08", "Bacterial_Leaf_Blight", "prevention", "Drain the field well and avoid keeping it flooded for long; one source suggests keeping a shallow water level. Use fertiliser at the recommended rate and avoid too much nitrogen. Control weeds.",
  "জমির পানি ভালোভাবে নিষ্কাশন করুন, দীর্ঘ সময় জলাবদ্ধ রাখবেন না; একটি উৎসে অল্প গভীরতার পানি রাখার পরামর্শ আছে। সুপারিশকৃত মাত্রায় সার দিন, বেশি নাইট্রোজেন এড়ান এবং আগাছা দমন করুন।", "S1"),
 ("blb-09", "Bacterial_Leaf_Blight", "management", "After harvest, plough stubble, straw and volunteer seedlings under the soil and let the fallow field dry out.",
  "ফসল কাটার পর নাড়া, খড় ও ঝরে পড়া চারা চাষ দিয়ে মাটিতে মিশিয়ে দিন এবং পতিত জমি শুকাতে দিন।", "S6"),
 ("blb-10", "Bacterial_Leaf_Blight", "management", "Official notes say chemical control of this disease is costly and has not been shown to work well. Ask your agriculture officer before using any product.",
  "সরকারি নোটে বলা আছে এই রোগে রাসায়নিক দমন ব্যয়বহুল এবং ভালো কাজ করে বলে প্রমাণিত নয়। কোনো ওষুধ ব্যবহারের আগে কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন।", "S6"),
 ("blb-11", "Bacterial_Leaf_Blight", "see_officer", "Talk to an agriculture officer soon if seedlings are wilting and dying, if streaks are spreading across many plants after heavy rain or wind, or if you want to confirm it is bacterial and not a fungus.",
  "চারা নেতিয়ে মরতে থাকলে, ভারী বৃষ্টি বা ঝড়ের পর অনেক গাছে রেখা ছড়ালে, অথবা এটা ব্যাকটেরিয়া না ছত্রাক তা নিশ্চিত করতে চাইলে দ্রুত কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 # ---------------- Sheath blight ----------------
 ("sheath-01", "Sheath_Blight", "symptoms", "Sheath blight starts as water-soaked, greenish-grey spots on the leaf sheath at or just above the water line. The spots grow and join, with grey-white centres and tan to dark brown borders, and spread upward to the leaves.",
  "শিথ ব্লাইট শুরু হয় পানির লাইনে বা তার ঠিক উপরে পাতার খোলে পানি-ভেজা, সবুজাভ-ধূসর দাগ দিয়ে। দাগ বড় হয়ে জুড়ে যায়, মাঝখান ধূসর-সাদা আর কিনারা হালকা থেকে গাঢ় বাদামি, এবং উপরের দিকে পাতায় ছড়ায়।", "S8"),
 ("sheath-02", "Sheath_Blight", "symptoms", "The leaf lesions can form bands and join, blighting the leaf. Infection of the flag leaf can affect how the panicle comes out. The fungus can also weaken the stem, causing lodging.",
  "পাতার দাগ ডোরার মতো হয়ে জুড়ে গিয়ে পাতা ঝলসে দিতে পারে। পতাকা পাতা আক্রান্ত হলে শীষ বের হওয়া বাধা পেতে পারে। ছত্রাক ডাঁটা দুর্বল করে গাছ হেলে পড়ার কারণও হতে পারে।", "S1"),
 ("sheath-03", "Sheath_Blight", "cause", "Sheath blight is caused by a fungus that lives in the soil, Rhizoctonia solani. White web-like threads and small round bodies (sclerotia, 1-3 mm, white turning brown) form on infected sheaths and leaves.",
  "শিথ ব্লাইট হয় মাটিতে থাকা রাইজোকটোনিয়া সোলানি ছত্রাক থেকে। আক্রান্ত খোল ও পাতায় সাদা জালের মতো সুতা এবং ছোট গোল দানা (স্ক্লেরোশিয়া, ১-৩ মিলিমিটার, সাদা থেকে বাদামি) তৈরি হয়।", "S8"),
 ("sheath-04", "Sheath_Blight", "spread", "The sclerotia and infected plant debris are the main source of infection. Moving water carries them, and they touch the leaf sheaths when they float on the water surface. Lesions spread to upper sheaths and to leaves that touch infected parts.",
  "স্ক্লেরোশিয়া ও আক্রান্ত গাছের অবশেষই সংক্রমণের প্রধান উৎস। চলমান পানি এগুলো বয়ে নেয় এবং পানির উপর ভাসতে ভাসতে পাতার খোলে লাগে। আক্রান্ত অংশ ছুঁয়ে থাকা উপরের খোল ও পাতায় দাগ ছড়ায়।", "S8"),
 ("sheath-05", "Sheath_Blight", "favouring_conditions", "Sheath blight is favoured by warm weather (about 28-32°C), humidity of 95 per cent or more, dense stands, too much nitrogen, susceptible semi-dwarf varieties, and short rotations with non-host crops. The DAE weather service lists the maximum tillering to dough stages as the period of risk in Bangladesh.",
  "উষ্ণ আবহাওয়া (প্রায় ২৮-৩২°C), ৯৫ শতাংশ বা তার বেশি আর্দ্রতা, ঘন গাছ, বেশি নাইট্রোজেন, রোগ-প্রবণ বামন জাত এবং ধান ছাড়া অন্য ফসলের সঙ্গে ছোট আবর্তনে শিথ ব্লাইট বাড়ে। কৃষি সম্প্রসারণ অধিদপ্তরের আবহাওয়া সেবা অনুযায়ী বাংলাদেশে সর্বোচ্চ কুশি থেকে দুধ অবস্থা পর্যন্ত ঝুঁকি থাকে।", "S8"),
 ("sheath-06", "Sheath_Blight", "prevention", "Use resistant or moderately resistant varieties (no variety is fully resistant). Avoid a high seeding rate and too much nitrogen, so the plant canopy does not become too dense. Use a wider spacing and feed by the leaf colour chart.",
  "রোগ-প্রতিরোধী বা মাঝারি প্রতিরোধী জাত ব্যবহার করুন (কোনো জাতই পুরোপুরি প্রতিরোধী নয়)। বেশি বীজ ও বেশি নাইট্রোজেন এড়ান যাতে গাছের ঘনত্ব বেশি না হয়। চারার মাঝে বেশি দূরত্ব দিন এবং পাতার রঙের চার্ট দেখে সার দিন।", "S8"),
 ("sheath-07", "Sheath_Blight", "prevention", "Drain the field at maximum tillering, dry the field after harvest, plough deeply to bury stubble and weeds, and expose the soil to sunlight. Fallow periods and avoiding continuous rice help reduce the fungus in the soil.",
  "সর্বোচ্চ কুশি অবস্থায় জমির পানি সরিয়ে দিন, ফসল কাটার পর জমি শুকান, নাড়া ও আগাছা মাটিতে পুঁতে দিতে গভীর চাষ দিন এবং মাটিতে রোদ লাগতে দিন। পতিত রাখা ও একটানা ধান না করলে মাটিতে ছত্রাক কমে।", "S1"),
 ("sheath-08", "Sheath_Blight", "management", "Check the field regularly from panicle formation to heading. Chemical control is mentioned in official notes; ask your agriculture officer for the approved product and dose.",
  "শীষ তৈরি থেকে শীষ আসা পর্যন্ত নিয়মিত মাঠ দেখুন। সরকারি নোটে রাসায়নিক দমনের কথা আছে; অনুমোদিত ওষুধ ও মাত্রা কৃষি কর্মকর্তার কাছ থেকে জেনে নিন।", "S8"),
 ("sheath-09", "Sheath_Blight", "see_officer", "Talk to an agriculture officer if the spots climb quickly toward the flag leaf, if plants start to fall over, or if the field is dense and humid.",
  "দাগ দ্রুত পতাকা পাতার দিকে উঠলে, গাছ হেলে পড়তে শুরু করলে, অথবা মাঠ ঘন ও স্যাঁতসেঁতে হলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 # ---------------- Tungro ----------------
 ("tungro-01", "Tungro", "symptoms", "Tungro makes the young leaves mottled and the older leaves turn yellow to yellow-orange. Plants are stunted and make slightly fewer tillers.",
  "টুংরোতে কচি পাতায় ছোপ ছোপ দাগ হয়, আর পুরনো পাতা হলুদ থেকে হলুদ-কমলা হয়ে যায়। গাছ খাটো থাকে এবং কুশি কিছুটা কম হয়।", "S1"),
 ("tungro-02", "Tungro", "symptoms", "In the field, tungro-infected plants first appear here and there, then in clusters around the first infected spot.",
  "মাঠে টুংরোর গাছ প্রথমে এখানে-ওখানে দেখা যায়, পরে প্রথম আক্রান্ত জায়গার চারপাশে গুচ্ছ আকারে বাড়ে।", "S1"),
 ("tungro-03", "Tungro", "cause", "Tungro is a virus disease (rice tungro viruses). It is spread by the green leafhopper, an insect, and not by a fungus or a bacterium.",
  "টুংরো একটি ভাইরাসজনিত রোগ (রাইস টুংরো ভাইরাস)। এটি ছত্রাক বা ব্যাকটেরিয়া থেকে নয়, সবুজ পাতাফড়িং নামের পোকার মাধ্যমে ছড়ায়।", "S7"),
 ("tungro-04", "Tungro", "spread", "Green leafhoppers carry the viruses from sick plants to healthy ones. The virus stays in the insect only for a short time (leafhoppers lose the ability to pass it on within about 2 weeks), and the females only travel about 1 km.",
  "সবুজ পাতাফড়িং অসুস্থ গাছ থেকে সুস্থ গাছে ভাইরাস বয়ে নেয়। ভাইরাস পোকার শরীরে অল্প সময়ই থাকে (প্রায় ২ সপ্তাহের মধ্যে সংক্রমণের ক্ষমতা হারায়), আর স্ত্রী পোকা প্রায় ১ কিলোমিটার পর্যন্তই উড়ে যায়।", "S7"),
 ("tungro-05", "Tungro", "favouring_conditions", "Tungro is favoured by a susceptible variety, an infected field nearby with green leafhoppers, continuous or uneven planting dates, no fallow period, and crops at the vegetative to tillering stage.",
  "রোগ-প্রবণ জাত, কাছের আক্রান্ত মাঠে সবুজ পাতাফড়িংয়ের উপস্থিতি, একটানা বা আগে-পরে রোপণ, পতিত সময় না থাকা এবং গাছ বৃদ্ধি থেকে কুশি অবস্থায় থাকলে টুংরো বাড়ে।", "S1"),
 ("tungro-06", "Tungro", "prevention", "Plant at the same time as your neighbours so crops do not overlap, and keep a rice-free or fallow period (about one month in affected areas) so the leafhopper numbers drop.",
  "প্রতিবেশীদের সঙ্গে একই সময়ে রোপণ করুন যাতে ফসল আগে-পরে না হয়, আর ধানহীন বা পতিত সময় (আক্রান্ত এলাকায় প্রায় এক মাস) রাখুন যাতে পাতাফড়িং কমে।", "S7"),
 ("tungro-07", "Tungro", "prevention", "Use resistant varieties and rotate varieties. Use seedlings older than 3 weeks, keep nurseries away from rice fields and possible sources of infection, remove grasses around the field, and avoid too much nitrogen.",
  "রোগ-প্রতিরোধী জাত লাগান এবং জাত বদলে বদলে চাষ করুন। ৩ সপ্তাহের বেশি বয়সের চারা ব্যবহার করুন, বীজতলা ধানের মাঠ ও সম্ভাব্য সংক্রমণ উৎস থেকে দূরে রাখুন, মাঠের চারপাশের ঘাস পরিষ্কার করুন এবং বেশি নাইট্রোজেন এড়ান।", "S7"),
 ("tungro-08", "Tungro", "management", "After harvest, plough the stubble under, and check regrowth (ratoon) for the disease. Severely affected fields can be ploughed in. In the dry season, rotating with another crop or leaving the land fallow helps. Early detection is important.",
  "ফসল কাটার পর নাড়া চাষ দিয়ে মাটিতে মিশিয়ে দিন এবং গজিয়ে ওঠা নতুন কুশি (রেটুন) রোগের জন্য দেখুন। খুব বেশি আক্রান্ত মাঠ চাষ দিয়ে মাটিতে মিশিয়ে দেওয়া যায়। শুষ্ক মৌসুমে অন্য ফসল চাষ বা জমি পতিত রাখা কাজে দেয়। দ্রুত রোগ ধরা গুরুত্বপূর্ণ।", "S7"),
 ("tungro-09", "Tungro", "management", "Controlling the green leafhopper is the main measure listed by the DAE weather service for tungro. Many natural enemies (small wasps and predators) attack the leafhopper, and insecticides can harm them. Ask your agriculture officer before spraying anything.",
  "কৃষি সম্প্রসারণ অধিদপ্তরের আবহাওয়া সেবা টুংরোর প্রধান ব্যবস্থা হিসেবে সবুজ পাতাফড়িং দমনের কথা বলে। অনেক প্রাকৃতিক শত্রু (ক্ষুদ্র বোলতা ও শিকারি পোকা) পাতাফড়িং খায়, আর কীটনাশক তাদের ক্ষতি করতে পারে। কিছু স্প্রে করার আগে কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন।", "S2"),
 ("tungro-10", "Tungro", "see_officer", "Talk to an agriculture officer soon if yellow-orange, stunted plants appear in patches, because tungro can spread quickly to nearby fields.",
  "হলুদ-কমলা, খাটো গাছ থোকা থোকা দেখা দিলে দ্রুত কৃষি কর্মকর্তার সঙ্গে কথা বলুন, কারণ টুংরো আশপাশের মাঠে দ্রুত ছড়াতে পারে।", "PLATFORM"),
 # ---------------- Normal leaf ----------------
 ("normal-01", "Normal_Leaf", "symptoms", "This photo looks like a healthy leaf with no disease spots seen. A single healthy leaf does not guarantee that the whole field is healthy.",
  "এই ছবিতে সুস্থ পাতা মনে হচ্ছে, রোগের দাগ দেখা যায়নি। একটি সুস্থ পাতা মানেই পুরো মাঠ সুস্থ নয়।", "PLATFORM"),
 ("normal-02", "Normal_Leaf", "prevention", "To keep the crop healthy, use clean or certified seed, feed by the recommended rates or leaf colour chart, manage weeds, and keep good water management.",
  "ফসল সুস্থ রাখতে পরিষ্কার বা প্রত্যয়িত বীজ ব্যবহার করুন, সুপারিশকৃত মাত্রায় বা পাতার রঙের চার্ট দেখে সার দিন, আগাছা দমন করুন এবং পানি ব্যবস্থাপনা ঠিক রাখুন।", "S3"),
 ("normal-03", "Normal_Leaf", "see_officer", "Check different parts of the field regularly. If you later see spots, streaks or yellowing, photograph a leaf again or ask an agriculture officer.",
  "মাঠের বিভিন্ন জায়গা নিয়মিত দেখুন। পরে দাগ, রেখা বা হলুদ ভাব দেখলে আবার পাতার ছবি তুলুন বা কৃষি কর্মকর্তাকে জিজ্ঞাসা করুন।", "PLATFORM"),
 # ---------------- general ----------------
 ("general-01", "general", "photo_tips", "For a good photo, take one leaf close up in daylight without shadow, keep the leaf in the middle, hold the phone steady so the photo is not blurry, and a plain background works best.",
  "ভালো ছবির জন্য দিনের আলোয় ছায়া ছাড়া একটি পাতার কাছ থেকে ছবি তুলুন, পাতা ছবির মাঝখানে রাখুন, ফোন স্থির রাখুন যাতে ঝাপসা না হয়, আর সমান ব্যাকগ্রাউন্ড সবচেয়ে ভালো।", "PLATFORM"),
 ("general-02", "general", "see_officer", "DhanCheck gives a possible match from a photo. It is decision support and not a replacement for an agriculture expert. If you are worried, many plants are affected, or the result says not sure, talk to an agriculture officer.",
  "ধান চেক ছবি দেখে একটি সম্ভাব্য ফল দেয়। এটি শুধু সহায়তা, কৃষি বিশেষজ্ঞের বিকল্প নয়। চিন্তিত হলে, অনেক গাছ আক্রান্ত হলে, বা ফল 'নিশ্চিত নই' এলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।", "PLATFORM"),
 ("general-03", "general", "see_officer", "Do not buy or spray pesticides only because of an app result. The approved product and the dose must come from your agriculture officer.",
  "শুধু অ্যাপের ফল দেখে কীটনাশক কিনবেন না বা স্প্রে করবেন না। অনুমোদিত ওষুধ ও মাত্রা কৃষি কর্মকর্তার কাছ থেকে জেনে নিতে হবে।", "PLATFORM"),
 ("general-04", "general", "prevention", "Many rice diseases are made worse by too much nitrogen, dense planting, standing water for a long time, infected straw and stubble, and infected seed. Clean seed, balanced fertiliser and clean fields help against most of them.",
  "অনেক ধানের রোগ বেশি নাইট্রোজেন, ঘন রোপণ, দীর্ঘ সময় জমে থাকা পানি, আক্রান্ত খড়-নাড়া ও আক্রান্ত বীজে বেড়ে যায়। পরিষ্কার বীজ, সুষম সার ও পরিষ্কার মাঠ বেশিরভাগ রোগ ঠেকাতে সাহায্য করে।", "S1"),
]


def build(out=Path(__file__).parent):
    src = [{"id": i, "title": t, "org": o, "url": u, "accessed": ACCESSED, "notes": n} for i, t, o, u, n in SOURCES]
    ids = {s["id"] for s in src}
    passages = []
    for pid, dis, topic, en, bn, s in P:
        assert s in ids, pid
        passages.append({"id": pid, "disease": dis, "topic": topic, "text_en": en, "text_bn": bn, "source_id": s, "review_status": D})
    assert len({p["id"] for p in passages}) == len(passages)
    (out / "sources.json").write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "passages.json").write_text(json.dumps(passages, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(passages), len(src)


if __name__ == "__main__":
    print("passages, sources:", build())
