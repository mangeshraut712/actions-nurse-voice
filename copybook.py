# Only these reviewed strings may cross the speech boundary.
SCRIPTS = {
    "python": {
        "en": "Python couldn't find a module. Check which folder the job runs in. Then check whether the module is listed in the project's dependencies.",
        "mr": "पायथनला आवश्यक मॉड्यूल सापडलं नाही. आधी जॉब कोणत्या फोल्डरमधून चालतो ते तपासा. मग प्रोजेक्टच्या डिपेंडन्सी यादीत हे मॉड्यूल आहे का ते पाहा.",
        "hi": "पाइथन को ज़रूरी मॉड्यूल नहीं मिला। पहले देखें कि जॉब किस फ़ोल्डर से चल रहा है। फिर जाँचें कि मॉड्यूल प्रोजेक्ट की डिपेंडेंसी सूची में है या नहीं।",
    },
    "typescript": {
        "en": "TypeScript couldn't find a named export. In the revision that failed, compare the imported name with the names the module exports.",
        "mr": "टाइपस्क्रिप्टला अपेक्षित एक्सपोर्ट सापडला नाही. बिल्ड फेल झालेल्या आवृत्तीत, इम्पोर्ट केलेलं नाव आणि मॉड्यूलने एक्सपोर्ट केलेली नावं जुळतात का ते तपासा.",
        "hi": "टाइपस्क्रिप्ट को ज़रूरी एक्सपोर्ट नहीं मिला। जिस संस्करण का बिल्ड फ़ेल हुआ, उसमें इम्पोर्ट किए गए नाम को मॉड्यूल के एक्सपोर्ट किए गए नामों से मिलाएँ।",
    },
    "npm": {
        "en": "N P M reports a lockfile mismatch. Compare the dependency versions in the package manifest and the lockfile used by this job.",
        "mr": "एन पी एम नुसार लॉक फाइल जुळत नाही. या जॉबमध्ये वापरलेल्या पॅकेज यादीतल्या आणि लॉक फाइलमधल्या डिपेंडन्सीच्या आवृत्त्या तपासा.",
        "hi": "एन पी एम के अनुसार लॉक फ़ाइल मेल नहीं खाती। जॉब में इस्तेमाल हुई पैकेज सूची और लॉक फ़ाइल में डिपेंडेंसी के संस्करणों की तुलना करें।",
    },
    "disk": {
        "en": "The runner ran out of disk space. Check disk usage just before the failing step, including temporary files and build artifacts.",
        "mr": "रनरच्या डिस्कवर जागा उरली नाही. ज्या टप्प्यावर त्रुटी आली, त्याआधी तात्पुरत्या फाइल्स आणि बिल्डसाठी किती जागा वापरली होती ते तपासा.",
        "hi": "रनर की डिस्क पर जगह नहीं बची। जिस चरण में त्रुटि आई, उसके ठीक पहले अस्थायी फ़ाइलों और बिल्ड ने कितनी जगह ली थी, यह जाँचें।",
    },
    "unknown": {
        "en": "There isn't enough evidence to identify the failure. Include the failing step and the first error, with a line on either side. Remove private details first.",
        "mr": "त्रुटी ओळखण्यासाठी पुरेशी माहिती नाही. खाजगी माहिती काढून टाका. अयशस्वी टप्पा आणि पहिला त्रुटी संदेश द्या. त्याच्या आधीची आणि नंतरची एक ओळही द्या.",
        "hi": "त्रुटि पहचानने के लिए पर्याप्त जानकारी नहीं है। निजी जानकारी हटा दें। असफल चरण और पहली त्रुटि के साथ उसके पहले और बाद की एक एक लाइन भी दें।",
    },
}
