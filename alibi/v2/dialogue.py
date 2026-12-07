"""Canonical conversational sources and conservative suggestions for recovery."""

import re
from collections.abc import Mapping

from alibi.v2.contracts import Character, ConversationFact, DialogueSegment, SuspectContext, SuspectDecision

# Match ordinary direct questions. Avoid inferring an intent from a premise
# containing a clue word, or treating a suspect's name as an accusation.
_CLAIM_QUESTIONS = {
    "parcel_account": re.compile(
        r"^(?:what did you (?:bring|carry|deliver)|what were you (?:carrying|selling)|"
        r"what was (?:in )?your parcel|why did you (?:bring|carry)).*\b(?:hatch|parcel|receipt)\b|"
        r"^(?:what were you (?:carrying|selling)|what was (?:in )?your parcel|what was your private transaction)\??$"
    ),
    "hatch_account": re.compile(r"^(?:who|whom) did you (?:see|watch|notice)\b.*\bhatch\b"),
    "mount_account": re.compile(
        r"^(?:did you (?:personally )?take|did you (?:personally )?(?:check|verify)|"
        r"how did you know|what did you check|who took|were you the one who took)\b"
        r".*\b(?:photo|photograph|original|authentic)\b"
    ),
    "objection_account": re.compile(
        r"^(?:who|did anyone|did (?:he|she))\b.*\b(?:object|objected|oppose|ask|asked)\b"
        r".*\b(?:comparison|archive letter)\b"
    ),
}
_ABOUT_PERSON = re.compile(
    r"^(?:what (?:do you (?:(?:think|make) of|know about)|can you tell me about|concerns you about)|"
    r"(?:can you |could you )?tell me about|how do you know|who is|what is your relationship (?:with|to))\b"
)
_ABOUT_SELF = re.compile(
    r"^(?:who are you|introduce yourself|what brings you|why are you here|what (?:do you do|"
    r"are you responsible for|is your role|are your responsibilities))\b"
)
_CAMERA_QUESTION = re.compile(r"^(?:did you (?:personally )?take|who took)\b.*\b(?:photo|photograph)\b")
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
                       and _CLAIM_QUESTIONS[line.id].search(question)]
    if len(matching_claims) == 1:
        return DialogueSegment(kind="claim", id=matching_claims[0])
    if _ABOUT_PERSON.search(question):
        subjects = [person.id for person in people.values() if person.id != context.character.id
                    and any(re.search(rf"\b{re.escape(part)}\b", question)
                            for part in person.name.casefold().split())]
        if len(subjects) == 1:
            subject = subjects[0]
            return DialogueSegment(kind="fact", id=(f"relationship_{subject}" if subject in context.relationships
                                                    else f"role_{subject}"))
    if _ABOUT_SELF.search(question):
        return DialogueSegment(kind="fact", id="introduction")
    if _CAMERA_QUESTION.search(question):
        own_photo = [fact.id for fact in context.conversation_facts
                     if fact.text.casefold().startswith("i took") and "photograph" in fact.text.casefold()]
        if len(own_photo) == 1:
            return DialogueSegment(kind="fact", id=own_photo[0])
    return None


def is_deflection(context: SuspectContext, decision: SuspectDecision) -> bool:
    if any(segment.kind != "phrase" for segment in decision.segments):
        return False
    return (any(segment.id == "deflect" for segment in decision.segments)
            or any(phrase.id == "deflect" and phrase.text == decision.wording for phrase in context.phrases)
            or bool(decision.wording and _DEFLECTION.search(decision.wording)))
