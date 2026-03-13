def get_text(language: str, key: str, **vars):
    dict_ = {
        "en": {
            "askInterest": "Are you interested in participating in the upcoming procurement RFQ? Press 1 for yes. Press 2 for no. Press 0 to connect to customer success.",
            "askNoReason": "Please select the reason. Press 1 for lane issue. Press 2 for commercial issue. Press 3 for capacity unavailable. Press 4 for documents or E M D issue. Press 5 for other. Press 0 to connect to customer success.",
            "deadlineInfo": "Thank you. Please submit the rate card by {deadline}.",
            "finalReminder": "This is the final reminder. Today is the last day to submit the rate card, which is due on {deadline}.",
            "transferToSupport": "Please stay on the line while we connect you to our customer success team.",
            "supportUnavailable": "Our customer success team is currently unavailable. We will contact you shortly.",
            "goodbye": "Thank you. Goodbye.",
            "invalid": "Invalid input. Please try again.",
            "otherReasonWhatsapp": "We will send you a WhatsApp message. If you want to share the reason, please reply there. Thank you.",
            "thankYouComplete": "Thank you. We have received your submissions.",
        },
        "hi": {
            "askInterest": "Kya aap aane wali procurement RFQ mein participate karna chahte hain? Haan ke liye 1 dabaiye. Nahi ke liye 2 dabaiye. Customer success team se baat karne ke liye 0 dabaiye.",
            "askNoReason": "Kripya karan chuniye. Lane issue ke liye 1. Commercial issue ke liye 2. Capacity unavailable ke liye 3. Documents ya E M D issue ke liye 4. Other ke liye 5 dabaiye. Customer success team se baat karne ke liye 0 dabaiye.",
            "deadlineInfo": "Dhanyavaad. Kripya {deadline} tak rate card submit kijiye.",
            "finalReminder": "Yeh final reminder hai. Aaj rate card submit karne ki aakhri tareekh hai, jo {deadline} hai.",
            "transferToSupport": "Kripya line par bane rahiye. Hum aapko customer success team se jod rahe hain.",
            "supportUnavailable": "Customer success team abhi uplabdh nahi hai. Hum aapse jaldi sampark karenge.",
            "goodbye": "Dhanyavaad. Namaste.",
            "invalid": "Galat input. Kripya phir se koshish kijiye.",
            "otherReasonWhatsapp": "Hum aapko WhatsApp message bhejenge. Agar aap karan batana chahte hain to wahan reply kariye. Dhanyavaad.",
            "thankYouComplete": "Dhanyavaad. Humein aapke sabhi submissions mil gaye hain.",
        },
    }
    text = dict_.get(language or "en", dict_["en"])[key]
    return text.format(**vars)
