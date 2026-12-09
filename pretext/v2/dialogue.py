"""Canonical conversational sources and conservative suggestions for recovery."""

import re
from collections.abc import Mapping

from pretext.v2.contracts import Character, ConversationFact, DialogueSegment, Phrase, SuspectContext, SuspectDecision
from pretext.v2.reference_presentation import INTERVIEW_REPLIES

# Match ordinary direct questions. Avoid inferring an intent from a premise
# containing a clue word, or treating a suspect's name as an accusation.
# Recovery phrases specify both the action and its object. A broad
# match could turn an unrelated question into evidence for the filing.
_CLAIM_QUESTIONS = {
    "parcel_account": re.compile(
        r"(?:what did you (?:bring|carry|deliver) (?:to|through) the (?:[a-z]+ )?hatch|"
        r"what were you (?:carrying|selling)|what was (?:in )?your parcel|what was your private transaction)\??"
    ),
    "hatch_account": re.compile(
        r"(?:who|whom) did you (?:see|watch|notice) (?:at|near|by|through) the (?:[a-z]+ )?hatch\??"
    ),
    "mount_account": re.compile(
        r"(?:(?:did you (?:personally )?take|who took|were you the one who took) "
        r"(?:the )?(?:opening )?(?:photo|photograph)|did you (?:check|verify) the (?:mount|serial number))\??"
    ),
    "objection_account": re.compile(
        r"(?:who|did anyone) (?:object|objected|oppose|opposed) (?:to )?the (?:comparison|archive letter)\??"
    ),
    "curator_copy": re.compile(
        r"(?:who (?:ordered|commissioned|arranged for) (?:the )?(?:glass )?(?:copy|replica)(?: to be made)?|"
        r"why did you order (?:a|the) (?:glass )?(?:copy|replica)|"
        r"who had access to the (?:glass )?(?:copy|replica)(?: on this invoice)?|"
        r"(?:where did you leave|what can you tell me about) the (?:glass )?(?:copy|replica))\??"
    ),
    "collector_call": re.compile(
        r"(?:who did you (?:call|telephone|reach on the telephone)(?: during the slides)?|"
        r"who (?:is|was) (?:miss )?(?:ida )?lark)\??"
    ),
    "collector_crane": re.compile(
        r"who (?:else )?was (?:there|with you|beside you) (?:when you called|during (?:the|your) call)\??"
    ),
    "investor_sighting": re.compile(
        r"(?:could|did) you see (?:beatrice(?: vale)?|(?:miss )?vale) "
        r"on the (?:telephone|phone)\??"
    ),
    "curator_voss": re.compile(
        r"what did (?:martin )?fenn (?:say|tell you) about (?:emil )?dacre and the (?:letter|wire|telegram)\??"
    ),
    "butler_envelope": re.compile(
        r"what (?:was in|was inside|did you put in) the envelope you (?:gave|handed) me\??"
    ),
}
_ABOUT_PERSON = re.compile(
    r"(?:and )?(?:what (?:do you (?:(?:think|make) of|know about)|"
    r"can you tell me about|concerns you about)|"
    r"(?:can you |could you )?tell me about|how do you know|who is|what is your relationship (?:with|to)) "
    r"(?:(?:mr|mrs|ms|miss|dr)\.? )?(?P<subject>[^?]+)\??"
)
_ABOUT_SELF = re.compile(
    r"^(?:(?:could you |can you )?tell me (?:about yourself|what you (?:do|did) for)\b|"
    r"(?:who are you|introduce yourself|what brings you|why are you here|what (?:do you do|"
    r"are you responsible for|is your role|are your responsibilities))\b)"
)
_CAMERA_QUESTION = re.compile(
    r"(?:did you (?:personally )?take|who took|were you the one who took) "
    r"(?:the )?(?:opening |9:06 )?(?:photo|photograph)(?: at 9:06(?: p\.m\.)?)?\??"
)
_ENVELOPE_QUESTION = re.compile(r"did you (?:hand|give) me (?:an|the) envelope(?: before the slides)?\??")
_ABOUT_PLAYER = re.compile(r"(?:how do you know me|what is your relationship (?:with|to) me)\??")
_DEFLECTION = re.compile(r"^(?:i['’]d (?:rather|prefer)|i (?:would rather|would prefer)|"
                         r"ask me (?:about|something)|i (?:can['’]t|cannot) (?:say|comment))\b", re.I)


def conversational_facts(character: Character, people: Mapping[str, Character],
                         relationships: Mapping[str, str], background: tuple[str, ...]) -> tuple[ConversationFact, ...]:
    """Grounding for the writer and verifier, which must never be rendered directly."""
    return (
        ConversationFact(id="introduction", text=character.introduction),
        *(ConversationFact(id=f"background_{index}", text=text) for index, text in enumerate(background)),
        *(ConversationFact(id=f"relationship_{person}", text=text) for person, text in relationships.items()),
        *(ConversationFact(id=f"role_{person.id}", text=f"{person.name} is the {person.role.lower()}.")
          for person in people.values() if person.id != character.id),
    )


def scripted_facts(character: Character, people: Mapping[str, Character], relationships: Mapping[str, str],
                   background: tuple[str, ...], *, reference: bool) -> tuple[ConversationFact, ...]:
    # Only the reference dossier explicitly authors its BackgroundFacts as dialogue.
    # Generated profile descriptions and relationship notes are grounding for verified wording.
    lines = (INTERVIEW_REPLIES[character.id] if reference else
             {"introduction": f"I’m {character.name}, the {character.role.lower()}."})
    return (
        *(ConversationFact(id=key, text=text) for key, text in lines.items()),
        *(ConversationFact(id=f"background_{index}", text=text)
          for index, text in enumerate(background) if reference),
        *(ConversationFact(id=f"role_{person.id}", text=f"{person.name} is the {person.role.lower()}.")
          for person in people.values() if person.id != character.id and person.id not in relationships),
    )


def dialogue_phrases(phrases: tuple[Phrase, ...]) -> tuple[Phrase, ...]:
    fallback = {
        "deflect": "I’m not sure what I can add to that. Could you ask me something more specific?",
        "clarify": "Which part of what you’ve shown me do you want me to explain?",
    }
    authored = {phrase.id for phrase in phrases}
    return (*phrases, *(Phrase(id=id, text=text) for id, text in fallback.items() if id not in authored))


def confrontation_source(context: SuspectContext) -> DialogueSegment | None:
    """Select testimony only when the references point to one claim that is still unrecorded."""
    confronted = [line.id for line in context.allowed_claims if line.confronted]
    if len(confronted) == 1 and all(claim.id != confronted[0] for claim in context.own_claims):
        return DialogueSegment(kind="claim", id=confronted[0])
    return None


def suggested_source(context: SuspectContext, people: Mapping[str, Character]) -> DialogueSegment | None:
    question = " ".join(context.question.casefold().split()).removeprefix("please ")
    # Only suggest recovery for a single, direct question.
    if re.search(r"\?(?!$)|[.!]\s+\w", question):
        return None
    matching_claims = [line.id for line in context.allowed_claims if line.id in _CLAIM_QUESTIONS
                       and _CLAIM_QUESTIONS[line.id].fullmatch(question)]
    if len(matching_claims) == 1:
        return DialogueSegment(kind="claim", id=matching_claims[0])
    if question == "what do you make of these references?":
        confronted = [line.id for line in context.allowed_claims if line.confronted]
        if len(confronted) == 1:
            return DialogueSegment(kind="claim", id=confronted[0])
    scripted_ids = {fact.id for fact in context.scripted_facts}
    if _ABOUT_PLAYER.fullmatch(question) and "relationship_player" in scripted_ids:
        return DialogueSegment(kind="fact", id="relationship_player")
    relationship = _ABOUT_PERSON.fullmatch(question)
    if relationship:
        name = relationship["subject"]
        subjects = [person.id for person in people.values() if person.id != context.character.id
                    and name in {person.name.casefold(), *person.name.casefold().split()}]
        if len(subjects) == 1:
            subject = subjects[0]
            for fact_id in (f"relationship_{subject}", f"role_{subject}"):
                if fact_id in scripted_ids:
                    return DialogueSegment(kind="fact", id=fact_id)
    if _ABOUT_SELF.search(question):
        return DialogueSegment(kind="fact", id="introduction")
    for pattern, prefix in (
        (_CAMERA_QUESTION, "i took the 9:06"),
        (_ENVELOPE_QUESTION, "i handed you an envelope"),
    ):
        if pattern.fullmatch(question):
            matching = [fact.id for fact in context.scripted_facts if fact.text.casefold().startswith(prefix)]
            if len(matching) == 1:
                return DialogueSegment(kind="fact", id=matching[0])
    return None


def is_deflection(context: SuspectContext, decision: SuspectDecision) -> bool:
    if any(segment.kind != "phrase" for segment in decision.segments):
        return False
    deflections = {"deflect", "clarify"}
    return (any(segment.id in deflections for segment in decision.segments)
            or any(phrase.id in deflections and phrase.text == decision.wording for phrase in context.phrases)
            or bool(decision.wording and _DEFLECTION.search(decision.wording)))


def repeats_profile_text(context: SuspectContext, wording: str) -> bool:
    """Catch direct copies of narrator and acting copy before showing generated wording."""
    def normalized(text: str) -> str:
        return " ".join(text.casefold().split()).strip(" .!?\"“”")

    reply = normalized(wording)
    narrator_copy = map(normalized, (context.character.introduction, context.objective))
    if any(text and text in reply for text in narrator_copy):
        return True
    return any(
        normalized(text) in reply and re.search(r"\b(?:you|your)\b", text, re.I)
        and not re.search(r"\b(?:i|me|my)\b", text, re.I)
        for text in context.relationships.values()
    )
