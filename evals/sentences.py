"""Listing sentences with the countable promises a careful person would read in them.

Written after the reader was frozen at commit 33409ce, in the voice of creator listings, and run
once. A promise is (unit, amount). An empty tuple means the sentence promises nothing countable.
"""

T, P, L, F, IC, IM, M, PG, S, TR, V, R, RT = (
    "template",
    "preset",
    "lut",
    "font",
    "icon",
    "image",
    "mockup",
    "page",
    "slide",
    "track",
    "video",
    "row",
    "runtime",
)

SENTENCES: list[tuple[str, tuple[tuple[str, int], ...]]] = [
    # Plain promises
    ("50 Canva templates for coaches", ((T, 50),)),
    ("Get 120 Lightroom presets", ((P, 120),)),
    ("30 cinematic LUTs for Sony and Canon footage", ((L, 30),)),
    ("Includes 12 display fonts", ((F, 12),)),
    ("2,500 vector icons in 6 styles", ((IC, 2500),)),
    ("A 40 page ebook on GST basics", ((PG, 40),)),
    ("80 slides, fully editable", ((S, 80),)),
    ("25 royalty-free tracks for reels", ((TR, 25),)),
    ("15 video lessons with practice files", ((V, 15),)),
    ("5,000 email leads from Indian startups", ((R, 5000),)),
    ("10 t-shirt mockups", ((M, 10),)),
    ("100 stock photos of Indian weddings", ((IM, 100),)),
    ("Over 4 hours of video content", ((RT, 14_400),)),
    ("2 hours 30 minutes of lessons", ((RT, 9000),)),
    ("45 min of guided meditation audio", ((RT, 2700),)),
    # Number forms
    ("Fifteen wedding invitation templates", ((T, 15),)),
    ("A dozen Procreate brushes and 8 fonts", ((F, 8),)),
    ("1,00,000 verified contacts", ((R, 100_000),)),
    ("10K+ hand-picked icons", ((IC, 10_000),)),
    ("Two hundred story templates", ((T, 200),)),
    ("150+ premium presets", ((P, 150),)),
    ("Bundle of 3 courses: 24 videos", ((V, 24),)),
    ("Pack: 18 LUTs", ((L, 18),)),
    ("60-page planner", ((PG, 60),)),
    ("a 12-slide pitch deck", ((S, 12),)),
    # Traps: nothing countable
    ("Only ₹499 today, was ₹1,999", ()),
    ("Updated for 2026", ()),
    ("Works in 4K and 1080p timelines", ()),
    ("Save up to 70% of your editing time", ()),
    ("Reply within 24 hours on WhatsApp", ()),
    ("Rated 4.8 by 3,000 happy buyers", ()),
    ("16:9 and 9:16 formats", ()),
    ("Each template uses 3 fonts", ()),
    ("Requires 2 GB of free space", ()),
    ("Fonts not included", ()),
    ("Compatible with 3 apps", ()),
    ("Lifetime access, instant download", ()),
    ("Join 10,000+ creators who use our templates", ()),
    ("Takes 5 minutes to set up", ()),
    ("Valid for 1 year of updates", ()),
    ("Step 3: duplicate the template", ()),
    ("Use code SAVE20 at checkout", ()),
    ("Version 2.1 with new colours", ()),
    ("Made by a team of 4 designers in Jaipur", ()),
    ("Free for the first 100 buyers", ()),
    # Mixed
    ("40 Canva templates, each with 2 colour options", ((T, 40),)),
    ("12 lessons, 3 hours of video, 20 practice sheets", ((V, 12), (RT, 10_800))),
    ("Now 30% off: 60 presets for travel photos", ((P, 60),)),
    ("Get 25 fonts (Was ₹2,999)", ((F, 25),)),
    ("Bonus: 10 extra templates", ((T, 10),)),
]
