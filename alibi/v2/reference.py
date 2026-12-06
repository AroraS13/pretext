"""Server-only handcrafted case. Review walkthrough lives under tests/fixtures/v2."""
from alibi.v2.contracts import (
    CaseDefinition, Character, Checkpoint, Choice, Claim, Crime, EventOption, Evidence, Gate,
    Knowledge, LedgerEvent, Phrase, ProofGroup, Puzzle, Room, Rule, Theory,
)


def clue(id, room, label, text, *facts, puzzle=None, marks=None, title=None):
    if marks:
        text += " " + ", ".join(f"{name.title()} = {digit}" for name, digit in marks.items()) + "."
    return Evidence(id=id, room_id=room, object_id=f"prop_{id}", object_name=label, title=title or label,
                    text=text, ledger_ids=facts, puzzle_id=puzzle, marks=marks or {})


def event(id, start, end, room, actors, fact):
    # Everything in the ledger takes place on the evening of the exhibition.
    return LedgerEvent(id=id, minute=start, end_minute=end, room_id=room, actors=actors, fact=fact)


def reference_case() -> CaseDefinition:
    return CaseDefinition(
        id="meridian_at_blackwood",
        title="The Meridian at Blackwood",
        briefing=(
            "The Meridian Dial, a brass tide instrument on loan to Blackwood Manor, went on display "
            "before tonight’s lantern recital. At the end of the recital, the dial in the case was a copy. "
            "The other guests are taking accounts before the household calls the constable. You were "
            "invited to read the tide table aloud, and your movements are under scrutiny too."
        ),
        player_alibi=(
            "You spent the entire blackout in the music room with Thomas Wells. You read the tide table "
            "while he worked the cylinder recorder and read back every line. Your chair faced the music stand."
        ),
        start_room_id="gallery",
        rooms=(
            Room(id="gallery", name="Exhibition Gallery",
                 description="A lantern hangs over the display. A velvet screen divides it from the serving hatch."),
            Room(id="library", name="Library",
                 description="The exhibition’s shipping papers share a table with old accession records."),
            Room(id="security", name="Security Office",
                 description="Paper timing drums track the lantern and the old exhibition cabinet."),
            Room(id="study", name="Private Study",
                 description="A dial safe sits below the merchant’s book."),
            Room(id="music", name="Music Room",
                 description="A cylinder recorder sits between two chairs. A serving mirror faces the far wall."),
        ),
        characters=(
            Character(id="curator", name="Edward Crane", role="Curator",
                      introduction="He catalogued the dial and arranged the lantern recital."),
            Character(id="collector", name="Evelyn Ashford", role="Collector",
                      introduction="She tried to buy the dial before the loan was announced."),
            Character(id="butler", name="Thomas Wells", role="Butler",
                      introduction="He knows the house and prepared its rooms for the recital."),
            Character(id="investor", name="Julian Mercer", role="Investor",
                      introduction="His firm paid for tonight’s exhibition and secured the display cabinet."),
        ),
        methods=(
            Choice(id="early_switch", label="Substituted a replica before the exhibition opened"),
            Choice(id="lift_glass", label="Lifted the display glass during the blackout"),
            Choice(id="tray_exchange", label="Exchanged the dial through the service tray"),
        ),
        motives=(
            Choice(id="private_sale", label="Complete a private sale of the original"),
            Choice(id="delay_audit", label="Delay a collateral inspection"),
            Choice(id="block_return", label="Prevent the dial’s return to the lending trust"),
        ),
        ledger=(
            event("loan_agreement", 1180, 1180, "library", (),
                  "The return deed is already executed. Physical loss triggers recovery and cannot stop transfer."),
            event("stage_order", 1190, 1190, "library", ("collector",),
                  "Ashford paid for a hollow theatre replica for her unauthorized miniature performance."),
            event("rider_delivery", 1200, 1200, "study", ("curator", "investor"),
                  "Crane witnessed Mercer sign the exhibition counterfoil for the already funded C17 draw. Mercer asked what a missing dial would do to morning authentication."),
            event("sale_catalog", 1205, 1205, "study", ("collector",),
                  "Lot H is Ashford’s hollow replica. She was considering an offer for it after the performance."),
            event("cue_rehearsal", 1240, 1240, "gallery", ("curator", "butler"),
                  "The hood must be held shut manually for the whole reading. The tray release is inside the service recess."),
            event("wage_envelope", 1247, 1247, "music", ("butler", "player", "investor"),
                  "Wells privately passed the player a sealed envelope to witness a wage complaint."),
            event("original_display", 1266, 1266, "gallery", ("curator",),
                  "Crane photographed the original in place. The original rim has a split maker’s punch."),
            event("box_sealed", 1267, 1267, "gallery", ("curator",),
                  "Crane bridged the glass seam with a wax seal and applied no seal to the service tray."),
            event("duet_reading", 1272, 1273, "music", ("butler", "player"),
                  "The player and Wells read alternating lines at the cylinder, across the house from the service recess."),
            event("behind_screen", 1272, 1273, "gallery", ("collector",),
                  "Ashford adjusted the screws of the hollow replica behind the gallery screen. Wells could see her continuously in the serving mirror from the music room."),
            event("hold_hood", 1272, 1273, "gallery", ("curator", "collector"),
                  "Crane held the spring-loaded hood shut throughout the cue. Ashford saw his face under the hood’s inspection lamp from behind the screen."),
            event("exchange", 1272, 1273, "gallery", ("investor",),
                  "Mercer walked into the recess, rotated the tray, pocketed the original and installed a weighted copy. He wanted a delay before the serial check exposed his false pledge."),
            event("copy_discovered", 1274, 1274, "gallery", ("curator",),
                  "Crane found the smooth-rimmed copy. The glass seal was intact. The copy and Ashford’s hollow prop are different objects."),
        ),
        crime=Crime(
            theory=Theory(suspect_id="investor", method_id="tray_exchange", motive_id="delay_audit"),
            event_id="exchange",
            reconstruction=(
                "At 9:12 Julian Mercer used the service recess to turn the display tray. He pocketed the "
                "original, set a weighted copy in its place, and left the wax across the glass intact. "
                "Wells and you were on the cylinder. Wells’s view through the serving mirror places "
                "Ashford behind the screen, hiding her hollow theatre prop. From there, Ashford could "
                "see Crane holding the spring hood shut throughout the cue. Crane had privately witnessed "
                "Mercer sign C17, the funded pledge that treated the loaned dial as Mercer’s property. "
                "The theft bought him time before the lender could check the serial on the back."
            ),
        ),
        evidence=(
            clue("display_case", "gallery", "Display cabinet",
                 "The dial has a smooth rim and feels solid. A wax bridge still spans the join between the "
                 "glass and its frame. The recessed service tray runs beneath that seam.",
                 "box_sealed", "copy_discovered"),
            clue("opening_plate", "gallery", "Opening photograph",
                 "The 9:06 plate shows the dial through the cabinet glass. A split maker’s punch interrupts "
                 "the rim just beside the noon mark.", "original_display"),
            clue("cue_sheet", "gallery", "Lantern cue sheet",
                 "From first bell to last bell (9:12–9:13), someone must hold the spring-loaded hood shut "
                 "with both hands on the gallery floor. Letting go interrupts the blackout. Recorder playback "
                 "follows the lighting cues in this order: white, slate, amber.", "cue_rehearsal", "hold_hood"),
            clue("shutter_trace", "gallery", "Lantern drum slip",
                 "The hood stayed shut for the entire recital. The drum is tripped by the spring at each "
                 "release. The return test below the trace says the hood flies open unless held from the gallery floor.",
                 "hold_hood"),
            clue("replica_invoice", "library", "Theatre invoice",
                 "E. Ashford bought a hollow brass dial for a miniature stage. Collection before tonight’s "
                 "recital. Detachable rim, hollow back, prop screw marked Lot H.", "stage_order"),
            clue("packing_insert", "library", "Empty shipping insert",
                 "The inner mould marked Lot H takes only a hollow shell. Two loose screws remain in the "
                 "fold. ‘E. Ashford: do keep this out of the patron’s photographs.’", "stage_order"),
            clue("accession_card", "library", "Mount inventory",
                 "Storage tally for the three materials listed on the safe’s index.", "cue_rehearsal",
                 marks={"foam": 4, "glass": 7, "brass": 2}),
            clue("return_notice", "library", "Executed return deed",
                 "Title passes to the coastal trust at midnight under the signed deed. The loss of the "
                 "instrument triggers recovery under the same deed. Renegotiation requires both parties.",
                 "loan_agreement"),
            clue("passage_plan", "security", "Passage and sightline plan",
                 "The service recess has one entrance from the west passage. It takes most of the recital "
                 "to travel between the music room and that entrance. The serving mirror looks from the "
                 "recorder chair through the hatch to the floor behind the gallery screen.", "cue_rehearsal"),
            clue("logger_plate", "security", "Recorder legend",
                 "Set the three playback wheels to the cue colours in recital order.", "cue_rehearsal",
                 marks={"slate": 8, "amber": 3, "white": 6}),
            clue("tray_log", "security", "Playback compartment",
                 "The 9:12–9:13 strip has one complete out-and-back turn of the display tray. The strip keys "
                 "the turn to the recessed handle. The glass-lift switch stayed closed throughout.",
                 "exchange", "box_sealed", puzzle="recorder", title="Display tray timing strip"),
            clue("safe_plate", "study", "Safe index",
                 "Set the three wheels from the mount inventory, in this order: brass, glass, foam.",
                 "rider_delivery"),
            clue("underwriting_rider", "study", "Safe papers",
                 "C17 drew funds this afternoon against the original Meridian Dial, declared as the signer’s "
                 "property. Tomorrow at 9 a.m. the lender checks the serial on the reverse. If the "
                 "original cannot be produced, inspection is adjourned and the draw stands until review. "
                 "The signer’s name is on a separate exhibition counterfoil.", "rider_delivery",
                 puzzle="study_safe", title="C17 underwriting rider"),
            clue("market_book", "study", "Merchant’s book",
                 "Tomorrow’s private viewing is for Lot H, a hollow brass stage dial. The buyer has "
                 "asked to see its prop screw before paying.", "sale_catalog"),
            clue("duet_cylinder", "music", "Recital cylinder",
                 "A continuous recording between the two bells. You recognize your voice alternating "
                 "lines with Wells. Just before the first bell he asks whether the envelope he left you is sealed.",
                 "duet_reading", "wage_envelope"),
        ),
        puzzles=(
            Puzzle(id="study_safe", requires=("accession_card", "safe_plate"),
                   digits=(("accession_card", "brass"), ("accession_card", "glass"), ("accession_card", "foam")),
                   hint="The safe index gives an order. Use the mount inventory in the library for the numbers."),
            Puzzle(id="recorder", requires=("cue_sheet", "logger_plate"),
                   digits=(("logger_plate", "white"), ("logger_plate", "slate"), ("logger_plate", "amber")),
                   hint="Read the lantern cue sheet in the gallery from first cue to last, then translate the colours here."),
        ),
        knowledge=(
            Knowledge(
                suspect_id="curator", objective="Protect the museum’s reputation. Separate what you personally saw from speculation.",
                concern="Crane left his security post to operate a recital hood he had failed to repair.",
                relationships={"collector": "She knows you sometimes trade conservation work for recital help.",
                               "investor": "Mercer paid for the exhibition. You resent his access to the loan records."},
                phrases=(Phrase(id="pause", text="Let me be precise."),
                         Phrase(id="deflect", text="I would prefer to speak to something I can verify.")),
                claims=(
                    Claim(id="curator_alibi", topic="alibi", kind="cover_story",
                          text="I was in the study checking papers through the recital. I told the staff I’d be at the desk.",
                          ledger_ids=("hold_hood",)),
                    Claim(id="curator_c17", topic="rider", kind="observation",
                          text="I witnessed Mercer sign the counterfoil marked C17. He asked whether inspection would "
                               "be adjourned if the dial went missing. I thought he was asking about insurance.",
                          ledger_ids=("rider_delivery",), gates=(Gate(present=("underwriting_rider",)),)),
                    Claim(id="curator_post", topic="alibi", kind="admission",
                          text="Yes, I left the study and held the hood. I was meant to repair that spring before the show. "
                               "I didn’t want the patron to know I’d manned it myself.",
                          ledger_ids=("hold_hood",), gates=(Gate(present=("collector_rope",)),),
                          supersedes=("curator_alibi",)),
                ),
            ),
            Knowledge(
                suspect_id="collector", objective="Keep the patron from hearing about the private stage performance unless evidence makes denial untenable.",
                concern="Ashford feared the patron would bar her from future loans for mocking the recital with a miniature performance.",
                relationships={"curator": "Crane has caught you bending exhibition rules before. You still trust his eye for restoration.",
                               "investor": "Mercer treated your purchase offer as an insult."},
                phrases=(Phrase(id="pause", text="Well, you’ve done your reading."),
                         Phrase(id="deflect", text="I’m afraid I can’t give you the answer you’re after.")),
                claims=(
                    Claim(id="collector_alibi", topic="alibi", kind="cover_story",
                          text="I had a seat in the front row. Ask anyone who wasn’t busy watching the lantern.",
                          ledger_ids=("behind_screen",)),
                    Claim(id="collector_prop", topic="replica", kind="admission",
                          text="Lot H was mine. It was a hollow stage prop with a removable screw. During the recital "
                               "I was behind the screen putting its rim back on. The last thing I wanted was a photograph.",
                          ledger_ids=("stage_order", "behind_screen"),
                          gates=(Gate(present=("replica_invoice",)), Gate(present=("packing_insert",))),
                          supersedes=("collector_alibi",)),
                    Claim(id="collector_rope", topic="hood", kind="observation",
                          text="From behind the screen I could see the small inspection lamp inside the hood. Crane’s "
                               "face was in it from bell to bell. Both his hands were on the hood handles. "
                               "He couldn’t have slipped away between bells.",
                          ledger_ids=("hold_hood",),
                          gates=(Gate(present=("cue_sheet",), recorded=("collector_prop",)),
                                 Gate(present=("shutter_trace",), recorded=("collector_prop",)))),
                ),
            ),
            Knowledge(
                suspect_id="butler", objective="Protect the privacy of the wage petition while accounting for what you could see from your station.",
                concern="Wells asked the player to witness a wage petition after staff pay went missing.",
                relationships={"curator": "Crane has defended the staff before. You would still contradict him if pressed.",
                               "collector": "You left a clear path behind the screen when she asked for one.",
                               "player": "You trusted this guest to witness the petition."},
                phrases=(Phrase(id="pause", text="If you’re putting that on the record, please get it right."),
                         Phrase(id="deflect", text="I can only answer for what I saw.")),
                claims=(
                    Claim(id="butler_alibi", topic="alibi", kind="observation",
                          text="I worked the cylinder with you through both bells. You had your back to the serving hatch. "
                               "I was looking straight at it.", ledger_ids=("duet_reading",)),
                    Claim(id="butler_envelope", topic="envelope", kind="admission",
                          text="The envelope held a wage petition. I asked you to witness the seal. I kept it quiet "
                               "because the other staff had signed it.", ledger_ids=("wage_envelope",),
                          gates=(Gate(present=("duet_cylinder",)),)),
                    Claim(id="butler_mirror", topic="mirror", kind="observation",
                          text="The serving mirror showed Ashford behind the velvet screen the whole time you read. "
                               "I watched her turn the tiny screws on a hollow dial through the reading. "
                               "She was still there at the second bell.", ledger_ids=("behind_screen", "duet_reading"),
                          gates=(Gate(present=("passage_plan", "collector_prop")),)),
                ),
            ),
            Knowledge(
                suspect_id="investor", objective="Defend your account and steer the discussion toward the loan documents or other guests’ interests.",
                concern="Mercer’s firm would have to repay a draw it could not cover if the collateral pledge failed.",
                relationships={"curator": "He attended a signing as a favour, then refused to confirm title.",
                               "collector": "You think her interest in replica dealers gives you cover.",
                               "player": "You saw the guest take a sealed envelope before the recital."},
                phrases=(Phrase(id="pause", text="You can understand how that might look."),
                         Phrase(id="deflect", text="I’m afraid I can’t oblige you on that point.")),
                claims=(
                    Claim(id="investor_alibi", topic="alibi", kind="cover_story",
                          text="I stayed at the end of the west passage. I didn’t touch the display. In the dark I "
                               "couldn’t see if anyone passed me.", ledger_ids=("exchange",)),
                    Claim(id="investor_envelope", topic="envelope", kind="observation",
                          text="Wells handed you a sealed envelope before the bell. You put it away as soon as I approached.",
                          ledger_ids=("wage_envelope",)),
                    Claim(id="investor_market", topic="sale", kind="belief",
                          text="I’d want to know what Ashford planned to show that buyer. She’s been asking about the dial all week."),
                ),
            ),
        ),
        rules=(
            Rule(requires=("opening_plate", "display_case"), methods=("lift_glass", "tray_exchange")),
            Rule(requires=("display_case", "tray_log"), methods=("early_switch", "tray_exchange")),
            Rule(requires=("duet_cylinder", "passage_plan"), suspects=("curator", "collector", "investor")),
            Rule(requires=("passage_plan", "butler_mirror"), suspects=("curator", "butler", "investor")),
            Rule(requires=("cue_sheet", "collector_rope"), suspects=("collector", "butler", "investor")),
            Rule(requires=("shutter_trace", "collector_rope"), suspects=("collector", "butler", "investor")),
            Rule(requires=("return_notice",), motives=("private_sale", "delay_audit")),
            Rule(requires=("underwriting_rider", "curator_c17", "market_book", "replica_invoice"),
                 motives=("delay_audit", "block_return")),
            Rule(requires=("underwriting_rider", "curator_c17", "market_book", "packing_insert"),
                 motives=("delay_audit", "block_return")),
        ),
        proof=(
            ProofGroup(alternatives=(("opening_plate", "display_case", "tray_log"),)),
            ProofGroup(alternatives=(("duet_cylinder", "passage_plan", "butler_mirror"),)),
            ProofGroup(alternatives=(("cue_sheet", "collector_rope"), ("shutter_trace", "collector_rope"))),
            ProofGroup(alternatives=(
                ("return_notice", "underwriting_rider", "curator_c17", "market_book", "replica_invoice"),
                ("return_notice", "underwriting_rider", "curator_c17", "market_book", "packing_insert"),
            )),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(
                EventOption(id="envelope_doubt", actor_id="investor", target_id="player",
                            claim="You pocketed something Wells passed you before the bell. Who can place you during the blackout?",
                            requires=("opening_plate",), counterproof=(("duet_cylinder",), ("butler_alibi",)),
                            allows_personal_alibi=True),
            )),
            Checkpoint(at=8, options=(
                EventOption(id="replica_doubt", actor_id="curator", target_id="collector",
                            claim="Ashford ordered a copy and kept it out of sight. I’d like her to answer for that.",
                            requires=("replica_invoice",),
                            counterproof=(("display_case", "collector_prop", "replica_invoice"),)),
                EventOption(id="passage_doubt", actor_id="collector", target_id="investor",
                            claim="Mercer puts himself in the west passage. That is awfully close to the service recess.",
                            requires=("investor_alibi", "passage_plan")),
            )),
        ),
    )
