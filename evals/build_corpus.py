"""Writes the four harbour manuals and the PDFs in evals/corpus. The other files are hand-written.

The manuals share one structure and differ only in their values. That is deliberate: a search
that finds the right topic can still return the wrong harbour.
"""

import re
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

CORPUS = Path(__file__).parent / "corpus"

HARBOURS = {
    "skarholm": dict(
        name="Skarholm", founded=1887, berths=14, depth="7.5", gauge="TG-114", open="05:30", close="22:00",
        line="42 mm polyester", crane="Liebmann LHC-40", swl=40, wind=16, fuel="Marlow Fuels", boom="B-7",
        channel=12, backup=74, storm=48, wave="3.5", month="March", inspector="Norsk Lift Survey",
        badge="grey", days=21, fee="2.80", free=3, master="Ingrid Voll", quirk="A sandbar moves across the "
        "eastern approach each winter, so the pilot must check the latest sounding before every entry.",
    ),
    "eastmere": dict(
        name="Eastmere", founded=1921, berths=9, depth="5.2", gauge="TG-208", open="06:00", close="20:30",
        line="36 mm nylon", crane="Corvane P25", swl=25, wind=14, fuel="Tidewell Supply", boom="B-3",
        channel=14, backup=71, storm=36, wave="2.8", month="May", inspector="Harrow Engineering",
        badge="green", days=14, fee="2.15", free=2, master="Tomas Reyl", quirk="The harbour dries out along "
        "the north wall at low water, so flat-bottomed craft are the only vessels allowed to lie there.",
    ),
    "northpoint": dict(
        name="Northpoint", founded=1954, berths=22, depth="11.0", gauge="TG-317", open="00:00", close="24:00",
        line="56 mm polyester", crane="Liebmann LHC-65", swl=65, wind=18, fuel="Marlow Fuels", boom="B-12",
        channel=9, backup=72, storm=60, wave="4.2", month="September", inspector="Norsk Lift Survey",
        badge="red", days=30, fee="4.60", free=5, master="Adaeze Okoro", quirk="Ice can form on the ladders "
        "from November to April, so crews must carry cleats and grit during those months.",
    ),
    "calder-bay": dict(
        name="Calder Bay", founded=1903, berths=11, depth="6.4", gauge="TG-422", open="05:00", close="21:00",
        line="40 mm polypropylene", crane="Corvane P30", swl=30, wind=15, fuel="Pell Marine", boom="B-5",
        channel=11, backup=77, storm=42, wave="3.1", month="June", inspector="Harrow Engineering",
        badge="blue", days=10, fee="2.40", free=4, master="Wren Halloran", quirk="A protected seal colony uses "
        "the southern slipway, so engines stay below 4 knots within 200 metres of it.",
    ),
}  # fmt: skip

MANUAL = """# {name} Harbour Operations Manual

## Overview

{name} Harbour opened in {founded} and has {berths} berths. The minimum depth in the main basin is {depth} metres at the lowest predicted tide. This manual covers daily operations at {name} only. Each of the four harbours in the group keeps its own manual, and their limits are different, so staff who move between sites must read the local manual before their first shift. {quirk}

## Opening hours and tide readings

The control room at {name} is staffed from {open} to {close} every day of the year. The duty officer reads the tide gauge, {gauge}, at the start of the shift and every two hours after that. A reading that differs from the prediction by more than 30 centimetres is reported to the harbour master at once, because it often means that a surge is on its way or that the sensor is fouled with weed.

## Mooring

Vessels at {name} moor with at least four lines. The harbour supplies {line} rope, and visiting crews may use their own only if it is of equal strength. Lines are checked at each change of tide. A line with more than one broken strand is taken out of use and cut in half, so that nobody puts it back into service by mistake. Rafting two vessels side by side needs permission from the duty officer.

## Crane and lifting

Cargo at {name} is handled by one {crane} crane with a safe working load of {swl} tonnes. Lifting stops when the wind reaches {wind} metres per second, measured at the jib head and not at ground level. The operator, not the shipper, decides whether a lift is safe. Lifts above 80 percent of the safe working load need a written plan and a second person whose only job is to watch the load.

## Fuel and pollution

Fuel at {name} is delivered by {fuel} on weekday mornings. Nobody may refuel a vessel while passengers are on board. If fuel reaches the water, the crew closes the valve, raises the alarm and places boom {boom} around the spill before doing anything else. Detergent is never used to break up a slick, because it carries the oil down to the sea bed and makes the harm last longer.

## Radio and emergencies

{name} control listens on VHF channel {channel}. If that channel is blocked, crews switch to channel {backup}. In an emergency the caller gives the position first, then the nature of the problem, then the number of people involved, because a call that is cut short after the position can still be answered. The rescue boat should leave its berth within eight minutes of a call.

## Storm procedure

The harbour master closes {name} when waves at the entrance are forecast to exceed {wave} metres. Preparation starts {storm} hours before the expected arrival of the storm. Loose cargo is lashed first, then the crane jib is lowered and pinned, then mooring lines are doubled. The entrance stays closed until two readings, taken an hour apart, are both below the limit.

## Inspections

The crane at {name} is inspected every {month} by {inspector}. Ladders, fenders and lifebuoys are checked by harbour staff on the first Monday of each month. A failed item is tagged and locked the same day. Inspection records are kept for seven years, and the most recent crane certificate is displayed in the control room where any skipper may ask to see it.

## Access and badges

Everyone who works at {name} wears a {badge} badge. A contractor's badge is valid for {days} days and is then returned, even if the work is not finished. Visitors are escorted at all times on the quay. A lost badge is reported before the end of the shift, so that it can be cancelled. Lending a badge to another person leads to a disciplinary meeting.

## Fees

Berthing at {name} costs {fee} crowns per metre of vessel length per night. The first {free} hours are free for vessels that only load or unload. Fees are doubled for a vessel that stays after it was asked to leave. Research vessels and rescue craft pay nothing. Invoices are sent at the end of the month and are due within 30 days.

## Responsibilities

The harbour master at {name} is {master}, who is responsible for safety, staffing and the closing of the harbour. The duty officer acts for the harbour master at night. Changes to this manual are proposed in writing and take effect only after the harbour master signs them. Suggestions from crews are welcome and are read at the monthly safety meeting.
"""


def pdf(source: Path, target: Path) -> None:
    """Every second-level heading starts a new page, so page numbers are predictable."""
    styles = getSampleStyleSheet()
    story: list[object] = []
    for block in re.split(r"\n\s*\n", source.read_text(encoding="utf-8")):
        if block.startswith("## "):
            story += [PageBreak(), Paragraph(block[3:], styles["Heading1"])]
        elif block.startswith("# "):
            story.append(Paragraph(block[2:], styles["Title"]))
        elif block.strip():
            story += [Paragraph(block.replace("\n", " "), styles["BodyText"]), Spacer(1, 6)]
    SimpleDocTemplate(str(target), pagesize=A4, invariant=1).build(story)


if __name__ == "__main__":
    for key, values in HARBOURS.items():
        path = CORPUS / f"{key}-manual.md"
        path.write_text(MANUAL.format(**values), encoding="utf-8", newline="\n")
    for source in (CORPUS / "pdf-sources").glob("*.md"):
        pdf(source, CORPUS / f"{source.stem}.pdf")
