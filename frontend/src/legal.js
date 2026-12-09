// Draft privacy notice and terms for the project demo (not legal advice). Facts match what the code really does.
export const LEGAL = {
  privacy: {
    bn: { title: "গোপনীয়তা নীতি", sections: [
      ["আমরা কী রাখি", "অ্যাকাউন্ট খুললে আপনার নাম, ইমেইল, উপজেলা ও পাসওয়ার্ডের এক-মুখী হ্যাশ (আসল পাসওয়ার্ড নয়) রাখা হয়। ফল সংরক্ষণ করলে শুধু রোগের নাম, তারিখ ও উপজেলা রাখা হয়।"],
      ["আমরা কী রাখি না", "পাতার ছবি পরীক্ষার পর সংরক্ষণ করা হয় না। অ্যাকাউন্ট ছাড়াই ছবি পরীক্ষা করা যায়। ছবি কখনো কর্মকর্তা বা উপজেলা অফিসকে পাঠানো হয় না।"],
      ["এলাকার তথ্যে অংশ নেওয়া", "এটি পুরোপুরি ঐচ্ছিক। রাজি হলে আপনার ফলের রোগের নাম ও উপজেলা নামহীনভাবে গোনা হয়। উপজেলা অফিস শুধু মোট সংখ্যা দেখে, তাও কমপক্ষে ৫টি রিপোর্ট হলে। যেকোনো সময় শেয়ার বন্ধ বা প্রত্যাহার করা যায়।"],
      ["বিশেষজ্ঞের বুকিং", "বুকিংয়ের সময় আপনি ঠিক করেন কর্মকর্তা আপনার নাম ও ইমেইল দেখবেন কিনা। না দিলে তিনি শুধু 'কৃষক #নম্বর' দেখেন।"],
      ["ভয়েস (মাইক ও পড়ে শোনানো)", "মাইকে প্রশ্ন বললে আপনার ব্রাউজারের নিজস্ব স্পিচ সার্ভিস কথাকে লেখায় বদলায়। Chrome-এ এটি Google-এর সার্ভিস, তাই আপনার কথা ফোনের বাইরে যেতে পারে। ধান চেক সার্ভার কোনো কথা বা অডিও পায় না, রাখেও না; টাইপ করলে যেমন, তেমনই শুধু লেখা প্রশ্নটি পায়। পড়ে শোনানো আপনার ফোনের নিজের কণ্ঠে হয়।"],
      ["ভয়েস কল (বুকিং করা কর্মকর্তার সঙ্গে)", "কল করলে আপনার আওয়াজ সরাসরি কর্মকর্তার ফোনে যায়; ধান চেক সার্ভার আওয়াজ পায় না, রাখে না, রেকর্ড করে না। সার্ভার শুধু সংযোগ ঠিক করার ছোট বার্তা কিছুক্ষণ রাখে (দুই ঘণ্টার মধ্যে মুছে যায়)। সরাসরি সংযোগে দুই ফোন একে অপরের নেটওয়ার্ক (IP) ঠিকানা দেখতে পারে, আর সংযোগ খুঁজতে ব্যবহৃত সাধারণ সার্ভার (STUN, ডিফল্টে Google-এর) আপনার ঠিকানা জানতে পারে।"],
      ["ইন্টারনেট ছাড়া পরীক্ষা (ফোনে মডেল)", "\"ফোনে নামিয়ে রাখুন\" চাপলে মডেল ও কিছু ফাইল আপনার ব্রাউজারের সংরক্ষণে থাকে। তখন ছবি আপনার ফোনেই পরীক্ষা হয়, সার্ভারে যায় না। পরীক্ষার ফল আগের মতোই শুধু আপনার ফোনের ডায়েরিতে থাকে। \"ফোন থেকে মুছুন\" চাপলে সব মুছে যায়।"],
      ["মুছে ফেলা", "অ্যাকাউন্ট পাতা থেকে নিজের অ্যাকাউন্ট ও সংরক্ষিত ফল মুছে ফেলতে পারেন।"],
      ["পেমেন্ট", "এই ডেমোতে পেমেন্ট নকল (সিমুলেটেড)। কোনো কার্ড বা ফোন নম্বর নেওয়া হয় না।"],
    ] },
    en: { title: "Privacy notice", sections: [
      ["What we keep", "If you create an account we keep your name, email, upazila and a one-way hash of your password (not the password itself). If you save a result we keep only the disease, date and upazila."],
      ["What we do not keep", "Leaf photos are not stored after the result is shown. You can check a leaf without an account. Photos are never sent to officers or to the upazila office."],
      ["Joining the area overview", "Entirely optional. If you agree, the disease and upazila of your result are counted anonymously. The upazila office sees only totals, and only when at least 5 reports exist. You can stop or withdraw at any time."],
      ["Expert bookings", "When you book, you decide whether the officer sees your name and email. If not, they see only 'Farmer #number'."],
      ["Voice (microphone and reading aloud)", "When you ask by voice, your browser's own speech service turns your speech into text. In Chrome that is a Google service, so your speech may leave your phone. The DhanCheck server never receives or keeps any voice or audio; like a typed question, it gets only the text. Reading aloud uses your phone's own voice."],
      ["Voice call (with the officer you booked)", "On a call your voice goes straight to the officer's phone; the DhanCheck server does not receive, keep or record it. The server only holds the short connection-setup messages for a while (deleted within two hours). In a direct connection the two phones can see each other's network (IP) address, and the ordinary helper server used to find the connection (STUN, by default Google's) learns your address."],
      ["Checking without internet (model on the phone)", "When you press \"Keep it on this phone\", the model and some files are kept in your browser's storage. Photos are then checked on your phone and do not go to the server. The result is kept only in your phone's diary, as before. \"Remove from this phone\" deletes all of it."],
      ["Deleting", "On the Account page you can delete your account and saved results."],
      ["Payments", "In this demo payments are simulated. No card or phone numbers are collected."],
    ] },
  },
  terms: {
    bn: { title: "ব্যবহারের শর্ত", sections: [
      ["শুধু সহায়তা", "ধান চেক ছবি দেখে সম্ভাব্য রোগ অনুমান করে। এটি চূড়ান্ত রোগ নির্ণয় নয় এবং কৃষি বিশেষজ্ঞের বিকল্প নয়। ফল নিয়ে সন্দেহ থাকলে কৃষি কর্মকর্তার সঙ্গে কথা বলুন।"],
      ["কীটনাশক", "এই অ্যাপ কোনো কীটনাশক বা ছত্রাকনাশকের নাম, মাত্রা বা স্প্রের পরামর্শ দেয় না। এ বিষয়ে স্থানীয় কৃষি কর্মকর্তার পরামর্শ নিন।"],
      ["সীমাবদ্ধতা", "মডেলটি সাতটি অবস্থা চেনে এবং সব ধরনের মাঠের ছবিতে এখনো পরীক্ষা করা হয়নি। চেনা রোগের বাইরের রোগ বা পোকার ক্ষতিতে ভুল ফল আসতে পারে।"],
      ["পরামর্শের উৎস", "রোগের পরামর্শ ও প্রশ্নের উত্তর যাচাই-করা উৎস থেকে নেওয়া হয় এবং প্রতিটির উৎস দেখানো হয়। বর্তমানে এগুলো খসড়া, বিশেষজ্ঞের পর্যালোচনা বাকি।"],
      ["বুকিং ও পেমেন্ট", "ডেমোতে বুকিংয়ের পেমেন্ট নকল। সময় ধরে রাখার মেয়াদ শেষ হলে বুকিং বাতিল হয়। শুরুর ২ ঘণ্টার কম সময় থাকলে নিশ্চিত বুকিং বাতিল করা যায় না।"],
      ["অবস্থা", "এটি বিশ্ববিদ্যালয়ের প্রকল্প ডেমোর খসড়া শর্ত। বাস্তবে চালুর আগে পর্যালোচনা দরকার।"],
    ] },
    en: { title: "Terms of use", sections: [
      ["Decision support only", "DhanCheck guesses a likely disease from a photo. It is not a final diagnosis and not a replacement for an agriculture expert. If in doubt, talk to an agriculture officer."],
      ["Pesticides", "This app never gives pesticide or fungicide names, doses or spraying advice. Ask your local agriculture officer."],
      ["Limits", "The model knows seven conditions and has not yet been tested on all kinds of field photos. A disease or insect damage outside those may give a wrong result."],
      ["Source of advice", "Disease advice and answers come from reviewed sources and each shows its source. They are currently drafts and expert review is pending."],
      ["Bookings and payment", "Payments are simulated in the demo. A held time is released if not paid in time. A confirmed booking cannot be cancelled within 2 hours of its start."],
      ["Status", "These are draft terms for a university project demo. They must be reviewed before real use."],
    ] },
  },
};
