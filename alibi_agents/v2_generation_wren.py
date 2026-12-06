"""A restoration fraud concealed by the house's scenery lift."""

from alibi.v2.contracts import Checkpoint, Claim, Crime, EventOption, Gate, Rule, Theory
from alibi_agents.v2_generation_templates import Ledger, Story, profile, proof


def wren_clock(log: Ledger) -> Story:
    start, end = log.clock(), log.clock(2)
    removal = log.event("lift_run", "gallery", 0, 2, ("curator",),
                        "Crane ran the scenery lift from the gallery and carried the Wren Clock into the loft.")
    roll = log.event("roll_call", "music", 0, 2, ("butler", "player"),
                     "Wells and the player read alternate rehearsal lines into the wax recorder.")
    alcove = log.event("alcove_copy", "gallery", 0, 2, ("collector",),
                       "Ashford copied pledge totals in the alcove. Wells watched her in the call-room mirror.")
    pedal = log.event("live_pedal", "study", 0, 2, ("investor",),
                      "Mercer held down the lamp pedal. Ashford watched him through the open grille.")
    wheel = log.event("wheel_transfer", "library", -30, -30, ("curator", "investor"),
                      "Crane instructed Mercer to invoice a new cast wheel as a repair of the original.")
    private_bid = log.event("bid_delivery", "study", -20, -20, ("collector",),
                            "Ashford left Mercer a bid for the reproduction used as a centerpiece.")
    cleared = log.event("reproduction_change", "gallery", -6, -6, ("curator",),
                        "Crane moved the reproduction to the side table and photographed the original on its dais.")
    log.record("empty_dais", "gallery", "Clock dais",
               "The dais is bare. Its dust is undisturbed from the front rail to the back wall. "
               "Two fresh vertical scrapes end at the scenery aperture overhead.", removal)
    log.record("press_plate", "gallery", "Press photograph",
               f"The plate from {log.clock(-6)} shows the Wren Clock on its dais. Its hand is forked. "
               "The clock serving as a centerpiece at the side table has a straight hand.", cleared, at=-6)
    log.record("rigging_plan", "security", "Scenery rigging plan",
               "The lift takes both hands on a crank at the gallery dais. The interlock returns the platform "
               "the moment either handle is let go. The call-reading desk is across the house from the dais.", at=-15)
    log.record("rehearsal_roll", "music", "Wax rehearsal roll",
               f"The playback runs without a gap from {start} to {end}. You and Wells alternate lines throughout. "
               "Wells calls Ashford’s name once. There is no reply.", roll, alcove)
    log.record("mirror_diagram", "music", "Call-room mirror",
               "The curved mirror over the desk shows the alcove writing shelf and its only exit. "
               "A player reading from the stand faces away from it.", at=-25)
    log.record("pledge_blotter", "gallery", "Writing blotter",
               "Pressure marks read ‘Mercer’ and ‘pledge’, followed by a running total. "
               "A letter E is pressed deep into the bottom corner.", alcove)
    log.record("used_carbon", "library", "Loose carbon sheet",
               "A fresh transfer sheet bears the same pledge headings as the alcove blotter. "
               "Ashford’s pencil sleeve is folded around it.", alcove)
    log.record("pedal_trace", "study", "Lamp contact strip",
               f"The contact held continuously from {start} to {end}. The pedal needs a foot on it "
               "the whole time. Its surround stops weights from sitting on it.", pedal)
    log.record("study_grille", "gallery", "Open brass grille",
               "From the alcove shelf, you can see the foot pedal in the study. "
               "The view from the main gallery floor is blocked by the back of the shelf.", at=-20)
    log.record("offer_card", "study", "Ashford’s bid",
               "To Mercer, for the straight-handed centerpiece after the party. No bid for the exhibit itself.",
               private_bid, at=-20)
    log.record("transfer_deed", "library", "Executed museum deed",
               "The clock passes back to the museum at midnight. Loss or damage does not suspend transfer.",
               at=-50)
    log.record("rig_cues", "gallery", "Lift cue strip",
               "Read the playback for the moving cues. The platform first rises at Bell, stops at Wing, "
               "and descends at Curtain.", at=-15)
    log.lock("lift_playback", index_id="rig_cues", legend_id="cue_dials", room="security",
             legend_label="Playback dial key", legend="Set wheels in the order the platform moves.",
             order=("bell", "wing", "curtain"),
             hint="Match the moving cues on the gallery strip to the three values on the dial key.")
    log.record("lift_strip", "security", "Lift recorder drum",
               f"At {start} the full-weight scenery lift started at the dais. Both crank handles stayed "
               f"engaged until {end}. The platform returned empty.", removal, lock="lift_playback")
    log.record("lab_tray", "library", "Sample shelf",
               "The lab box uses this shelf’s order from left to right: tin, silver, brass.", at=-25)
    log.lock("lab_box", index_id="lab_tray", legend_id="sample_key", room="study",
             legend_label="Lab wheel key", legend="Order the lab wheels by the samples on the shelf.",
             order=("tin", "silver", "brass"),
             hint="The library sample shelf gives the order. The wheel key here gives the digits.")
    log.record("restoration_order", "study", "Conservation audit packet",
               "The museum paid for preservation of the original wheel and recorded it as still installed. "
               "An invoice lists a new casting, but the sender’s signed instruction was removed for filing. "
               "Tomorrow’s audit compares the wheel in the clock to the original. An absent clock delays that comparison.",
               wheel, lock="lab_box")

    return Story(
        title="The Wren Clock’s Last Strike",
        opening=f"The Wren Clock vanished during the rehearsal between {start} and {end}. "
                "The constable is waiting in the drive while the guests give their accounts.",
        leads=("The clock left no trail through the dust at the foot of the dais.",
               "Someone has already asked why the rehearsal readers could not see the dais."),
        alibi="You read alternate lines with Wells into the wax recorder through the entire rehearsal.",
        rooms=(
            ("gallery", "Exhibition Gallery", "An empty dais stands beneath a slit in the painted heavens."),
            ("library", "Library", "Sample drawers and conservation correspondence share the long table."),
            ("security", "Security Office", "The scenery lift’s playback drum sits behind the old annunciator."),
            ("study", "Private Study", "A pilot lamp glows on the desk beside the confidential lab box."),
            ("music", "Music Room", "A wax recorder faces a lectern beneath a curved mirror."),
        ),
        introductions=("He signed the clock’s treatment report.",
                       "She collects models by the clockmaker and left an offer before the rehearsal.",
                       "He ran the rehearsal call sheet with you.",
                       "His firm processed the restoration invoices and paid for the lighting."),
        methods=(("pre_show", "Removed the clock before the press photograph"),
                 ("front_rail", "Carried the clock out over the front rail"),
                 ("scenery_lift", "Raised the clock into the loft on the scenery lift")),
        motives=(("save_transfer", "Stop the museum taking title"), ("sell_clock", "Complete Ashford’s sale"),
                 ("hide_casting", "Delay discovery of a fraudulent restoration")),
        crime=Crime(theory=Theory(suspect_id="curator", method_id="scenery_lift", motive_id="hide_casting"),
                    event_id=removal, reconstruction=(
                        f"During the rehearsal at {start}, Crane worked the two-handed lift until the clock "
                        "reached the loft, where he left it. The undisturbed dust, straight scrapes and the "
                        "recorder strip describe the lift. Wells saw Ashford copying the pledges in the mirror. "
                        "From that shelf she could see Mercer keeping the lamp circuit closed the whole time. "
                        "Her offer was for a different clock. Mercer had processed Crane’s false conservation "
                        "invoice, and a missing clock bought Crane time before the wheel could be examined."
                    )),
        knowledge=(
            profile("curator", "Use precise museum language. Keep the treatment process distinct from the exhibit.",
                    "Crane replaced the original wheel and concealed the casting on his report.",
                    Claim(id="cue_desk", topic="alibi", kind="cover_story", ledger_ids=(removal,),
                          text="I called the rehearsal from the far end of the gallery. I didn’t go near the dais."),
                    Claim(id="treatment", topic="restoration", kind="observation", ledger_ids=(wheel,),
                          text="The auditors have asked for the mounted wheel. The exhibits list says it is original.",
                          gates=(Gate(present=("restoration_order",)),)),
                    relationships={"investor": "He handles payments. You know him through the museum board."}),
            profile("collector", "Be protective of private business. Answer direct questions about what you saw.",
                    "Ashford copied Mercer’s pledge totals without permission.",
                    Claim(id="floor_account", topic="alibi", kind="cover_story", ledger_ids=(alcove,),
                          text="I stayed on the main gallery floor through the rehearsal."),
                    Claim(id="copy_account", topic="pledge", kind="admission", ledger_ids=(alcove,),
                          text="I copied the pledges at the alcove shelf through the rehearsal. I wanted to see "
                               "which collectors Mercer was promising early access before I made another offer.",
                          gates=(Gate(present=("pledge_blotter",)), Gate(present=("used_carbon",))),
                          supersedes=("floor_account",)),
                    Claim(id="lamp_account", topic="pedal", kind="observation", ledger_ids=(alcove, pedal),
                          text="Mercer was in profile through the grille. He had his foot on the lamp pedal "
                               "from the first rehearsal line to the last. The circuit light never flickered.",
                          gates=(Gate(present=("pedal_trace",), recorded=("copy_account",)),
                                 Gate(present=("study_grille",), recorded=("copy_account",)))),
                    relationships={"investor": "You think he gives his friends first refusal on good pieces."}),
            profile("butler", "Describe your own sightline. Avoid disclosing a guest’s private activity until it is on record.",
                    "Wells called out when he saw a guest using the restricted alcove, then kept reading.",
                    Claim(id="reader_account", topic="alibi", kind="observation", ledger_ids=(roll,),
                          text="I spoke all the even lines. You watched the words, and I kept an eye on the mirror."),
                    Claim(id="reflected_account", topic="mirror", kind="observation", ledger_ids=(roll, alcove),
                          text="In the mirror I watched Ashford write at the alcove shelf through the entire "
                               "rehearsal. When I called her name, she put one finger to her lips and kept writing.",
                          gates=(Gate(present=("mirror_diagram", "copy_account")),)),
                    relationships={"player": "You read together and trust them to get the timing right."}),
            profile("investor", "Avoid speculating about the collection. Acknowledge paperwork you handled if pressed.",
                    "Mercer processed the invoice and fears that Crane will make him responsible for it.",
                    Claim(id="lamp_alibi", topic="alibi", kind="observation", ledger_ids=(pedal,),
                          text="I was minding the study lamp. The curator could not use it and work the scenery."),
                    Claim(id="sender_account", topic="invoice", kind="admission", ledger_ids=(wheel,),
                          text="Crane sent the instruction to put the foundry bill through as a conservation repair. "
                               "I saw him sign. He said an absent clock would buy him time before the wheel audit.",
                          gates=(Gate(present=("restoration_order",)),))),
        ),
        rules=(
            Rule(requires=("press_plate", "lift_strip"), methods=("front_rail", "scenery_lift")),
            Rule(requires=("empty_dais", "lift_strip"), methods=("pre_show", "scenery_lift")),
            Rule(requires=("rehearsal_roll", "rigging_plan"), suspects=("curator", "collector", "investor")),
            Rule(requires=("reflected_account", "mirror_diagram"), suspects=("curator", "butler", "investor")),
            Rule(requires=("lamp_account", "pedal_trace"), suspects=("curator", "collector", "butler")),
            Rule(requires=("transfer_deed",), motives=("sell_clock", "hide_casting")),
            Rule(requires=("offer_card", "restoration_order", "sender_account"), motives=("hide_casting", "save_transfer")),
        ),
        proof=(
            proof(("press_plate", "lift_strip", "empty_dais")),
            proof(("rehearsal_roll", "rigging_plan", "reflected_account", "mirror_diagram", "lamp_account", "pedal_trace")),
            proof(("transfer_deed", "offer_card", "restoration_order", "sender_account")),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(EventOption(
                id="unseen_reader", actor_id="investor", target_id="player",
                claim="You can hear a reader from the corridor. What puts you at the lectern the whole time?",
                requires=("press_plate",), counterproof=(("rehearsal_roll",),), allows_personal_alibi=True,
            ),)),
            Checkpoint(at=8, options=(EventOption(
                id="pencil_marks", actor_id="butler", target_id="collector",
                claim="I saw a pencil moving in the alcove. Why was the pledge list on that shelf?",
                requires=("pledge_blotter",), counterproof=(("pledge_blotter", "copy_account"),),
            ),)),
        ),
    )
