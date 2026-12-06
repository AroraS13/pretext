"""An optical decoy hides the removal of the Winter Prism's whole mounting."""

from alibi.v2.contracts import Checkpoint, Claim, Crime, EventOption, Gate, Rule, Theory
from alibi_agents.v2_generation_templates import Ledger, Story, profile, proof


def winter_prism(log: Ledger) -> Story:
    start, end = log.clock(), log.clock(2)
    removal = log.event("lantern_exchange", "gallery", 0, 2, ("butler",),
                        "Wells lowered the brass cradle into the lantern service bay and took it through "
                        "the fire hatch. A painted slide sent an imitation image to the frosted pane.")
    recital = log.event("music_duet", "music", 0, 2, ("player", "investor"),
                        "Mercer and the player gave a live introduction on their fixed wired microphones.")
    focusing = log.event("stage_focus", "gallery", 0, 2, ("curator",),
                         "Crane held the upper spring shutter open from the balcony while Ashford watched him.")
    rubbing = log.event("unapproved_transfer", "gallery", 0, 2, ("collector",),
                        "Ashford took an impression of the maker’s plate on the balcony and got wax on her cuff.")
    orientation = log.event("lamp_test", "gallery", -28, -28, ("curator", "butler"),
                            "Crane taught Wells the unpublished sequence for the rear release. They alone "
                            "attended the test in the service bay.")
    print_delivery = log.event("lantern_slide", "library", -18, -18, ("collector", "investor"),
                               "Ashford gave Mercer her rejected print for framing. Its cedar pigment looks blue in lamplight.")
    letter = log.event("dawn_appointment", "study", -35, -35, ("butler", "investor"),
                       "Mercer heard Wells confirm a dawn appointment with the parish clerk to bring the mount. "
                       "Wells said the dedication describes the original boundaries of the staff cottages.")
    loan = log.event("loan_transfer", "gallery", -4, -4, ("curator",),
                     "Crane counted the pins on the original prism’s brass cradle before lighting the pane.")
    log.record("frosted_pane", "gallery", "Frosted display pane",
               "A bright blue wedge still appears in the pane. Step sideways and it does not change shape. "
               "The bright patch dims in step with the sputtering service lamp. The pane still has its lacquer seals.",
               removal)
    log.record("pin_register", "gallery", "Condition photograph",
               f"At {log.clock(-4)} the genuine prism was riveted to a brass cradle with three unequal pins. "
               "The condition photograph was taken from inside the front frame just before sealing.", loan, at=-4)
    log.record("cutaway", "security", "Lantern cutaway",
               "The lower bay opens to the fire hatch. Its lever can drop the whole cradle without touching the "
               "pane. A rear slide can keep a flat image on the glass. Three flush catches below a comb mark "
               "release the lever. The order is unpublished. A wrong pull jams it until it cools.",
               orientation, at=-28)
    log.record("mic_record", "music", "Broadcast cylinder",
               f"Mercer and you alternate verses over the two fixed microphones between {start} and {end}. "
               "The wires barely reach the lectern and both voices are close to the horns.", recital)
    log.record("bay_gauge", "security", "Fire hatch gauge",
               "A fresh comb-shaped smear on the rear lever matches the three pins on the cradle. "
               "The service hatch faces away from the balcony and cannot be reached from it during the cue.",
               orientation, removal)
    log.record("aperture_photo", "library", "Printmaker’s sightline plate",
               "The three-pronged comb is only visible below the floor. Seen from the balcony, "
               "the mounting drawing shows the front pane pattern, a split diamond with no rear detail.",
               orientation, at=-28)
    log.record("wax_cuff", "gallery", "Discarded tissue at the balcony rail",
               "The tissue is warm and carries relief from the outer maker’s plate. "
               "‘E. Ashford’ is scratched into the back of the wax board in a corner.",
               rubbing)
    log.record("press_ticket", "library", "Unapproved proof impression",
               "The photographer logged a private impression for Ashford. The test pull shows the diamond "
               "from the public face. It has none of the detail normally seen from below.",
               rubbing)
    log.record("frame_order", "study", "Framer’s ticket",
               "Mercer ordered framing for a rejected cedar-pigment lantern print. "
               "The blue image in this print resembles the one on the pane, but its two lower edges are flat.",
               print_delivery, at=-18)
    log.record("spring_strip", "gallery", "Upper shutter trace",
               f"From {start} to {end} the upper spring shutter stayed fully open. The spring is exposed "
               "and cannot be wedged against the rail. A hand must hold it without a break at the balcony wheel.",
               focusing)
    log.record("sale_terms", "library", "Exhibition contract",
               "The prism cannot be sold tonight. The framer has been paid for the print. "
               "Any reserve payout requires visible damage. Late delivery alone does not qualify.",
               at=-40)
    log.record("lens_order", "gallery", "Projection strip",
               "The booth trace reads from lamp to pane. Along the ray lie the iris, the slide, and the screen.",
               at=-18)
    log.lock("projection_box", index_id="lens_order", legend_id="lens_key", room="security",
             legend_label="Projection scale", legend="Read wheel values along the light path.",
             order=("iris", "slide", "screen"),
             hint="Follow the ray shown on the projection strip in the gallery, using the scale beside this box.")
    log.record("lens_trace", "security", "Lantern trace",
               f"At {start} the lower cradle trip was engaged and a painted slide entered the beam. "
               f"At {end} the rear service door closed. The front pane’s contact never opened.",
               removal, lock="projection_box")
    log.record("lease_index", "library", "Parcel index",
               "This index puts parcels in walking order from the manor: orchard, bridge, then mill.",
               at=-35)
    log.lock("parcel_safe", index_id="lease_index", legend_id="parcel_key", room="study",
             legend_label="Parcel safe key", legend="Set the values in the walking order of the old estate.",
             order=("orchard", "bridge", "mill"),
             hint="Look up the walking order in the library parcel index. Use the numbers on the safe key.")
    log.record("parish_letter", "study", "Parish clerk’s letter",
               "The parish hears the cottage boundary dispute tomorrow morning. It asks to examine the "
               "original dedication on the underside of the prism’s brass cradle. The house plans to return "
               "the prism overnight. A transcript or rubbing will not stay the eviction notices.",
               letter, lock="parcel_safe")

    return Story(
        title="The False Light of Winter",
        opening=f"At the end of the Winter Prism’s lighting cue ({start}–{end}), a blue wedge still shone "
                "on the frosted pane, but the brass cradle behind the glass was gone.",
        leads=("The light persisted for a few seconds after the music stopped.",
               "The loan van is waiting outside. The household wants someone to account for the missing mount."),
        alibi="You and Mercer read into fixed microphones together through both verses of the lighting cue.",
        rooms=(
            ("gallery", "Exhibition Gallery", "A blue wedge of light lingers on the cloudy glass."),
            ("library", "Library", "Estate parcels are indexed beside the lantern prints."),
            ("security", "Security Office", "A projection recorder guards a paper trace of the lantern."),
            ("study", "Private Study", "The framer’s order sits on the estate safe."),
            ("music", "Music Room", "Two brass microphone horns stand at a lectern."),
        ),
        introductions=("He inspected and lit the prism for its final showing.",
                       "She collects prints and has been asking to see the maker’s work up close.",
                       "He prepared the rooms and helped review the lantern mounting.",
                       "He paid for lantern prints and read with you through the lighting cue."),
        methods=(("change_front", "Remove the original by lifting the sealed front frame"),
                 ("earlier_replacement", "Replace the prism before the condition photograph"),
                 ("lantern_decoy", "Lower the cradle through the service bay and project an imitation")),
        motives=(("collect_reserve", "Claim the reserve payout for visible damage"),
                 ("prevent_evictions", "Bring original boundary evidence to the cottage hearing"),
                 ("sell_print", "Collect a payment for the lantern print")),
        crime=Crime(theory=Theory(suspect_id="butler", method_id="lantern_decoy", motive_id="prevent_evictions"),
                    event_id=removal, reconstruction=(
                        "Wells knew the rear release from the lamp test. He removed the whole riveted cradle "
                        "while a slide cast a flat wedge on the pane. Ashford had been making a rubbing of "
                        "the front pattern and watched Crane hold the upper shutter. Her source did not show "
                        "the rear release. Mercer could not leave the broadcast and heard Wells confirm the "
                        "appointment with the clerk. Wells took the mount to produce the original dedication "
                        "before eviction notices were served on the staff cottages."
                    )),
        knowledge=(
            profile("curator", "Account for conservation steps precisely. Avoid attributing motives to staff.",
                    "Crane disclosed the release to Wells against the lender’s single-operator instruction.",
                    Claim(id="upper_account", topic="alibi", kind="observation", ledger_ids=(focusing,),
                          text="I held the upper shutter. The lender would rather I had done everything below "
                               "myself, but the cue needed someone upstairs."),
                    Claim(id="release_account", topic="release_comb", kind="admission", ledger_ids=(orientation,),
                          text="Wells and I ran the only release test. I showed him the order of the catches. "
                               "Ashford asked for the mounting details later, but I showed her only the front plate. "
                               "There is nothing on the lever itself to tell her the order.",
                          gates=(Gate(present=("bay_gauge", "rubbing_account")),)),
                    relationships={"butler": "He knows the room fittings better than the lender’s staff."}),
            profile("collector", "Protect access to future exhibitions. Distinguish copies of workmanship from originals.",
                    "Ashford took an impression despite an agreement not to reproduce the mount.",
                    Claim(id="rail_account", topic="alibi", kind="cover_story", ledger_ids=(rubbing,),
                          text="I watched from the main floor. I didn’t handle the mounting."),
                    Claim(id="rubbing_account", topic="wax_impression", kind="admission", ledger_ids=(rubbing,),
                          text="I made a rubbing on the balcony through the cue. I got the front diamond, "
                               "nothing from below. The wax tissue is mine.",
                          gates=(Gate(present=("wax_cuff",)), Gate(present=("press_ticket",))),
                          supersedes=("rail_account",)),
                    Claim(id="shutter_account", topic="shutter_spring", kind="observation", ledger_ids=(rubbing, focusing),
                          text="The wheel was beside my elbow on the rail. Crane stood at it the whole time I worked. "
                               "He had his hand on the shutter from the first sound to the last.",
                          gates=(Gate(present=("spring_strip",), recorded=("rubbing_account",)),)),
                ),
            profile("butler", "Keep your everyday courtesy. Take household obligations seriously.",
                    "Wells intends to appear at the parish hearing with the disputed original dedication.",
                    Claim(id="fire_account", topic="alibi", kind="cover_story", ledger_ids=(removal,),
                          text="I was seeing off the printer. I never opened the fire hatch."),
                    Claim(id="cottage_account", topic="parish_cottage", kind="observation", ledger_ids=(letter,),
                          text="The cottages are older than the present boundary plan. The families have nowhere else "
                               "to go on such short notice.", gates=(Gate(present=("parish_letter",)),)),
                    relationships={"player": "You’re a guest of the house. Do them the courtesy of a straight answer when you can."}),
            profile("investor", "Avoid idle gossip, but acknowledge things you personally heard.",
                    "Mercer planned to keep the rejected print for himself and did not tell the lender.",
                    Claim(id="verse_account", topic="alibi", kind="observation", ledger_ids=(recital,),
                          text="We alternated verses. You could have shaken my hand from your side of the lectern."),
                    Claim(id="frame_account", topic="framer_print", kind="admission", ledger_ids=(print_delivery,),
                          text="I paid to have the old cedar print framed for myself. The framer took it before the cue.",
                          gates=(Gate(present=("frame_order",)),)),
                    Claim(id="appointment_account", topic="parish_dedication", kind="observation", ledger_ids=(letter,),
                          text="Wells confirmed the appointment when I went to collect the telephone. He said he would "
                               "bring the actual brass mount before the eviction hearing, come what may.",
                          gates=(Gate(present=("parish_letter",)),))),
        ),
        rules=(
            Rule(requires=("pin_register", "lens_trace"), methods=("change_front", "lantern_decoy")),
            Rule(requires=("frosted_pane", "lens_trace"), methods=("earlier_replacement", "lantern_decoy")),
            Rule(requires=("mic_record", "bay_gauge"), suspects=("curator", "collector", "butler")),
            Rule(requires=("cutaway", "aperture_photo", "release_account"), suspects=("curator", "butler", "investor")),
            Rule(requires=("shutter_account", "spring_strip"), suspects=("collector", "butler", "investor")),
            Rule(requires=("sale_terms",), motives=("prevent_evictions", "sell_print")),
            Rule(requires=("frame_order", "parish_letter", "appointment_account"),
                 motives=("prevent_evictions", "collect_reserve")),
        ),
        proof=(
            proof(("pin_register", "frosted_pane", "lens_trace")),
            proof(("mic_record", "bay_gauge", "cutaway", "aperture_photo", "release_account",
                   "shutter_account", "spring_strip")),
            proof(("sale_terms", "frame_order", "parish_letter", "appointment_account")),
        ),
        checkpoints=(
            Checkpoint(at=3, options=(EventOption(
                id="dark_corner", actor_id="curator", target_id="player",
                claim="Your voice carried throughout the house. What tells us you stayed at the microphone?",
                requires=("pin_register",), counterproof=(("mic_record",),), allows_personal_alibi=True,
            ),)),
            Checkpoint(at=8, options=(EventOption(
                id="blue_print", actor_id="butler", target_id="investor",
                claim="The framer’s ticket says that blue print was for you. Was it still here when the light changed?",
                requires=("frame_order",), counterproof=(("frame_order", "frame_account"),),
            ),)),
        ),
    )
