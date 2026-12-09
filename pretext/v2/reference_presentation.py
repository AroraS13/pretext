"""Authored player-facing prose for The Queen’s Fare, keyed by canonical IDs."""

INTERVIEW_REPLIES = {
    "curator": {
        "introduction": "I’m Edwin Saye. I authenticated the ruby and wrote the catalogue for tonight’s sale.",
        "relationship_collector": "I’ve borrowed pieces from the Vale family’s collection for years.",
        "relationship_butler": "In my view, Fenn knows Lorn’s old records better than anyone.",
        "relationship_investor": "Kersey recommended me for my first museum post and paid for it.",
    },
    "collector": {
        "introduction": "I’m Beatrice Vale, Esther’s younger sister. I went to court to settle the estate after the search for her was called off.",
        "relationship_curator": "Saye has borrowed pieces from my family’s collection for years. I remember how eager he was to work at Lorn.",
        "relationship_butler": "My family has trusted Fenn with private matters.",
        "relationship_investor": "I think Hugh is in a hurry to settle family business.",
    },
    "butler": {
        "introduction": "I’m Martin Fenn, the butler here at Lorn. I used to drive guests to the landing.",
        "relationship_collector": "I drove both Vale girls when they lived here.",
        "relationship_curator": "In my view, it’s hard for Saye to refuse Mr Kersey.",
        "relationship_investor": "Mr Kersey arranged tonight’s private sale.",
        "relationship_player": "I used to work with your father. I’m glad to see someone from your family working with the papers again.",
    },
    "investor": {
        "introduction": "I’m Hugh Kersey. My family ran the boats that carried Lorn’s guests. I arranged tonight’s private sale.",
        "relationship_curator": "I recommended Saye for his first museum post and paid for it. I still count on him for an honest opinion.",
        "relationship_collector": "Our parents used to settle disputes without telling Beatrice or me what was agreed.",
        "relationship_player": "I needed you to help me record the sale prices.",
    },
}

BRIEFING = "A priceless necklace has been stolen during a private sale at the Lorn Estate. When the curator, Edwin Saye, examines the jewel in its display cabinet, he discovers that someone has replaced it with a glass imitation.\n\nKnown as the Queen’s Fare, the necklace was once pledged by the Queen of Nerava to the boatmen who helped her people escape. Newspapers reported that it had gone down with the last ship out of Nerava, and for years no one knew otherwise. Its mysterious reappearance is what brought the guests to Lorn tonight.\n\nYou’ve come on behalf of the museum to examine the documents accompanying the necklace, but you have a personal reason for being here. Seventeen years ago, a young woman named Esther Vale disappeared from this very estate. Lorn blamed your father for her disappearance, and now his signature appears among the papers you’ve come to examine.\n\nHugh Kersey, the man behind tonight’s sale, insists that the transaction can still go ahead. At ten o’clock, the buyer is due to collect both the necklace and its records.\n\nSomeone at Lorn knows what happened tonight. They may also know what happened seventeen years ago."

ROOMS = {
    "gallery": "The exhibition has come to an abrupt end. The lantern is dark, with a slide still in its holder, and the necklace that brought everyone to Lorn lies beneath the glass.",
    "library": "During the years when Lorn sheltered refugees, the house kept a record of its guests in this library. Some of the people who passed through its doors travelled under borrowed names.",
    "security": "The recorder here tracks the movements of the old jewellery cabinet. Its playback drawer provides access to the recorded traces.",
    "study": "The lamp is still burning beside the telephone. Nearby, you find the merchant’s book and a safe.",
    "music": "This is where you and Kersey recorded the details of the sale. The chairs are still beside the wax recorder, with a view from Kersey’s seat through the doorway to the telephone in the study.",
}

EVIDENCE = {
    "display_case": "The necklace is still in its place on the velvet, but the ruby is nothing more than glass. Looking closely at the clasp, you notice that every link is gold-coloured.\n\nDespite the substitution, the wax seal around the glass lid is intact.",
    "opening_plate": "Taken at 9:06 p.m., this photograph shows the necklace beneath the cabinet glass. A single silver link stands out among the gold links of its clasp.",
    "cue_sheet": "LANTERN PRESENTATION\n\n9:12 p.m. | First bell: dim the lamps.\nSlides, in order: Crown, Boat, Widow.\n9:13 p.m. | Second bell: restore the lights.",
    "replica_invoice": "JEWELLER’S ORDER\n\nCustomer: Mr E. Saye\nItem: Glass replica of the Queen’s Fare\nPurpose: Exhibition photography\n\nDelivery instructions:\nLeave both necklaces at Lorn after the photographic sitting.",
    "sale_catalogue": "LOT 1: THE QUEEN’S FARE\n\nOnce pledged by the Queen of Nerava to the boatmen who helped her people flee the country, this celebrated jewel is offered for private sale following its recovery from a private collection abroad this spring.\n\nAuthenticated by Edwin Saye.",
    "old_photo": "An old photograph shows Esther Vale holding up a ruby necklace. A single silver link is visible at its clasp. Beneath the photograph, someone has written:\n\n“Music room. 17 October 1920, twenty past midnight. Esther laughing at my new camera.”",
    "passage_tickets": "Among the old shipping records is a receipt bearing your father’s signature. It records payment for two fares for the midnight crossing on the night of 16 October 1920.\n\nClipped to the receipt is the boarding list. Only one name appears on it: Esther Vale.",
    "press_clipping": "MISS VALE MISSING\n\nConflicting accounts have emerged concerning the whereabouts of Miss Esther Vale. The shipping office maintains that she sailed at midnight, while her sister, Miss Beatrice Vale, insists that Esther left for the railway following a quarrel.\n\nEnquiries at both stations have failed to uncover any record of her.",
    "accession_card": "GUEST-ROOM INVENTORY\n\nAn old inventory lists the rooms used to accommodate guests at Lorn. Each room was named for its wallpaper and assigned a number:",
    "sale_notice": "INSTRUCTIONS FOR COLLECTION\n\nLot 1: The Queen’s Fare\nCollection: 10 p.m.\n\nThe necklace and its sealed ownership file must be handed over together. Should the lot be withdrawn from sale, the file is to remain in the safe.\n\nTransit insurance takes effect when collection is signed for.",
    "passage_plan": "The plan shows a passage behind the gallery, from which the cabinet’s tray can be reached. Getting there on foot from either the music room or the study takes more than a minute.\n\nThe plan also shows that the chair beside the recorder faces the study telephone through the open doorway.",
    "logger_plate": "PLAYBACK DRAWER\n\nTo open the drawer, enter the numbers corresponding to the three lantern slides, in the order they were shown.",
    "tray_log": "The recorder tracks the glass lid and the cabinet tray separately. At 9:12 p.m., beside the mark for the first bell, the tray’s trace records a single movement out and back.\n\nThe trace for the glass remains flat from the opening photograph until the lights come back on.",
    "safe_plate": "SAFE INDEX\n\nUse the guest-room numbers listed on the inventory card in the library, in the following order:\n\nFERN, IVY, ROSE\n\nReturn the file before locking.",
    "buyer_wire": "A telegram from the buyer has been tucked inside the merchant’s book. In addition to accepting the price, he has made a request:\n\nPRICE ACCEPTED. INCLUDE ADDRESS OF WOMAN WHO FILED CLAIM. WILL COLLECT IN PERSON AT TEN.\n\nEMIL DACRE\n\nA note in pencil beneath it reads, “Saye, file with her letter.”",
    "call_slip": "TELEPHONE RECORD\n\nLine: Private study\nDestination: Dover\nName: Miss Ida Lark\n\nConnected at the first bell.\nDisconnected when the lights came back on.\n\nThe handwriting is Saye’s.",
    "safe_papers": "Among the papers concerning the necklace’s ownership is a letter signed only with an initial:\n\n“Another girl sailed on my ticket. Dacre paid for the names we had kept out of the records. He took Marta away before dawn, and she never came back.\n\nIf you must reply, please use the enclosed address. I beg you not to give it to the buyer.\n\nE.”\n\nAn envelope with a Dover address is folded inside the letter.",
    "duet_cylinder": "On the recording, the first bell is followed by your own voice reading a lot number. Kersey answers with the price. The two of you continue alternating without interruption, both voices at the recorder until the second bell.",
}

RECONSTRUCTION = "Fenn had no intention of selling the ruby. He was trying to stop the handover. While the guests watched the lantern slides, he turned the cabinet’s rear tray from the passage behind the gallery, exchanged the necklace for Saye’s exhibition copy, and hid the original in the piano bench. Neither you nor Kersey had left the recorder, and Beatrice and Saye were together at the study telephone.\n\nThe reason for the theft lay in the night Esther disappeared. Seventeen years ago, another girl sailed in Esther’s coat, using her ticket. Your father had arranged both fares. Esther remained at Lorn, where she saw Dacre take Marta away after paying for the refugees’ names. Marta never returned. Esther subsequently lived under the name Ida Lark.\n\nWhen Esther wrote to Lorn to stop the sale, she included her address. Dacre wanted that address along with the necklace. Fenn remembered the consequences of revealing a refugee’s name, and understood that if the ruby was withdrawn from sale, the ownership papers would remain in the safe. That was why he took it.\n\nWith the sale stopped, Beatrice was able to warn her sister before Dacre received the address. You leave Lorn with a copy of the receipt bearing your father’s signature, and the knowledge that he had done exactly what he was paid to do."
