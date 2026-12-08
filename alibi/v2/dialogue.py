"""Canonical conversational sources and conservative suggestions for recovery."""

import re
from collections.abc import Mapping

from alibi.v2.contracts import Character, ConversationFact, DialogueSegment, SuspectContext, SuspectDecision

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
        r"why did you order (?:a|the) (?:glass )?(?:copy|replica)|who had access to the glass copy on this invoice)\??"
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
    r"^(?:who are you|introduce yourself|what brings you|why are you here|what (?:do you do|"
    r"are you responsible for|is your role|are your responsibilities))\b"
)
_CAMERA_QUESTION = re.compile(
    r"(?:did you (?:personally )?take|who took|were you the one who took) "
    r"(?:the )?(?:opening |9:06 )?(?:photo|photograph)(?: at 9:06(?: p\.m\.)?)?\??"
)
_ENVELOPE_QUESTION = re.compile(r"did you (?:hand|give) me (?:an|the) envelope(?: before the slides)?\??")
_DEFLECTION = re.compile(r"^(?:i['’]d (?:rather|prefer)|i (?:would rather|would prefer)|"
                         r"ask me (?:about|something)|i (?:can['’]t|cannot) (?:say|comment))\b", re.I)


def _relationship_reply(text: str) -> str:
    for source, reply in (("You were ", "I was "), ("You are ", "I am "),
                          ("You ", "I "), ("Your ", "My ")):
        if text.startswith(source):
            return reply + text[len(source):]
    return text


def conversational_facts(character: Character, people: Mapping[str, Character],
                         relationships: Mapping[str, str], background: tuple[str, ...]) -> tuple[ConversationFact, ...]:
    return (
        ConversationFact(id="introduction", text=character.introduction),
        *(ConversationFact(id=f"background_{index}", text=text) for index, text in enumerate(background)),
        *(ConversationFact(id=f"relationship_{person}", text=_relationship_reply(text))
          for person, text in relationships.items()),
        *(ConversationFact(id=f"role_{person.id}", text=f"{person.name} is the {person.role.lower()}.")
          for person in people.values() if person.id != character.id),
    )


def suggested_source(context: SuspectContext, people: Mapping[str, Character]) -> DialogueSegment | None:
    question = " ".join(context.question.casefold().split()).removeprefix("please ")
    # A deterministic shortcut is only for one question. Leave mixed intents
    # and open-ended dialogue to the wording verifier.
    if re.search(r"\?(?!$)|[.!]\s+\w", question):
        return None
    matching_claims = [line.id for line in context.allowed_claims if line.id in _CLAIM_QUESTIONS
                       and _CLAIM_QUESTIONS[line.id].fullmatch(question)]
    if len(matching_claims) == 1:
        return DialogueSegment(kind="claim", id=matching_claims[0])
    relationship = _ABOUT_PERSON.fullmatch(question)
    if relationship:
        name = relationship["subject"]
        subjects = [person.id for person in people.values() if person.id != context.character.id
                    and name in {person.name.casefold(), *person.name.casefold().split()}]
        if len(subjects) == 1:
            subject = subjects[0]
            return DialogueSegment(kind="fact", id=(f"relationship_{subject}" if subject in context.relationships
                                                    else f"role_{subject}"))
    if _ABOUT_SELF.search(question):
        return DialogueSegment(kind="fact", id="introduction")
    for pattern, prefix in (
        (_CAMERA_QUESTION, "i took the 9:06"),
        (_ENVELOPE_QUESTION, "i handed you an envelope"),
    ):
        if pattern.fullmatch(question):
            matching = [fact.id for fact in context.conversation_facts if fact.text.casefold().startswith(prefix)]
            if len(matching) == 1:
                return DialogueSegment(kind="fact", id=matching[0])
    return None


def is_deflection(context: SuspectContext, decision: SuspectDecision) -> bool:
    if any(segment.kind != "phrase" for segment in decision.segments):
        return False
    return (any(segment.id == "deflect" for segment in decision.segments)
            or any(phrase.id == "deflect" and phrase.text == decision.wording for phrase in context.phrases)
            or bool(decision.wording and _DEFLECTION.search(decision.wording)))
