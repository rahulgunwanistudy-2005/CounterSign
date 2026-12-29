import io
import zipfile

import pytest

from infra import specimens as s
from packages.inspection.inspect import Limits, Role, inspect
from packages.listing.units import Unit

pytestmark = pytest.mark.unit


def total(content: bytes, unit: Unit, name: str = "pack.zip") -> int:
    return inspect(name, content).total(unit).amount


def canva_pdf(count: int) -> bytes:
    return s.pdf(links=[s.template_link("canva", i) for i in range(count)])


def test_counts_template_links_inside_a_pdf() -> None:
    result = inspect("access.pdf", canva_pdf(12))
    assert result.total(Unit.TEMPLATE).amount == 12
    assert result.total(Unit.TEMPLATE).reading == "template files and template links"
    assert result.total(Unit.PAGE).amount == 13


def test_links_printed_as_text_count_too() -> None:
    links = [s.template_link("notion", i) for i in range(4)]
    assert total(s.pdf(links=links, text_links=True), Unit.TEMPLATE, "links.pdf") == 4


def test_the_same_link_twice_counts_once() -> None:
    link = s.template_link("canva", 1)
    other_form = link.replace("/view?", "/edit?")
    assert total(s.pdf(links=[link, link, other_form]), Unit.TEMPLATE, "a.pdf") == 1


def test_copies_of_a_file_count_once() -> None:
    pack = s.zip_of({"a.psd": s.psd("x"), "b.psd": s.psd("x"), "c.psd": s.psd("y")})
    result = inspect("pack.zip", pack)
    assert result.total(Unit.TEMPLATE).amount == 2
    assert [i.role for i in result.items].count(Role.DUPLICATE) == 1


def test_a_renamed_file_does_not_count() -> None:
    pack = s.zip_of({"real.psd": s.psd("a"), "fake.psd": b"just some text"})
    result = inspect("pack.zip", pack)
    assert result.total(Unit.TEMPLATE).amount == 1
    fake = next(i for i in result.items if i.path == "fake.psd")
    assert fake.role is Role.MISMATCH


def test_system_files_and_empty_files_do_not_count() -> None:
    pack = s.zip_of(
        {"__MACOSX/._a.psd": s.psd("a"), ".DS_Store": b"x", "empty.psd": b"", "a.psd": s.psd("a")}
    )
    assert total(pack, Unit.FILE) == 1


def test_nested_archives_are_opened() -> None:
    inner = s.zip_of({f"lut{i}.cube": s.cube(f"l{i}") for i in range(5)})
    assert total(s.zip_of({"inner.zip": inner, "x.cube": s.cube("x")}), Unit.LUT) == 6


def test_a_broken_lut_does_not_count() -> None:
    assert total(s.zip_of({"a.cube": s.cube("a"), "b.cube": b"hello"}), Unit.LUT) == 1


def test_playing_time_from_video_and_audio_headers() -> None:
    pack = s.zip_of({"1.mp4": s.mp4(600), "2.mp4": s.mp4(1200.4), "beat.wav": s.wav(3)})
    result = inspect("course.zip", pack)
    assert result.total(Unit.VIDEO).amount == 2
    assert result.total(Unit.TRACK).amount == 1
    assert result.total(Unit.RUNTIME).amount == 1803


def test_slides_pages_and_rows() -> None:
    pack = s.zip_of(
        {"deck.pptx": s.pptx(24), "guide.docx": s.docx(30), "leads.csv": s.csv_rows(250)}
    )
    result = inspect("pack.zip", pack)
    assert result.total(Unit.SLIDE).amount == 24
    assert result.total(Unit.PAGE).amount == 30
    assert result.total(Unit.ROW).amount == 250
    # One design per page or slide is the reading kinder to the creator: 24 slides and 30 pages.
    assert result.total(Unit.TEMPLATE).amount == 54


def test_svg_sprites_count_each_icon() -> None:
    assert total(s.svg("sprite", symbols=40), Unit.ICON, "icons.svg") == 40


def test_mockups_count_layered_files_before_previews() -> None:
    pack = s.zip_of({"a.psd": s.psd("a"), "b.psd": s.psd("b"), "a.jpg": s.jpeg("a")})
    assert total(pack, Unit.MOCKUP) == 2
    previews_only = s.zip_of({"a.jpg": s.jpeg("a"), "b.png": s.png("b")})
    assert total(previews_only, Unit.MOCKUP) == 2


def test_readme_links_count_but_the_readme_itself_does_not() -> None:
    pack = s.zip_of({"Read me.pdf": canva_pdf(3)})
    result = inspect("pack.zip", pack)
    assert result.total(Unit.TEMPLATE).amount == 3
    assert result.total(Unit.PAGE).amount == 0


def test_an_unopenable_archive_marks_everything_unmeasured() -> None:
    result = inspect("pack.zip", s.zip_of({"more.rar": b"Rar!\x1a\x07\x00rest"}))
    assert not result.complete
    assert result.total(Unit.TEMPLATE).unmeasured == 1
    assert not result.empty


def test_only_junk_is_an_empty_delivery() -> None:
    assert inspect("pack.zip", s.zip_of({".DS_Store": b"x"})).empty
    assert inspect("pack.zip", b"").empty


def test_a_zip_bomb_is_not_opened() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("bomb.psd", b"8BPS" + bytes(50_000_000))
    result = inspect("bomb.zip", buffer.getvalue())
    assert not result.complete
    assert "compressed suspiciously well" in result.problems[0]


def test_too_many_files_stops_reading() -> None:
    pack = s.zip_of({f"{i}.cube": s.cube(str(i)) for i in range(30)})
    result = inspect("pack.zip", pack, Limits(max_entries=10))
    assert not result.complete


def test_archives_nested_too_deep_are_not_opened() -> None:
    nested = s.cube("deep")
    for level in range(5):
        nested = s.zip_of({f"level{level}.zip" if level else "x.cube": nested})
    assert not inspect("pack.zip", nested).complete


def test_same_bytes_same_answer() -> None:
    pack = s.zip_of({"a.psd": s.psd("a"), "links.pdf": canva_pdf(5)})
    assert inspect("p.zip", pack).to_json() == inspect("p.zip", pack).to_json()
