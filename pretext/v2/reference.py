"""Server-only handcrafted case. Review walkthrough lives under tests/fixtures/v2."""
from pretext.v2.contracts import (
    BackgroundFact, CaseDefinition, Character, Checkpoint, Choice, Claim, Crime, EventOption, Evidence, Gate,
    Knowledge, LedgerEvent, Phrase, ProofGroup, Puzzle, Room, Rule, Theory,
)
from pretext.v2 import reference_presentation as presentation

REFERENCE_CASE_ID = "meridian_at_blackwood"
# Beatrice's account of the call and Saye's presence corroborate the study line's timing.
REFERENCE_FILING_RULE = Rule(requires=("passage_plan", "call_slip", "collector_call", "collector_crane"),
                             suspects=("curator", "butler", "investor"))


def clue(id, room, label, text, *facts, puzzle=None, marks=None, title=None):
    if marks:
        text += " " + ", ".join(f"{name.title()} = {digit}" for name, digit in marks.items()) + "."
    return Evidence(id=id, room_id=room, object_id=f"prop_{id}", object_name=label, title=title or label,
                    text=text, ledger_ids=facts, puzzle_id=puzzle, marks=marks or {})


def event(id, start, end, room, actors, fact):
    # Minutes place each event in the ledger's reference day. Dated historical records are
    # linked to the scene where they were kept or brought out for tonight's sale.
    return LedgerEvent(id=id, minute=start, end_minute=end, room_id=room, actors=actors, fact=fact)


def reference_case() -> CaseDefinition:
    case = _reference_facts()
    evidence = []
    for item in case.evidence:
        text = presentation.EVIDENCE[item.id]
        if item.marks:
            text += "\n\n" + "\n".join(f"{name.title()} = {digit}" for name, digit in item.marks.items())
        evidence.append(item.model_copy(update={"text": text}))
    return case.model_copy(update={
        "briefing": presentation.BRIEFING,
        "rooms": tuple(room.model_copy(update={"description": presentation.ROOMS[room.id]}) for room in case.rooms),
        "evidence": tuple(evidence),
        "crime": case.crime.model_copy(update={"reconstruction": presentation.RECONSTRUCTION}),
    })


def _reference_facts() -> CaseDefinition:
    return CaseDefinition(
        id=REFERENCE_CASE_ID,  # Stable reference slot used by the offline generation evaluator.
        title="The Queen’s Fare",
        briefing=(
            "The Queen’s Fare was a queen’s promise to pay the boatmen who carried her people to safety. "
            "The papers said it went down with the last ship out of Nerava. Tonight it turned up at a private sale at the Lorn Estate. "
            "Now there’s glass where the ruby should be. At ten the buyer’s car comes for the necklace and its papers. "
            "Kersey insists he can still make the sale. You came to check the papers for the museum. Your father’s "
            "name is in them. Seventeen years ago the manor blamed him when Esther Vale vanished."
        ),
        player_alibi=(
            "Kersey and you were in the music room from the first bell to the second. You read each lot number "
            "into the recorder and he read the corresponding price. Your chair faced the list. His faced the study door."
        ),
        start_room_id="gallery",
        rooms=(
            Room(id="gallery", name="Exhibition Gallery",
                 description="The necklace lies on velvet. The lantern has gone out, and a slide is still in its holder."),
            Room(id="library", name="Library",
                 description="Lorn kept its guest books here, even in the years when the names in them were borrowed."),
            Room(id="security", name="Security Office",
                 description="A recorder keeps track of the old jewellery cabinet. Its drawer is locked."),
            Room(id="study", name="Private Study",
                 description="The telephone sits beside a locked safe. The lamp is still on."),
            Room(id="music", name="Music Room",
                 description="Two chairs face a wax recorder. Through the open doorway you can see the study telephone."),
        ),
        characters=(
            Character(id="curator", name="Edwin Saye", role="Curator",
                      introduction="He authenticated the ruby and wrote the sale catalogue. Kersey paid for his first museum post."),
            Character(id="collector", name="Beatrice Vale", role="Collector",
                      introduction="Esther was her elder sister. She went to court to settle the estate when the search was called off."),
            Character(id="butler", name="Martin Fenn", role="Butler",
                      introduction="He drove guests to the landing when Lorn took in exiles. Your father used to work with him."),
            Character(id="investor", name="Hugh Kersey", role="Investor",
                      introduction="His family ran the boats that carried Lorn’s guests. He arranged tonight’s private sale."),
        ),
        methods=(
            Choice(id="early_switch", label="Put the copy in the cabinet before the photograph"),
            Choice(id="lift_glass", label="Lifted the glass to switch the necklaces"),
            Choice(id="tray_exchange", label="Switched the necklaces on the cabinet’s rear tray"),
        ),
        motives=(
            Choice(id="private_sale", label="Sell the ruby privately"),
            Choice(id="block_handover", label="Stop the buyer taking the lot and its papers"),
            Choice(id="insurance", label="Collect insurance on the missing ruby"),
        ),
        ledger=(
            event("archive_opened", 1120, 1120, "library", ("curator",),
                  "The papers laid out for sale include the 1920 fare receipt, the press account, and an album photo. "
                  "On the night recorded there, the player’s father booked a boat seat in Esther's name. She gave it "
                  "to a refugee in her coat so the woman would not have to board under her own name. Esther stayed "
                  "behind and was photographed holding the original, with its silver clasp repair, after the boat left. "
                  "The seat in the other woman's real name went unused. Fenn drove the other woman "
                  "to the boat and answered questions afterwards with the name on the ticket. The queen's agent had "
                  "entrusted the necklace to Esther, who left it with Kersey's father to pay for more crossings. "
                  "He kept it. Kersey inherited it and told Saye it came from abroad."),
            event("sale_terms", 1140, 1140, "library", (),
                  "The buyer collects the lot with the entire ownership file at ten. If the lot is withdrawn, "
                  "the safe retains the file. Transit insurance starts on signed collection."),
            event("copy_ordered", 1170, 1170, "gallery", ("curator", "butler"),
                  "Saye had an exhibition copy made for photography and brought it out that evening. "
                  "Fenn saw where Saye left it on the shelf behind the screen."),
            event("ownership_claim", 1190, 1190, "study", ("curator", "investor", "butler"),
                  "Esther asked the house to suspend the sale. She enclosed her address as Ida Lark for a reply. "
                  "Kersey told Dacre a woman had filed a claim; Dacre asked for her address. "
                  "Saye filed the letter in the safe with the auction papers. After seeing it and Dacre's wire, "
                  "Fenn told Saye he had seen Dacre pay a shipping agent for the guests' real names in 1920, and "
                  "had seen Dacre take Marta away that night. She never came back. Fenn asked to withdraw the lot and leave the "
                  "letter in the safe. Saye said only Kersey could withdraw the lot and Kersey refused."),
            event("father_envelope", 1247, 1247, "library", ("butler", "player", "collector"),
                  "Beatrice saw Fenn give the player an envelope containing an old carbon of the two fares. "
                  "The player put the envelope down with the shipping papers."),
            event("original_display", 1266, 1266, "gallery", ("curator",),
                  "Saye photographed the original under the glass at 9:06. Its eight gold clasp links and one silver "
                  "repair link match the photograph from 1920. The exhibition copy has all gold-coloured links."),
            event("box_sealed", 1267, 1267, "gallery", ("curator",),
                  "Saye sealed the edges of the glass with wax. A tray could still turn from the rear passage."),
            event("slide_show", 1272, 1273, "gallery", (),
                  "The gallery lights dimmed while the lantern showed three slides about the queen's crossings. "
                  "The slides were called Crown, Boat, and Widow."),
            event("recorded_prices", 1272, 1273, "music", ("investor", "player"),
                  "Kersey and the player read alternate lines into the recorder. From his chair Kersey watched "
                  "Beatrice take the telephone in the next room. There was no break in the reading."),
            event("study_call", 1272, 1273, "study", ("collector", "curator"),
                  "Beatrice called Esther in Dover from the study telephone through the entire slide show. "
                  "Saye brought the catalogue into the study at the first bell and stayed beside her chair. "
                  "He heard Esther object to his account of the necklace and offered to correct it after the sale."),
            event("exchange", 1272, 1273, "gallery", ("butler",),
                  "Fenn turned the tray from the rear passage, took the ruby, and put Saye’s exhibition copy "
                  "on the velvet. He hid the genuine necklace in the music room’s piano bench. He meant to stop "
                  "the handover and get Esther a warning before her address could reach Dacre."),
            event("copy_discovered", 1274, 1274, "gallery", ("curator",),
                  "Saye found the replica under glass with all gold-coloured links. The wax was intact."),
            event("recovery", 1310, 1310, "music", (),
                  "The ruby was recovered from the piano bench. The sale was stopped, and Beatrice got a warning "
                  "to Esther before Dacre received the address."),
        ),
        crime=Crime(
            theory=Theory(suspect_id="butler", method_id="tray_exchange", motive_id="block_handover"),
            event_id="exchange",
            reconstruction=(
                "Fenn switched the necklaces on the rear tray while the gallery watched the slides. "
                "He used Saye’s exhibition copy and hid the real ruby in the piano bench. While you and Kersey "
                "read at the recorder, Beatrice was on the study telephone with Esther. Saye stood beside her.\n\n"
                "The girl who sailed seventeen years ago wore Esther’s coat and used her ticket. Your father had "
                "booked both seats. Esther stayed at Lorn while Dacre paid for the refugees’ names. She saw him "
                "take Marta away. Marta never came back. Esther later lived under the name Ida Lark. When she tried to stop "
                "the sale, she gave Lorn a return address. Dacre wanted that address with the ruby. Fenn had seen "
                "what a name could cost. He took the necklace to keep the ownership papers in the safe.\n\n"
                "The sale was stopped and Beatrice got a warning through to her sister. You left with a copy of the "
                "fare receipt. Your father had done exactly what he was paid to do."
            ),
        ),
        evidence=(
            clue("display_case", "gallery", "Display cabinet",
                 "The clasp has only gold-coloured links. The stone is glass. The wax seal on the lid is unbroken.",
                 "box_sealed", "copy_discovered"),
            clue("opening_plate", "gallery", "Opening photograph",
                 "9:06 p.m. The ruby is already under the glass. One silver link stands out against the gold clasp.",
                 "original_display"),
            clue("cue_sheet", "gallery", "Lantern cue sheet",
                 "9:12–9:13 p.m. Dim the lamps for the three slides. Crown first, then Boat, then Widow. "
                 "Ring once to begin and once for lights up.", "slide_show"),
            clue("replica_invoice", "gallery", "Jeweller’s invoice slip",
                 "‘Mr E. Saye. One glass copy of the Queen’s Fare, for exhibition photography. "
                 "Leave both necklaces at Lorn after the sitting.’", "copy_ordered"),
            clue("sale_catalogue", "gallery", "Auction catalogue",
                 "‘Lot 1. The Queen’s Fare, pledge of the Queen of Nerava to the refugee boatmen. Recovered from a "
                 "private collection abroad this spring. Authenticated by Edwin Saye.’", "archive_opened"),
            clue("old_photo", "library", "Album photograph",
                 "Esther Vale holds a ruby necklace up to the camera. One link at the clasp is silver. The caption reads, "
                 "‘Music room. 17 October 1920, twenty past midnight. Esther laughing at my new camera.’", "archive_opened"),
            clue("passage_tickets", "library", "Shipping invoice",
                 "‘Night of 16 October 1920. Midnight sailing. Two fares received.’ The signature is your father’s. "
                 "Clipped to the copy is the boarding list. It has just one name, Esther Vale.",
                 "archive_opened", "father_envelope"),
            clue("press_clipping", "library", "Newspaper insert",
                 "‘MISS VALE MISSING. The shipping office says Miss Vale sailed at midnight. Miss Beatrice "
                 "Vale insists her sister left for the railway after a quarrel. Neither station has a record of her.’",
                 "archive_opened"),
            clue("accession_card", "library", "Guest-room inventory card",
                 "A card numbers the rooms once used for overnight guests. The names on the card are from the old wallpaper.",
                 "ownership_claim", marks={"rose": 4, "ivy": 7, "fern": 2}),
            clue("sale_notice", "library", "Sale notice",
                 "‘Lot 1. Collection at ten. Release the necklace and the sealed ownership file together, or keep the "
                 "file in the safe if the lot is withdrawn. Insurance begins on signed collection.’", "sale_terms"),
            clue("passage_plan", "security", "Passage plan",
                 "The cabinet tray opens into the rear passage. It takes over a minute to reach it from the music room "
                 "or the study. The chair by the recorder faces the study telephone through the doorway.", "recorded_prices", "exchange"),
            clue("logger_plate", "security", "Recorder legend",
                 "‘To open the playback drawer, enter the numbers for the three lantern slides in the order they were shown.’",
                 "slide_show", marks={"boat": 8, "widow": 3, "crown": 6}),
            clue("tray_log", "security", "Playback compartment",
                 "The first bell at 9:12 is marked on the strip. Right beside it the tray line goes out and back once. "
                 "The glass line stays flat from the opening photograph to lights up.",
                 "exchange", "box_sealed", puzzle="recorder", title="Cabinet recorder strip"),
            clue("safe_plate", "study", "Safe index",
                 "‘Use the guest-room numbers from the library card. Fern, Ivy, Rose. Return file before locking.’",
                 "ownership_claim"),
            clue("buyer_wire", "study", "Merchant’s book",
                 "A telegram is tucked into the book. ‘Price accepted. Include the address of the woman who filed the "
                 "claim. I will collect in person at ten. — Emil Dacre’ A pencil note reads, ‘Saye, file with her letter.’",
                 "ownership_claim", title="Buyer’s telegram"),
            clue("call_slip", "study", "Telephone slip",
                 "‘Study line. Dover, Miss Ida Lark. Connected at the first bell. Disconnected at lights up.’ "
                 "The note is in Saye’s handwriting.", "study_call"),
            clue("safe_papers", "study", "Safe papers",
                 "‘A girl sailed on my ticket. Dacre bought the names we kept off the books. He took Marta before dawn. "
                 "She never came back. If you must reply, use the address I’ve enclosed. I beg you to keep it from the "
                 "buyer. — E.’ An envelope with a Dover address is folded inside.", "ownership_claim", "archive_opened",
                 puzzle="study_safe", title="Letter in the ownership file"),
            clue("duet_cylinder", "music", "Sale recording cylinder",
                 "Between the two bells, your voice reads each lot number and Kersey answers with the price. "
                 "Neither voice leaves the recorder.", "recorded_prices"),
        ),
        puzzles=(
            Puzzle(id="study_safe", requires=("accession_card", "safe_plate"),
                   digits=(("accession_card", "fern"), ("accession_card", "ivy"), ("accession_card", "rose")),
                   hint="Use the room order on the safe index and the numbers from the guest-room card in the library."),
            Puzzle(id="recorder", requires=("cue_sheet", "logger_plate"),
                   digits=(("logger_plate", "crown"), ("logger_plate", "boat"), ("logger_plate", "widow")),
                   hint="The gallery cue sheet gives the slide order. The recorder legend gives each slide a number."),
        ),
        knowledge=(
            Knowledge(
                suspect_id="curator", objective="Speak precisely. Correct a mistaken description before offering an "
                                               "interpretation. Defend the work you can stand behind and be frank "
                                               "about anything the guest can substantiate.",
                concern="Saye signed off on a false history for the ruby to keep his post and nearly exposed Esther.",
                relationships={"collector": "You have borrowed from her family’s collection for years.",
                               "investor": "His recommendation opened doors for you. Lately he has expected more in return.",
                               "butler": "In my view, Fenn knows Lorn’s old records better than anyone."},
                speakable_facts=(
                    BackgroundFact(text="I authenticated the ruby and wrote the catalogue for tonight’s sale."),
                    BackgroundFact(text="Kersey recommended me for my first museum post and paid for it."),
                    BackgroundFact(text="I have borrowed pieces from the Vale family’s collection for years."),
                    BackgroundFact(text="In my view, Fenn knows Lorn’s old records better than anyone."),
                    BackgroundFact(text="I examined the necklace in the cabinet and found that the stone was glass."),
                    BackgroundFact(text="I took the 9:06 p.m. photograph of the original ruby under the glass. "
                                        "The original's clasp had one silver repair link.", requires=("opening_plate",)),
                    BackgroundFact(text="After the slides I found a glass copy under the glass. Its clasp links "
                                        "were all gold-coloured and the wax was intact.", requires=("display_case",)),
                    BackgroundFact(text="After taking the opening photograph, I sealed the edges of the glass lid with wax.",
                                   requires=("opening_plate", "display_case")),
                ),
                phrases=(Phrase(id="pause", text="You’re entitled to an answer."),
                         Phrase(id="deflect", text="Show me what you’re working from.")),
                claims=(
                    Claim(id="curator_alibi", topic="alibi", kind="cover_story",
                          text="I was by the gallery screen checking my notes through the slides.", ledger_ids=("study_call",)),
                    Claim(id="curator_copy", topic="replica", kind="observation",
                          text="I ordered a copy we could use for photographs without the guard. I left it on the shelf "
                               "behind the gallery screen. It was gone by the time I checked.",
                          ledger_ids=("copy_ordered", "exchange"), gates=(Gate(present=("replica_invoice",)),)),
                    Claim(id="curator_retract", topic="alibi", kind="admission",
                          text="I was in the study. Esther told me she’d left the ruby at Lorn to pay for more "
                               "crossings. I’d put ‘from abroad’ in the catalogue on Kersey’s word. I was afraid to "
                               "withdraw it. He could see to it I never worked in another museum.",
                          ledger_ids=("study_call",), gates=(Gate(present=("collector_crane",)),),
                          supersedes=("curator_alibi",)),
                    Claim(id="curator_voss", topic="buyer", kind="observation",
                          text="Fenn saw Dacre’s wire. He told me he’d watched Dacre pay for the names and take a woman "
                               "from this house. He said, ‘Keep the file here. Her address is in it.’ He asked me to "
                               "pull the lot. I told him only Kersey could.",
                          ledger_ids=("ownership_claim",), gates=(Gate(present=("safe_papers", "buyer_wire")),)),
                ),
            ),
            Knowledge(
                suspect_id="collector", objective="Use quiet directness and dry reserve. Choose your words carefully "
                                                 "when questions turn to family. Answer for what you saw yourself.",
                concern="Beatrice has helped Esther stay hidden for seventeen years and fears breaking her promise.",
                relationships={"curator": "You remember how eager he was to work at Lorn. He has more to lose now.",
                               "butler": "Your family has trusted Fenn with things it would never put in writing.",
                               "investor": "I think Hugh is in a hurry to settle family business."},
                speakable_facts=(
                    BackgroundFact(text="I’m Esther Vale’s younger sister."),
                    BackgroundFact(text="I went to court to settle the estate after the search for my sister was called off."),
                    BackgroundFact(text="Saye has borrowed pieces from my family’s collection for years."),
                    BackgroundFact(text="I remember how eager Saye was to work at Lorn."),
                    BackgroundFact(text="My family has trusted Fenn with private matters."),
                    BackgroundFact(text="I think Hugh is in a hurry to settle family business."),
                    BackgroundFact(text="I saw Fenn hand you an envelope in the library before the slides."),
                    BackgroundFact(text="The newspaper reported that the shipping office said Esther sailed at midnight. "
                                        "It also said neither railway station had any record of her.",
                                   requires=("press_clipping",)),
                ),
                phrases=(Phrase(id="pause", text="I’d rather you heard it from me."),
                         Phrase(id="deflect", text="Which part do you want me to account for?")),
                claims=(
                    Claim(id="collector_alibi", topic="alibi", kind="cover_story",
                          text="I sat by the aisle for all three slides. I didn’t leave the gallery.", ledger_ids=("study_call",)),
                    Claim(id="collector_departure", topic="departure", kind="cover_story",
                          text="Esther said she was taking the train. We’d quarrelled. I never heard from her again.",
                          ledger_ids=("archive_opened", "study_call")),
                    Claim(id="collector_crane", topic="company", kind="observation",
                          text="Saye brought the catalogue in at the first bell. I held the receiver out so he could "
                               "hear Esther. He stayed beside my chair until the lamps came back on.",
                          ledger_ids=("study_call",),
                          gates=(Gate(present=("call_slip",), recorded=("collector_call",)),)),
                    Claim(id="collector_call", topic="call", kind="admission",
                          text="Ida Lark is Esther. She’s alive. I called her from the study during the slides. "
                               "Seventeen years ago she asked me to let people think she was gone. I kept my word.",
                          ledger_ids=("archive_opened", "study_call"),
                          gates=(Gate(present=("call_slip",)), Gate(present=("old_photo", "passage_tickets"))),
                          supersedes=("collector_alibi", "collector_departure")),
                ),
            ),
            Knowledge(
                suspect_id="butler", objective="Let the guest finish. Give plain, practical answers and be exact about "
                                              "what you handled and what you saw.",
                concern="Fenn means to keep Esther’s address out of Dacre’s hands and has promised to protect her.",
                relationships={"collector": "You drove both Vale girls when they lived here.",
                               "curator": "In my view, it’s hard for Saye to refuse Mr Kersey.",
                               "player": "You were glad to see someone from the family working with the papers again."},
                speakable_facts=(
                    BackgroundFact(text="I handed you an envelope in the library before the slides."),
                    BackgroundFact(text="I’m the butler at Lorn."),
                    BackgroundFact(text="I used to drive guests to the landing when Lorn sheltered exiles."),
                    BackgroundFact(text="I used to work with your father."),
                    BackgroundFact(text="I drove both Vale girls when they lived here."),
                    BackgroundFact(text="I’m glad to see someone from your family working with the papers again."),
                    BackgroundFact(text="In my view, it’s hard for Saye to refuse Mr Kersey."),
                    BackgroundFact(text="Mr Kersey arranged tonight’s private sale."),
                    BackgroundFact(text="I saw where Saye left the copy, on the shelf behind the gallery screen.",
                                   requires=("curator_copy",)),
                ),
                phrases=(Phrase(id="pause", text="I remember that night very well."),
                         Phrase(id="deflect", text="I’ll answer for what was in my hands.")),
                claims=(
                    Claim(id="butler_alibi", topic="alibi", kind="cover_story",
                          text="I was seeing that the front doors stayed shut while the lamps were down.",
                          ledger_ids=("exchange",)),
                    Claim(id="butler_departure", topic="departure", kind="cover_story",
                          text="I drove Miss Esther to the landing. She wore her grey coat with the wide collar.",
                          ledger_ids=("archive_opened",)),
                    Claim(id="butler_passage", topic="passage", kind="admission",
                          text="Esther put her coat round the girl and told me to drive. I gave the police the name "
                               "on the ticket. Your father booked both seats. He wasn’t the one who wanted the girl’s name.",
                          ledger_ids=("archive_opened", "father_envelope"),
                          gates=(Gate(present=("old_photo", "passage_tickets")), Gate(present=("safe_papers",))),
                          supersedes=("butler_departure",)),
                    Claim(id="butler_envelope", topic="envelope", kind="observation",
                          text="I gave you a copy of the fares. Your father kept that copy because nobody at Lorn "
                               "would say he’d done as he was asked.", ledger_ids=("father_envelope",),
                          gates=(Gate(present=("passage_tickets",)),)),
                ),
            ),
            Knowledge(
                suspect_id="investor", objective="Keep the sale orderly. Speak with courteous briskness. Distinguish "
                                                "what you know from what you’ve heard about your family.",
                concern="Kersey knows some of his father’s profits came from selling refugee names and fears the old accounts becoming public.",
                relationships={"curator": "You put him forward for his post. You still count on him to give you an honest opinion.",
                               "collector": "Your parents used to settle disputes without telling either of you what was agreed.",
                               "player": "You needed someone to record the sale prices with you. You knew this guest had a reason to be careful."},
                speakable_facts=(
                    BackgroundFact(text="We were both at the recorder in the music room from the first "
                                        "bell to the second. Your chair faced the list; mine faced the study door."),
                    BackgroundFact(text="My family ran the boats that carried Lorn’s guests."),
                    BackgroundFact(text="I arranged tonight’s private sale."),
                    BackgroundFact(text="I recommended Saye for his first museum post and paid for it."),
                    BackgroundFact(text="I still count on Saye to give me an honest opinion."),
                    BackgroundFact(text="Our parents used to settle disputes without telling Beatrice or me what was agreed."),
                    BackgroundFact(text="I needed you to help me record the sale prices."),
                    BackgroundFact(text="The sale notice sets collection for ten. The buyer is to be given both the "
                                        "necklace and the sealed ownership file.", requires=("sale_notice",)),
                    BackgroundFact(text="The written terms say transit insurance starts when collection is signed for.",
                                   requires=("sale_notice",)),
                ),
                phrases=(Phrase(id="pause", text="I thought we’d leave that in the family."),
                         Phrase(id="deflect", text="I’d like to be sure we’re discussing the same thing.")),
                claims=(
                    Claim(id="investor_alibi", topic="alibi", kind="observation",
                          text="You read the lot numbers. I read the prices. We were both there until the second bell.",
                          ledger_ids=("recorded_prices",)),
                    Claim(id="investor_sighting", topic="sighting", kind="observation",
                          text="I was facing the study door. I could see Beatrice on the telephone from the first bell "
                               "to the second. I didn’t say anything because I thought she was calling about family business.",
                          ledger_ids=("recorded_prices", "study_call"),
                          gates=(Gate(present=("passage_plan", "collector_call")),)),
                    Claim(id="investor_buyer", topic="buyer", kind="observation",
                          text="Dacre knew my father. He offered the full price on condition he got the papers as well. "
                               "I agreed to the usual sale terms. I hadn’t asked to see the letter myself.",
                          ledger_ids=("ownership_claim", "sale_terms"), gates=(Gate(present=("buyer_wire",)),)),
                ),
            ),
        ),
        rules=(
            Rule(requires=("opening_plate", "display_case"), methods=("lift_glass", "tray_exchange")),
            Rule(requires=("display_case", "tray_log"), methods=("early_switch", "tray_exchange")),
            Rule(requires=("duet_cylinder", "passage_plan"), suspects=("curator", "collector", "butler")),
            Rule(requires=("passage_plan", "call_slip", "investor_sighting"), suspects=("curator", "butler", "investor")),
            Rule(requires=("passage_plan", "call_slip", "collector_crane"), suspects=("collector", "butler", "investor")),
            Rule(requires=("sale_notice",), motives=("private_sale", "block_handover")),
            Rule(requires=("safe_papers", "buyer_wire", "curator_voss"), motives=("block_handover", "insurance")),
        ),
        proof=(
            ProofGroup(alternatives=(("opening_plate", "display_case", "tray_log"),)),
            ProofGroup(alternatives=(("duet_cylinder", "passage_plan", "call_slip", "investor_sighting", "collector_crane"),)),
            ProofGroup(alternatives=(("sale_notice", "safe_papers", "buyer_wire", "curator_voss"),)),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(
                EventOption(id="envelope_doubt", actor_id="collector", target_id="player",
                            claim="Fenn slipped you something before the lights went down. "
                                  "I’d like to know who was with you while the necklace went missing.",
                            requires=("opening_plate",), counterproof=(("duet_cylinder",), ("investor_alibi",)),
                            allows_personal_alibi=True),
            )),
            Checkpoint(at=8, options=(
                EventOption(id="copy_doubt", actor_id="collector", target_id="curator",
                            claim="Edwin, you paid for a copy. What puts you away from the cabinet "
                                  "when the lights were down?",
                            requires=("replica_invoice",),
                            counterproof=(("passage_plan", "call_slip", "collector_crane"),)),
            )),
        ),
    )
