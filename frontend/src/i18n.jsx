import { createContext, useContext, useEffect, useMemo, useState } from "react";
import * as core from "./strings/core";
import * as authS from "./strings/auth";
import * as asstS from "./strings/assistant";
import * as shopS from "./strings/shop";
import * as opsS from "./strings/ops";
import * as researchS from "./strings/research";
import * as callS from "./strings/call";
import * as offlineS from "./strings/offline";

const BN_DIGITS = "০১২৩৪৫৬৭৮৯";
export const num = (n, lang) => (lang === "bn" ? String(n).replace(/\d/g, (d) => BN_DIGITS[d]) : String(n));

export const DISEASE_NAMES = {
  Blast: { en: "Rice blast", bn: "ব্লাস্ট" },
  Narrow_Brown_Spot: { en: "Narrow brown leaf spot", bn: "সরু বাদামি দাগ" },
  Normal_Leaf: { en: "Healthy leaf", bn: "সুস্থ পাতা" },
  Sheath_Blight: { en: "Sheath blight", bn: "শিথ ব্লাইট" },
  Tungro: { en: "Tungro", bn: "টুংরো" },
  Brown_Spot: { en: "Brown spot", bn: "বাদামি দাগ (ব্রাউন স্পট)" },
  Bacterial_Leaf_Blight: { en: "Bacterial leaf blight (BLB)", bn: "ব্যাকটেরিয়াজনিত পাতা পোড়া (BLB)" },
  Leaf_Scald: { en: "Leaf scald", bn: "লিফ স্ক্যাল্ড" },
};

const bn = {
  brand: "ধান চেক",
  navHome: "হোম", navCheck: "ছবি দিন", navHistory: "আগের ফল",
  langSwitch: "English", themeLight: "দিনের রং", themeDark: "রাতের রং",
  heroTitle: "পাতার ছবি তুলুন, রোগ চিনুন",
  heroSub: "ধানের পাতার একটি ছবি দিন। ধান চেক সম্ভাব্য রোগের নাম বলবে, কতটা নিশ্চিত তা জানাবে, আর নিশ্চিত না হলে সেটাও বলে দেবে।",
  ctaCheck: "ছবি দিন", ctaHistory: "আগের ফল দেখুন",
  fact1: "সাতটি অবস্থা চেনে: ব্লাস্ট, বাদামি দাগ, ব্যাকটেরিয়াজনিত পাতা পোড়া, সরু বাদামি দাগ, শিথ ব্লাইট, টুংরো ও সুস্থ পাতা।",
  fact2: "ছবি পরিষ্কার না হলে বা নিশ্চিত না হলে অনুমান করে না, সেটাই জানায়।",
  fact3: "ছবি সংরক্ষণ হয় না। আগের ফল শুধু আপনার ফোনে থাকে।",
  example: "উদাহরণ", exampleName: "ব্লাস্ট", exampleNote: "ছবির নমুনা, আসল ফল নয়",
  disclaimer: "এটি শুধু সহায়তা। কৃষি বিশেষজ্ঞের বিকল্প নয়।",
  limitNote: "মনে রাখুন: এই মডেল শুধু ৭টি অবস্থা চেনে এবং মাঠের সব ধরনের ছবিতে এখনো পরীক্ষা করা হয়নি।",
  captureTitle: "একটি পাতার ছবি দিন",
  openCamera: "ক্যামেরা খুলুন", openGallery: "গ্যালারি থেকে নিন",
  tipsTitle: "ভালো ছবির জন্য",
  tip1: "একটি পাতা, ছবির মাঝখানে", tip2: "দিনের আলোয়, ছায়া ছাড়া", tip3: "সাদা কাগজ বা সমান জায়গায় রাখলে সবচেয়ে ভালো", tip4: "ফোন স্থির রাখুন, ঝাপসা না হয়",
  scopeTitle: "এই অ্যাপ যা চেনে", scopeKnows: "ব্লাস্ট · বাদামি দাগ · ব্যাকটেরিয়াজনিত পাতা পোড়া · সরু বাদামি দাগ · শিথ ব্লাইট · টুংরো · সুস্থ পাতা",
  scopeNot: "এখনো চেনে না: লিফ স্ক্যাল্ড, লিফ স্মাট, হিস্পা ও অন্য রোগ বা পোকার ক্ষতি। এগুলোর ছবি দিলে ভুল নাম আসতে পারে।",
  samplesTitle: "নমুনা ছবি দিয়ে দেখুন", samplesNote: "ডেটাসেটের টেস্ট অংশ থেকে নেওয়া ছবি, বাছাই করা ভালো ছবি নয়।",
  outsideNote: "ছবির রোগটি আমার চেনা ৭টির বাইরেও হতে পারে (যেমন লিফ স্ক্যাল্ড)।",
  previewTitle: "ছবিটি ঠিক আছে?", checkLeaf: "পাতাটি পরীক্ষা করুন", chooseAnother: "অন্য ছবি দিন",
  scanning: "পরীক্ষা চলছে",
  scanSteps: ["ছবি পরিষ্কার কিনা দেখছি", "পাতার দাগ খুঁজছি", "ফল মিলিয়ে দেখছি"],
  possible: "সম্ভাব্য ফল", sure: "নিশ্চিত", grainsLabel: "দশটির মধ্যে {n}টি দানা ভরা",
  whereLooked: "কোথায় দেখেছে", sliderLabel: "মূল ছবি ও হিটম্যাপ মেলান", original: "মূল ছবি", heatmap: "হিটম্যাপ",
  heatNote: "লাল অংশে মডেল বেশি নজর দিয়েছে। এটা কারণের প্রমাণ নয়, শুধু ইঙ্গিত।",
  others: "অন্য সম্ভাবনা",
  noAdvice: "চিকিৎসা, সার বা কীটনাশকের পরামর্শ এখানে দেওয়া হয় না। কৃষি কর্মকর্তার সঙ্গে কথা বলুন।",
  expertSoon: "বিশেষজ্ঞের সময় নিন (শীঘ্রই আসছে)", checkAnother: "আরেকটি পাতা পরীক্ষা করুন",
  healthyHint: "রোগের লক্ষণ দেখা যায়নি। তবু সন্দেহ থাকলে কৃষি কর্মকর্তাকে দেখান।",
  notSureTitle: "নিশ্চিত নই", notSureBody: "এই ছবি থেকে নিশ্চিতভাবে বলা যাচ্ছে না। একটি পাতার আরও পরিষ্কার ছবি তুলুন, অথবা কৃষি কর্মকর্তার সঙ্গে কথা বলুন।",
  closest: "সবচেয়ে কাছের অনুমান (কম নিশ্চিত)",
  badTitle: "ছবিটি যথেষ্ট ভালো নয>",
  issue_blurry: "ছবি ঝাপসা। ফোন স্থির রেখে আবার তুলুন।",
  issue_too_dark: "ছবি খুব অন্ধকার। দিনের আলোয় তুলুন।",
  issue_too_small: "ছবি খুব ছোট। পাতার আরও কাছ থেকে তুলুন।",
  tryAgain: "আবার চেষ্টা করুন",
  err_network: "সার্ভারের সঙ্গে যোগ হয়নি। ইন্টারনেট দেখে আবার চেষ্টা করুন।",
  err_model: "পরীক্ষার মডেল এখন চালু নেই। কিছুক্ষণ পরে চেষ্টা করুন।",
  err_toolarge: "ছবিটি ৮ এমবির বেশি বড়। ছোট ছবি দিন।",
  err_badfile: "ফাইলটি ছবি হিসেবে পড়া যায়নি। JPEG, PNG বা WebP ছবি দিন।",
  err_server: "কিছু একটা গোলমাল হয়েছে। আবার চেষ্টা করুন।",
  historyTitle: "আগের ফল", historyNote: "এই ফোনেই সংরক্ষিত। ছবি রাখা হয় না।",
  historyEmpty: "এখনো কোনো ছবি পরীক্ষা করা হয়নি। প্রথম ছবিটি দিন।", historyClear: "সব মুছে ফেলুন",
  status_not_sure: "নিশ্চিত নই", status_bad_photo: "ছবি ভালো ছিল না",
};
bn.badTitle = "ছবিটি যথেষ্ট ভালো নয়";
bn.notLeafTitle = "এটি ধানের পাতার ছবি মনে হচ্ছে না";
bn.notLeafBody = "দিনের আলোয় একটি ধানের পাতার কাছ থেকে ছবি তুলুন। পাতাটি যেন ছবির মাঝখানে থাকে।";
bn.status_not_rice_leaf = "ধানের পাতা নয়";

const en = {
  brand: "DhanCheck",
  navHome: "Home", navCheck: "Check", navHistory: "History",
  langSwitch: "বাংলা", themeLight: "Light", themeDark: "Dark",
  heroTitle: "Snap a rice leaf. See what's wrong.",
  heroSub: "Add one photo of a rice leaf. DhanCheck names the likely disease, shows how sure it is, and says so when it isn't.",
  ctaCheck: "Check a leaf", ctaHistory: "Past checks",
  fact1: "Knows seven conditions: blast, brown spot, bacterial leaf blight, narrow brown spot, sheath blight, tungro and healthy leaf.",
  fact2: "If the photo is unclear or the model is unsure, it says that instead of guessing.",
  fact3: "Photos are not stored. Past results stay on your phone only.",
  example: "Example", exampleName: "Rice blast", exampleNote: "Illustration, not a real result",
  disclaimer: "Decision support only. Not a replacement for an agriculture expert.",
  limitNote: "Keep in mind: this model knows only seven conditions and has not yet been tested on every kind of field photo.",
  captureTitle: "Add a photo of one leaf",
  openCamera: "Open camera", openGallery: "Choose from gallery",
  tipsTitle: "For a good photo",
  tip1: "One leaf, in the middle", tip2: "Daylight, no shadow", tip3: "Best on plain white paper or a flat surface", tip4: "Hold steady, no blur",
  scopeTitle: "What this app knows", scopeKnows: "Blast · Brown spot · Bacterial leaf blight · Narrow brown spot · Sheath blight · Tungro · Healthy leaf",
  scopeNot: "Does not know yet: leaf scald, leaf smut, hispa and other diseases or pest damage. A photo of those can get a wrong name.",
  samplesTitle: "Try a sample photo", samplesNote: "Photos taken from the test part of the dataset, not hand-picked good ones.",
  outsideNote: "The disease in the photo may be one of those outside the seven I know (for example leaf scald).",
  previewTitle: "Is this photo OK?", checkLeaf: "Check this leaf", chooseAnother: "Choose another photo",
  scanning: "Checking the leaf",
  scanSteps: ["Checking the photo is sharp", "Looking for spots on the leaf", "Matching against known conditions"],
  possible: "Possible match", sure: "sure", grainsLabel: "{n} of 10 grains filled",
  whereLooked: "Where it looked", sliderLabel: "Slide between the photo and the heatmap", original: "Photo", heatmap: "Heatmap",
  heatNote: "Red areas got the most attention from the model. This is a hint, not proof of the cause.",
  others: "Other possibilities",
  noAdvice: "Treatment, fertiliser or pesticide advice is not given here. Please talk to an agriculture officer.",
  expertSoon: "Book an expert (coming soon)", checkAnother: "Check another leaf",
  healthyHint: "No sign of disease was seen. If you still doubt it, show it to an agriculture officer.",
  notSureTitle: "Not sure", notSureBody: "This photo is not enough for a clear answer. Take a sharper photo of one leaf, or talk to an agriculture officer.",
  closest: "Closest guess (low confidence)",
  badTitle: "This photo is not good enough",
  issue_blurry: "The photo is blurry. Hold the phone steady and try again.",
  issue_too_dark: "The photo is too dark. Take it in daylight.",
  issue_too_small: "The photo is too small. Move closer to the leaf.",
  tryAgain: "Try again",
  err_network: "Could not reach the server. Check your internet and try again.",
  err_model: "The checking model is not running right now. Try again in a moment.",
  err_toolarge: "That photo is over 8 MB. Use a smaller one.",
  err_badfile: "That file could not be read as a photo. Use a JPEG, PNG or WebP image.",
  err_server: "Something went wrong. Please try again.",
  historyTitle: "Past checks", historyNote: "Saved on this phone only. Photos are not kept.",
  historyEmpty: "No leaf has been checked yet. Add your first photo.", historyClear: "Clear all",
  status_not_sure: "Not sure", status_bad_photo: "Photo was not good enough",
};

en.notLeafTitle = "This does not look like a rice leaf";
en.notLeafBody = "Take a close photo of one rice leaf in daylight, with the leaf in the middle of the frame.";
en.status_not_rice_leaf = "Not a rice leaf";

Object.assign(bn, core.bn, authS.bn, shopS.bn, opsS.bn, asstS.bn, researchS.bn, callS.bn, offlineS.bn);   // later files win (assistant.js refreshes noAdvice / expertSoon)
Object.assign(en, core.en, authS.en, shopS.en, opsS.en, asstS.en, researchS.en, callS.en, offlineS.en);
export const DICT = { bn, en };
const Ctx = createContext(null);
const safeGet = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const safeSet = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

export function LangProvider({ children }) {
  const [lang, setLang] = useState(() => (safeGet("dhancheck.lang") === "en" ? "en" : "bn"));
  useEffect(() => { document.documentElement.lang = lang; safeSet("dhancheck.lang", lang); }, [lang]);
  const value = useMemo(() => ({ lang, setLang, t: DICT[lang], n: (x) => num(x, lang) }), [lang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useLang = () => useContext(Ctx);
