"""A stolen seal, a diverted dispatch, and the meaning of a family crest."""

from alibi.v2.contracts import Checkpoint, Claim, Crime, EventOption, Gate, Rule, Theory
from alibi_agents.v2_generation_templates import Ledger, Story, profile, proof


def greyhaven_seal(log: Ledger) -> Story:
    start, end = log.clock(), log.clock(2)
    removal = log.event("rail_diversion", "security", 0, 2, ("collector",),
                        "Ashford used the broad peg to switch the outgoing seal basket to the east hold. "
                        "She planned to retrieve the affidavit before it could be read.")
    call = log.event("condition_call", "library", 0, 2, ("player", "curator"),
                     "Crane and the player read the seal condition checklist over the fixed telephone.")
    keys = log.event("peg_fitting", "security", -5, -5, ("butler", "investor", "collector"),
                     "Wells fitted Mercer with red and Mercer fitted Wells with ivory under the two-person rule. "
                     "Ashford took blue. The pegs remained captive in closed cuffs until the end bell.")
    delivery = log.event("coat_request", "study", -25, -25, ("butler",),
                         "Wells requested a private side gate delivery for his sister’s coat.")
    debt = log.event("cash_note", "study", -12, -12, ("investor",),
                     "Mercer put an overdue promissory note in a red document bag.")
    request = log.event("affidavit_request", "gallery", -21, -21, ("collector", "butler"),
                        "Ashford asked Wells to burn the original Ashford affidavit. Wells refused.")
    intake = log.event("seal_intake", "gallery", -2, -2, ("curator",),
                       "Crane read the chipped eagle on the authentic seal and closed the dispatch basket.")
    log.record("dispatch_card", "gallery", "Intake card",
               f"At {log.clock(-2)}, Crane checked the chip across the eagle on the original Greyhaven Seal. "
               "The seal went into a one-use dispatch basket. Nobody opened the basket before the run.", intake, at=-2)
    log.record("return_basket", "gallery", "Basket at the receiving table",
               "An empty basket with the same destination card. Its one-use clasp is unbroken and its chain is iron. "
               "The condition slip called for a copper chain. The original basket must still be closed elsewhere.")
    log.record("route_plate", "security", "Dispatch bench access plate",
               "The bench admitted exactly three cuffed users for this run. A worn line on the diagram shows "
               "the track to the east hold. Only the blue broad peg can shift that track. Red and ivory won’t fit.", keys)
    log.record("cuff_test", "security", "Cuff return sheet",
               f"Red, ivory and blue were fitted before {start} and returned with their cuffs intact after {end}. "
               "Each peg is riveted to its cuff. The fitting slips record colours only. The bell releases the cuffs.", keys)
    log.record("call_cylinder", "library", "Telephone cylinder",
               f"The fixed library telephone recorded you and Crane alternating condition codes throughout "
               f"{start}–{end}. If either reader stopped, the operator had to restart the checklist.", call)
    log.record("coat_tag", "study", "Gate delivery tag",
               "T. Wells requested the side gate for a basket with a lavender coat. "
               "His note asks that it be delivered without the household inventory clerk.", delivery, at=-25)
    log.record("coat_label", "gallery", "Lavender lining at the hat stand",
               "A coat from the staff wardrobe is torn and labelled for mending, not export. The attached "
               "work ticket is in Wells’s sister’s name. The tag number matches the private gate request.", delivery)
    log.record("red_receipt", "study", "Red dispatch receipt",
               "J. Mercer booked a red document bag for the cashier. It is marked as a personal enclosure, "
               "with a single sheet and no declared metal fittings.", debt, at=-12)
    log.record("cancelled_note", "library", "Cashier’s cancellation counterfoil",
               "The cashier wrote ‘overdue note received, paid in full’. The red bag reference matches Mercer’s receipt.",
               debt)
    log.record("reissue_notice", "library", "Trustee’s replacement notice",
               "The trustees can make a new ceremonial seal in the event of loss. The trust’s handover date "
               "stands even if the original never arrives.", at=-40)
    log.record("casting_offer", "study", "Dealer’s sample offer",
               "The dealer will pay for a plaster impression of the eagle. Original metalwork is excluded "
               "from the offer, and the transfer of the impression is already complete.", at=-30)
    log.record("rail_order", "gallery", "Dispatch diagram",
               "The recording watches one basket at three stops. The intake arch feeds the junction "
               "and the junction feeds the receiving table. Read its wheels in that order.", at=-20)
    log.lock("routing_spool", index_id="rail_order", legend_id="stop_legend", room="security",
             legend_label="Recorder stop key", legend="Each stop has a wheel value.",
             order=("intake", "junction", "receiving"),
             hint="Follow the track from intake to receiving, using the recorder’s number for each stop.")
    log.record("rail_record", "security", "Dispatch recording",
               f"The first sensor reads copper at intake. A broad peg is seated at {start}, sending the copper "
               "chain east. At receiving there is only an iron-chain basket following behind it.", removal,
               lock="routing_spool")
    log.record("archive_order", "library", "Archive register",
               "The safe key reads the order the folders were accessioned. First parish, then borough, then assize.",
               at=-40)
    log.lock("charter_safe", index_id="archive_order", legend_id="archive_key", room="study",
             legend_label="Archive wheel key", legend="Use accession order, not the order the folders sit in now.",
             order=("parish", "borough", "assize"),
             hint="Use the old accession order in the library, with the folder numbers from this key.")
    log.record("affidavit_copy", "study", "Assize reading instructions",
               "At tomorrow’s transfer the trustee will break the seal’s hollow handle and read the original "
               "Ashford affidavit. It says the family’s founder bought the charter seal after the hearing "
               "and never held the office claimed on their crest. A summary without the signed original "
               "cannot be entered in the register.", request, lock="charter_safe")

    return Story(
        title="The Greyhaven Dispatch",
        opening=f"The Greyhaven Seal left the gallery at {start}. An empty dispatch basket reached the "
                "receiving table. The trustees need an account before their morning handover.",
        leads=("The chipped eagle was checked going in. The clasp on the empty basket is still intact.",
               "Two guests insist their private deliveries have nothing to do with the dispatch."),
        alibi="You were on the fixed library telephone with Crane, reading the condition checklist to the operator.",
        rooms=(
            ("gallery", "Exhibition Gallery", "An iron-chain basket sits alone on the receiving table."),
            ("library", "Library", "The fixed telephone is beside the archive register."),
            ("security", "Security Office", "The dispatch rail divides at a switch beneath the recorder."),
            ("study", "Private Study", "Personal delivery receipts lie under the charter safe."),
        ),
        introductions=("He authenticated the eagle’s chip and arranged the dispatch.",
                       "Her family has displayed the Greyhaven eagle on its crest for generations.",
                       "He fitted the guest cuffs and oversaw the house deliveries.",
                       "He was at the bench to dispatch a document for the cashier."),
        methods=(("empty_at_intake", "Send the original basket empty from intake"),
                 ("force_clasp", "Force the receiving basket open and reseal it"),
                 ("divert_track", "Reroute the original basket to the east hold")),
        motives=(("bury_affidavit", "Suppress the original affidavit about the family crest"),
                 ("sell_impression", "Collect the dealer’s payment for the eagle"),
                 ("halt_handover", "Stop the trust’s handover")),
        crime=Crime(theory=Theory(suspect_id="collector", method_id="divert_track", motive_id="bury_affidavit"),
                    event_id=removal, reconstruction=(
                        "Ashford had the blue peg. Wells fitted Mercer with red, and Mercer fitted Wells "
                        "with ivory. Crane was on the telephone with you. The routing strip records the "
                        "broad peg pushing the original copper-chain basket east and the later iron basket "
                        "arriving intact. Ashford wanted the original affidavit before the trustee could "
                        "read it aloud and put the history of her family’s crest into the public record."
                    )),
        knowledge=(
            profile("curator", "Treat provenance as a matter of record. Explain the documented handling steps.",
                    "Crane feared the trustees would blame him for leaving the bench to finish the checklist.",
                    Claim(id="phone_account", topic="alibi", kind="observation", ledger_ids=(call,),
                          text="You gave the numbers and I gave the condition words at the library telephone. "
                               "The operator would have restarted if either of us left."),
                    Claim(id="intake_account", topic="eagle", kind="observation", ledger_ids=(intake,),
                          text="I checked the chip in the eagle before I clasped the copper chain. "
                               "The damage is on the real seal, not the plaster impression.")),
            profile("collector", "Be formal. Treat the family’s reputation as separate from the handling of the exhibit.",
                    "Ashford wants to destroy the signed affidavit before its public reading.",
                    Claim(id="bench_account", topic="alibi", kind="cover_story", ledger_ids=(keys,),
                          text="I waited by the receiving table. I didn’t ask anyone to change the route."),
                    Claim(id="cast_account", topic="dealer", kind="observation", ledger_ids=("record_casting_offer",),
                          text="The dealer bought the plaster. I made no offer to sell the seal.",
                          gates=(Gate(present=("casting_offer",)),)),
                    relationships={"butler": "He is a longstanding employee. You expect discretion from him."}),
            profile("butler", "Distinguish personal deliveries from house business. Keep staff errands discreet.",
                    "Wells wanted to get his sister’s coat repaired without the inventory clerk tracing it.",
                    Claim(id="route_account", topic="alibi", kind="cover_story", ledger_ids=(delivery,),
                          text="There was no private gate delivery arranged by me."),
                    Claim(id="mending_account", topic="coat", kind="admission", ledger_ids=(delivery,),
                          text="It was my sister’s coat. I used the gate because the inventory clerk would have "
                               "charged her for the tear. The coat tag has nothing to do with the seal’s basket.",
                          gates=(Gate(present=("coat_tag",)), Gate(present=("coat_label",))),
                          supersedes=("route_account",)),
                    Claim(id="fitting_account", topic="cuff_peg", kind="observation", ledger_ids=(keys,),
                          text="I fitted Mercer’s cuff myself. The red peg was riveted to it. I tested its closure "
                               "before the run. He couldn’t change colours before the bell.",
                          gates=(Gate(present=("cuff_test",), recorded=("mending_account",)),)),
                    Claim(id="burn_account", topic="affidavit_crest", kind="observation", ledger_ids=(request,),
                          text="Ashford asked me to take the original affidavit from the handle and burn it before "
                               "the reading. She said they could make more seals, but there was only one signature.",
                          gates=(Gate(present=("affidavit_copy",)),)),
                    relationships={"collector": "You know her expectations about formal service."}),
            profile("investor", "Keep private debts private. Answer direct questions about dispatch hardware.",
                    "Mercer used a personal channel to pay an overdue note and fears talk about liquidity.",
                    Claim(id="bank_account", topic="alibi", kind="cover_story", ledger_ids=(debt,),
                          text="I had no personal business at the dispatch bench."),
                    Claim(id="paper_account", topic="cashier_receipt_debt", kind="admission", ledger_ids=(debt,),
                          text="The red bag held my overdue note. I used the bench to get it directly to the cashier.",
                          gates=(Gate(present=("red_receipt",)), Gate(present=("cancelled_note",))),
                          supersedes=("bank_account",)),
                    Claim(id="ivory_account", topic="cuff_peg", kind="observation", ledger_ids=(keys,),
                          text="The fitting was reciprocal. I fastened the ivory cuff on Wells and pulled on it to "
                               "test the lock. It did not come off until after the dispatch.",
                          gates=(Gate(present=("cuff_test",), recorded=("paper_account",)),))),
        ),
        rules=(
            Rule(requires=("dispatch_card", "rail_record"), methods=("force_clasp", "divert_track")),
            Rule(requires=("return_basket", "rail_record"), methods=("empty_at_intake", "divert_track")),
            Rule(requires=("call_cylinder", "route_plate"), suspects=("collector", "butler", "investor")),
            Rule(requires=("cuff_test", "route_plate", "fitting_account"), suspects=("curator", "collector", "butler")),
            Rule(requires=("cuff_test", "route_plate", "ivory_account"), suspects=("curator", "collector", "investor")),
            Rule(requires=("reissue_notice",), motives=("bury_affidavit", "sell_impression")),
            Rule(requires=("casting_offer", "affidavit_copy", "burn_account"),
                 motives=("bury_affidavit", "halt_handover")),
        ),
        proof=(
            proof(("dispatch_card", "return_basket", "rail_record")),
            proof(("call_cylinder", "route_plate", "cuff_test", "fitting_account", "ivory_account")),
            proof(("reissue_notice", "casting_offer", "affidavit_copy", "burn_account")),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(EventOption(
                id="prior_contact", actor_id="collector", target_id="player",
                claim="You heard the condition numbers before the rest of us. Where were you during the dispatch?",
                requires=("dispatch_card",), counterproof=(("call_cylinder",),), allows_personal_alibi=True,
            ),)),
            Checkpoint(at=8, options=(EventOption(
                id="private_delivery", actor_id="investor", target_id="butler",
                claim="Wells arranged an unofficial delivery. Did he have a reason to put it through another gate?",
                requires=("coat_tag",), counterproof=(("coat_label", "mending_account"),),
            ),)),
        ),
    )
