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
    return LedgerEvent(id=id, minute=start, end_minute=end, room_id=room, actors=actors, fact=fact)


def reference_case() -> CaseDefinition:
    return CaseDefinition(
        id="meridian_at_blackwood",  # Stable reference slot used by the offline generation evaluator.
        title="The Bell for West Street",
        briefing=(
            "The bell you rang on your last day at West Street School has been stolen from Blackwood Manor. "
            "You came tonight to take it home. The families trying to reopen the school asked you to sign "
            "for it, and your signature is already on the handover. There’s a copy under the glass now. "
            "Before the constable arrives, find out who took the bell you promised to bring back."
        ),
        player_alibi=(
            "You spent the entire blackout in the music room with Thomas Wells. You took turns reading "
            "the names of former pupils into the recorder. He read the very first name and you read the last."
        ),
        start_room_id="gallery",
        rooms=(
            Room(id="gallery", name="Exhibition Gallery",
                 description="Somebody has left flowers by the glass. A velvet screen hides the lantern shutter."),
            Room(id="library", name="Library",
                 description="The packing table is still covered in parcels for the guests."),
            Room(id="security", name="Security Office",
                 description="A narrow desk sits beneath a plan of the old house."),
            Room(id="study", name="Private Study",
                 description="A banker’s lamp lights an order book. The safe is set into the wall."),
            Room(id="music", name="Music Room",
                 description="The list of names is still on your chair. The recorder sits between the two seats."),
        ),
        characters=(
            Character(id="curator", name="Edward Crane", role="Curator",
                      introduction="He put the exhibition together. He used to let you into the gallery before opening."),
            Character(id="collector", name="Evelyn Ashford", role="Collector",
                      introduction="She lent pieces from her collection for the show. Her daughter Nell went to West Street too."),
            Character(id="butler", name="Thomas Wells", role="Butler",
                      introduction="He takes care of the house. He offered to record the names with you tonight."),
            Character(id="investor", name="Julian Mercer", role="Investor",
                      introduction="His family lent the bell. He’s due to sign the sale of the old school building tomorrow."),
        ),
        methods=(
            Choice(id="early_switch", label="Put a copy in the cabinet before the photograph"),
            Choice(id="lift_glass", label="Lifted the glass and switched the bells"),
            Choice(id="tray_exchange", label="Switched the bells on the cabinet’s serving tray"),
        ),
        motives=(
            Choice(id="private_sale", label="Sell the bell to the hotel"),
            Choice(id="hide_receipt", label="Protect the school sale"),
            Choice(id="insurance", label="Collect insurance on the missing bell"),
        ),
        ledger=(
            event("cover_begins", 1130, 1130, "library", (),
                  "The transit policy covers loss only after the carrier collects the bell tomorrow."),
            event("hotel_offer", 1140, 1140, "study", ("curator",),
                  "The hotel offered to buy the original bell for its lobby, then withdrew by telephone "
                  "because they had found a bell in York."),
            event("ashford_order", 1190, 1190, "library", ("collector",),
                  "Ashford collected a small copy for Nell to take when she moves to her father's. "
                  "She left the bill and outer packaging on the library table."),
            event("letter_delivered", 1200, 1200, "study", ("curator", "investor"),
                  "The school secretary wrote to Crane that the parents' signed purchase receipt was hidden "
                  "under the felt on the original bell's wooden base. Crane had shown Mercer the letter three days earlier. "
                  "Mercer said the buyers would walk away if they saw the receipt, and his men were owed a week's wages. "
                  "Crane put the letter in the study safe."),
            event("light_rehearsal", 1240, 1240, "gallery", ("curator", "butler"),
                  "The spring opens the shutter when released. Crane promised Wells he would fix it. "
                  "The recorder keeps a strip of every cabinet movement and shutter release."),
            event("petition_envelope", 1247, 1247, "music", ("butler", "player", "investor"),
                  "Mercer saw Wells pass the player a sealed petition from West Street families opposing the sale. "
                  "Wells asked the player to take it home without opening it."),
            event("original_display", 1266, 1266, "gallery", ("curator",),
                  "Crane photographed the original bell. It has a dent in its lip from a fall in the school yard."),
            event("box_sealed", 1267, 1267, "gallery", ("curator",),
                  "Crane sealed the seam of the display glass with wax. The serving tray could still be turned "
                  "with the handle behind the cabinet."),
            event("names_read", 1272, 1273, "music", ("butler", "player"),
                  "The player and Wells read alternate names at the recorder from the first bell to the second. "
                  "Wells sat facing the serving mirror, which showed the floor behind the gallery screen."),
            event("nell_gift", 1272, 1273, "gallery", ("collector",),
                  "Ashford wrapped Nell's palm-sized gift behind the screen. Wells saw her there from bell to bell."),
            event("hold_shutter", 1272, 1273, "gallery", ("curator", "collector"),
                  "Crane held both shutter handles for the full reading. Ashford saw him from behind the screen. "
                  "Crane had taken over so Wells would not be blamed for the broken latch."),
            event("exchange", 1272, 1273, "gallery", ("investor",),
                  "Mercer turned the tray from behind the cabinet and exchanged the bell for a full-size copy "
                  "he had asked the mill's metalworker to make. "
                  "He hid the original with its base in the coal cupboard before anyone saw the copy. "
                  "He meant to keep the receipt away from the buyers until they signed."),
            event("copy_discovered", 1274, 1274, "gallery", ("curator",),
                  "Crane found an undented full-size bell on an intact wax-sealed display."),
            event("bell_recovered", 1310, 1310, "gallery", (),
                  "The constable recovered the bell and its base, and the receipt stopped the sale."),
        ),
        crime=Crime(
            theory=Theory(suspect_id="investor", method_id="tray_exchange", motive_id="hide_receipt"),
            event_id="exchange",
            reconstruction=(
                "At 9:12 Julian Mercer turned the cabinet tray from the passage and lifted out the bell and its base. "
                "He’d had a full-size copy made at the mill. It kept the theft quiet long enough for him to hide the "
                "original in the coal cupboard. Under "
                "its felt was the signed receipt proving the West Street families had already bought the school. "
                "Crane had shown Mercer the letter. Mercer needed the morning sale to make payroll and meant to keep "
                "the receipt out of the buyers’ hands until they signed. While you and Wells read, Wells saw Ashford "
                "wrapping Nell’s gift. From behind the screen, Ashford could see Crane holding the broken shutter shut. "
                "The constable brought the bell back and the buyers called off the sale. On the first morning "
                "back at West Street, the children asked you to ring it."
            ),
        ),
        evidence=(
            clue("display_case", "gallery", "Display cabinet",
                 "The bell under the glass has a smooth lip. The wax seal across the glass is whole.",
                 "box_sealed", "copy_discovered"),
            clue("opening_plate", "gallery", "Opening photograph",
                 "At 9:06 the bell was already under the glass. You can see the dent from the day a pupil "
                 "dropped it in the school yard.", "original_display"),
            clue("cue_sheet", "gallery", "Lantern cue sheet",
                 "Names read in darkness from the first bell at 9:12 to the second at 9:13. "
                 "Recorder colours in order are white, slate, amber.", "light_rehearsal", "names_read"),
            clue("shutter_trace", "gallery", "Lantern drum slip",
                 "The shutter stayed shut between the two bells. A note in pencil says, ‘Latch still broken. "
                 "Keep both handles down or it springs open.’", "light_rehearsal", "hold_shutter"),
            clue("replica_invoice", "library", "Metalworker’s invoice",
                 "Paid in cash by E. Ashford for a copy of the West Street bell. ‘Please deliver to the side door.’",
                 "ashford_order"),
            clue("packing_insert", "library", "Parcel insert",
                 "The wrapper is addressed to E. Ashford. The metalworker left a note inside. "
                 "‘Here’s your copy of the West Street bell. Take care with the paint.’", "ashford_order"),
            clue("accession_card", "library", "Packing inventory card",
                 "The packing table’s numbered bins for felt, glass and brass.", "box_sealed",
                 marks={"felt": 4, "glass": 7, "brass": 2}),
            clue("return_notice", "library", "Insurance notice",
                 "Mercer’s insurance starts at seven tomorrow morning, when the carrier collects the bell. "
                 "The policy only covers the trip.", "cover_begins"),
            clue("passage_plan", "security", "Passage and sightline plan",
                 "The tray handle is in the passage behind the cabinet, a full minute from the recorder chair. "
                 "The mirror by the recorder shows the floor behind the velvet screen.", "light_rehearsal"),
            clue("logger_plate", "security", "Recorder legend",
                 "Use the lantern colours in show order to open the playback drawer.", "light_rehearsal",
                 marks={"slate": 8, "amber": 3, "white": 6}),
            clue("tray_log", "security", "Playback compartment",
                 "The cabinet tray turned out into the passage and back at 9:12. Nothing else moved on the cabinet "
                 "between the photograph and the second bell.", "exchange", "box_sealed", puzzle="recorder",
                 title="Cabinet movement strip"),
            clue("safe_plate", "study", "Safe index",
                 "Use the packing bin numbers from the library. Read them in this order, brass, glass, felt.",
                 "letter_delivered"),
            clue("teacher_letter", "study", "Safe papers",
                 "‘The parents paid for West Street School. I hid their signed receipt under the felt on the bell’s "
                 "base. If the sale goes ahead, lift the felt before anyone signs. Please. — Mrs Vale, School Secretary’",
                 "letter_delivered", puzzle="study_safe", title="Mrs Vale’s letter"),
            clue("market_book", "study", "Merchant’s book",
                 "The Imperial Hotel offered fifty pounds for the old school bell. A note beside the offer says, "
                 "‘Crane took their call at seven.’", "hotel_offer"),
            clue("duet_cylinder", "music", "Recital cylinder",
                 "Before the first bell, Wells whispers, ‘Keep that envelope sealed for me.’ Then your voices "
                 "alternate without a break until the second bell.", "names_read", "petition_envelope"),
        ),
        puzzles=(
            Puzzle(id="study_safe", requires=("accession_card", "safe_plate"),
                   digits=(("accession_card", "brass"), ("accession_card", "glass"), ("accession_card", "felt")),
                   hint="Follow the order on the safe index. The packing inventory in the library has the numbers."),
            Puzzle(id="recorder", requires=("cue_sheet", "logger_plate"),
                   digits=(("logger_plate", "white"), ("logger_plate", "slate"), ("logger_plate", "amber")),
                   hint="The gallery cue sheet puts the colours in order. The recorder legend gives their numbers."),
        ),
        knowledge=(
            Knowledge(
                suspect_id="curator", objective="Be exact about the exhibits. Own up when the evidence speaks for itself.",
                concern="Crane left his post to hold the broken shutter shut and fears Mercer will sack him.",
                relationships={"collector": "She trusts you to look after the pieces she lends.",
                               "investor": "You rely on his family to keep the exhibition open.",
                               "butler": "Wells takes the blame for too much in this house."},
                phrases=(Phrase(id="pause", text="All right. Put it down as I say it."),
                         Phrase(id="deflect", text="I’d need something firmer before I answered that.")),
                claims=(
                    Claim(id="curator_alibi", topic="alibi", kind="cover_story",
                          text="I was in the study through the reading. I’d told Mercer I’d stay with his papers.",
                          ledger_ids=("hold_shutter",)),
                    Claim(id="curator_letter", topic="letter", kind="observation",
                          text="I showed Mercer that letter three days ago. He said the buyers would walk "
                               "away if they saw the receipt. Then he said his men were owed a week’s wages.",
                          ledger_ids=("letter_delivered",), gates=(Gate(present=("teacher_letter",)),)),
                    Claim(id="curator_offer", topic="sale", kind="observation",
                          text="The hotel called to withdraw its offer. They’d found another bell in York. "
                               "I took the call myself.", ledger_ids=("hotel_offer",),
                          gates=(Gate(present=("market_book",)),)),
                    Claim(id="curator_post", topic="alibi", kind="admission",
                          text="I left the study to hold the shutter. I’d promised Wells I’d fix the latch. "
                               "If the lights came up in the middle of the names, he’d have got the blame again.",
                          ledger_ids=("hold_shutter",), gates=(Gate(present=("collector_lantern",)),),
                          supersedes=("curator_alibi",)),
                ),
            ),
            Knowledge(
                suspect_id="collector", objective="Keep family business private. Answer plainly when asked about what you saw.",
                concern="Nell is moving to her father's. Ashford wanted to give her a keepsake in private, without questions about the separation.",
                relationships={"curator": "You trust him with your collection. He’s rather hard on himself.",
                               "butler": "He is good at giving people a little privacy.",
                               "investor": "You’ve argued with him about closing the school."},
                phrases=(Phrase(id="pause", text="I was hoping to do this quietly."),
                         Phrase(id="deflect", text="What exactly do you want me to answer?")),
                claims=(
                    Claim(id="collector_alibi", topic="alibi", kind="cover_story",
                          text="I was in the front row through the reading. I had a seat on the aisle.",
                          ledger_ids=("nell_gift",)),
                    Claim(id="collector_prop", topic="replica", kind="admission",
                          text="I had a bell made for Nell, small enough to fit in her palm. She’s moving to her "
                               "father’s and wanted something from school to take with her. I wrapped it behind "
                               "the screen by the lantern. I didn’t want the whole room asking why she was leaving.",
                          ledger_ids=("ashford_order", "nell_gift"),
                          gates=(Gate(present=("replica_invoice",)), Gate(present=("packing_insert",))),
                          supersedes=("collector_alibi",)),
                    Claim(id="collector_lantern", topic="hood", kind="observation",
                          text="I could see Crane from behind the screen. The little lamp lit his face. "
                               "He had both hands on the shutter from the first bell to the second.",
                          ledger_ids=("hold_shutter", "nell_gift"),
                          gates=(Gate(present=("shutter_trace",), recorded=("collector_prop",)),)),
                ),
            ),
            Knowledge(
                suspect_id="butler", objective="Protect the guests’ confidence. Say what you saw from your own chair.",
                concern="Wells helped the West Street families circulate a petition and fears becoming the reason it is dismissed.",
                relationships={"curator": "He’ll lend a hand when a job needs doing.",
                               "collector": "You’ve known her and Nell since Nell was small.",
                               "player": "You expected this guest to remember the names the others had forgotten."},
                phrases=(Phrase(id="pause", text="If we’re putting it on the record."),
                         Phrase(id="deflect", text="I can answer for what I saw from my chair.")),
                claims=(
                    Claim(id="butler_alibi", topic="alibi", kind="observation",
                          text="You and I read every name between those bells. Your chair faced the list. "
                               "Mine faced the mirror.", ledger_ids=("names_read",)),
                    Claim(id="butler_envelope", topic="envelope", kind="admission",
                          text="It was a petition to keep West Street open. Some of the names are staff here. "
                               "I’d promised to keep them out of Mr Mercer’s hands.", ledger_ids=("petition_envelope",),
                          gates=(Gate(present=("duet_cylinder",)),)),
                    Claim(id="butler_mirror", topic="mirror", kind="observation",
                          text="I saw Mrs Ashford in the mirror. She was folding paper around a little bell the whole time "
                               "we read. At the second bell she pulled the ribbon tight with her teeth.",
                          ledger_ids=("nell_gift", "names_read"),
                          gates=(Gate(present=("passage_plan", "collector_prop")),)),
                ),
            ),
            Knowledge(
                suspect_id="investor", objective="Stay courteous and keep the discussion on what the others can account for.",
                concern="Mercer needs tomorrow's school sale to cover the mill payroll.",
                relationships={"curator": "You’ve left the exhibition in his hands for years.",
                               "collector": "You and Ashford have different ideas about what the town can afford.",
                               "player": "You know West Street trusts this guest to speak for them."},
                phrases=(Phrase(id="pause", text="I hope you’ll put the same question to everyone."),
                         Phrase(id="deflect", text="What bearing would that have on the missing bell?")),
                claims=(
                    Claim(id="investor_alibi", topic="alibi", kind="cover_story",
                          text="I was at the far end of the passage. I stayed put when the lights went down. "
                               "Anybody could have gone past me in there.", ledger_ids=("exchange",)),
                    Claim(id="investor_envelope", topic="envelope", kind="observation",
                          text="Before the reading, Wells handed you an envelope. You put it away when I came over.",
                          ledger_ids=("petition_envelope",)),
                    Claim(id="investor_market", topic="sale", kind="belief",
                          text="The hotel had its eye on that bell. Fifty pounds would tempt somebody who needed it."),
                ),
            ),
        ),
        rules=(
            Rule(requires=("opening_plate", "display_case"), methods=("lift_glass", "tray_exchange")),
            Rule(requires=("display_case", "tray_log"), methods=("early_switch", "tray_exchange")),
            Rule(requires=("duet_cylinder", "passage_plan"), suspects=("curator", "collector", "investor")),
            Rule(requires=("passage_plan", "butler_mirror"), suspects=("curator", "butler", "investor")),
            Rule(requires=("shutter_trace", "collector_lantern"), suspects=("collector", "butler", "investor")),
            Rule(requires=("return_notice",), motives=("private_sale", "hide_receipt")),
            Rule(requires=("teacher_letter", "curator_letter", "market_book", "curator_offer"),
                 motives=("hide_receipt", "insurance")),
        ),
        proof=(
            ProofGroup(alternatives=(("opening_plate", "display_case", "tray_log"),)),
            ProofGroup(alternatives=(("duet_cylinder", "passage_plan", "butler_mirror"),)),
            ProofGroup(alternatives=(("shutter_trace", "collector_lantern"),)),
            ProofGroup(alternatives=(("return_notice", "teacher_letter", "curator_letter", "market_book", "curator_offer"),)),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(
                EventOption(id="envelope_doubt", actor_id="investor", target_id="player",
                            claim="You took something from Wells before the lights went down. You’d already signed "
                                  "for the bell. Can anyone say where you were when it went missing?",
                            requires=("opening_plate",), counterproof=(("duet_cylinder",), ("butler_alibi",)),
                            allows_personal_alibi=True),
            )),
            Checkpoint(at=8, options=(
                EventOption(id="replica_doubt", actor_id="curator", target_id="collector",
                            claim="Evelyn, you ordered a copy of that bell. I’d like to know where it is now.",
                            requires=("replica_invoice",),
                            counterproof=(("display_case", "collector_prop", "replica_invoice"),)),
                EventOption(id="passage_doubt", actor_id="collector", target_id="investor",
                            claim="Julian says he was in the passage. That puts him near the tray handle.",
                            requires=("investor_alibi", "passage_plan")),
            )),
        ),
    )
