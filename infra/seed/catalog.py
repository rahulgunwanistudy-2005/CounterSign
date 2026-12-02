"""Demo creators and their products. The people and shops are invented."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SeedProduct:
    id: str
    title: str
    description: str
    unit_amount: int
    filename: str
    pages: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class SeedCreator:
    id: str
    handle: str
    name: str
    bio: str
    refund_policy_text: str
    window_days: int
    auto_limit: int
    refund_on_early_fraud_warning: bool
    products: tuple[SeedProduct, ...]


CATALOG = (
    SeedCreator(
        id="cr_meera",
        handle="meera-prints",
        name="Meera Iyer",
        bio="Printable planners and study sheets for people who think on paper.",
        refund_policy_text=(
            "Full refund within 14 days if the file has not been opened. "
            "Opened files are refunded only if they are faulty."
        ),
        window_days=14,
        auto_limit=10_000,
        refund_on_early_fraud_warning=True,
        products=(
            SeedProduct(
                "pr_exam_planner",
                "Exam Season Planner",
                "A 12 week revision planner with weekly targets, a mistake log and a "
                "one page formula sheet template. PDF, A4.",
                1900,
                "exam-season-planner.pdf",
                (
                    (
                        "Start here",
                        "Pick your exam date and count back twelve weeks. Write the date on the "
                        "cover. Each week has one target per subject. If a target does not fit in "
                        "a sentence, split it.",
                    ),
                    (
                        "Weekly sheet",
                        "List three topics to learn, two to review and one to leave alone. At the "
                        "end of the week, mark each one done, moved or dropped. Moved topics go to "
                        "the top of next week.",
                    ),
                    (
                        "Mistake log",
                        "For every wrong answer, write the question, what you thought, what was "
                        "true and how you will spot it next time. Read the log before each mock.",
                    ),
                    (
                        "Formula sheet",
                        "One page per subject. Write only what you forgot this week. Rewrite it "
                        "from memory every Sunday and compare.",
                    ),
                ),
            ),
            SeedProduct(
                "pr_reading_log",
                "Slow Reading Log",
                "Forty log pages for books you want to remember, with prompts for quotes, "
                "arguments and open questions. PDF, A5.",
                900,
                "slow-reading-log.pdf",
                (
                    (
                        "How to use this log",
                        "Use one page per chapter. Write the claim the chapter makes in your own "
                        "words before you write what you think of it.",
                    ),
                    (
                        "Chapter page",
                        "Claim. Best evidence. Weakest step. One quote with its page number. One "
                        "question to carry into the next chapter.",
                    ),
                ),
            ),
        ),
    ),
    SeedCreator(
        id="cr_tomas",
        handle="tomas-loops",
        name="Tomas Reyes",
        bio="Field notes and session guides for home recording.",
        refund_policy_text=(
            "Full refund within 7 days if the file has not been opened. Ask first if you are "
            "unsure a guide fits your setup."
        ),
        window_days=7,
        auto_limit=5_000,
        refund_on_early_fraud_warning=False,
        products=(
            SeedProduct(
                "pr_room_notes",
                "Small Room Recording Notes",
                "Mic placement, reflection control and a one hour setup checklist for bedrooms "
                "and closets. PDF.",
                2400,
                "small-room-recording-notes.pdf",
                (
                    (
                        "Find the quiet corner",
                        "Clap once in each corner and listen for flutter. Record thirty seconds of "
                        "silence in the two best corners and compare the noise floor.",
                    ),
                    (
                        "Mic placement",
                        "Start a hand span from the source and off axis by a third. Move in small "
                        "steps and label every take with the distance.",
                    ),
                    (
                        "One hour checklist",
                        "Ten minutes for the room, ten for levels, thirty for takes and ten for "
                        "backups. Stop when the hour ends.",
                    ),
                ),
            ),
            SeedProduct(
                "pr_mix_sheet",
                "First Mix Worksheet",
                "A printable worksheet that walks through balance, panning and level checks "
                "for a first mix. PDF.",
                1200,
                "first-mix-worksheet.pdf",
                (
                    (
                        "Balance first",
                        "Set every fader to zero. Bring up the vocal, then the part that matters "
                        "most next to it. Write each level down before touching anything else.",
                    ),
                    (
                        "Check three ways",
                        "Listen on headphones, on a phone speaker and from the next room. Note one "
                        "change from each and make only those three.",
                    ),
                ),
            ),
        ),
    ),
    SeedCreator(
        id="cr_anouk",
        handle="anouk-knits",
        name="Anouk Laurent",
        bio="Knitting patterns with every row written out.",
        refund_policy_text=(
            "Full refund within 14 days if the pattern has not been opened. Pattern corrections "
            "are free for life."
        ),
        window_days=14,
        auto_limit=8_000,
        refund_on_early_fraud_warning=True,
        products=(
            SeedProduct(
                "pr_harbour_scarf",
                "Harbour Scarf Pattern",
                "A textured scarf pattern for worsted yarn with charts, row counts and finishing "
                "notes. PDF.",
                800,
                "harbour-scarf-pattern.pdf",
                (
                    (
                        "Materials",
                        "Two skeins of worsted yarn, 5 mm needles and one stitch marker. Gauge is "
                        "18 stitches over 10 cm in pattern.",
                    ),
                    (
                        "Body",
                        "Cast on 42. Rows 1 to 4: slip one, knit to end. Row 5: slip one, knit 2, "
                        "purl 2 to the last three stitches, knit 3. Repeat rows 2 to 5 until the "
                        "scarf measures 150 cm.",
                    ),
                    (
                        "Finishing",
                        "Bind off loosely in pattern. Wet block to 24 by 155 cm and leave flat "
                        "until dry.",
                    ),
                ),
            ),
        ),
    ),
)
