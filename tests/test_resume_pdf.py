from PIL import Image

from bot import RESUME_COPY, RESUME_FIELDS, build_resume_pdf


def sample_data():
    data = {key: "Test value" for key in RESUME_FIELDS}
    data.update({
        "full_name": "Azat Testov Example",
        "birth_year": "1998",
        "birth_place": "Tashkent",
        "nationality": "Uzbek",
        "party_affiliation": "None",
        "education": "Higher",
        "graduated": "Tashkent State University",
        "specialization": "Computer science",
        "academic_degree": "None",
        "academic_title": "None",
        "foreign_languages": "Uzbek, Russian, English",
        "current_address_position": "Tashkent, developer",
        "state_awards": "None",
        "elected_membership": "None",
        "work_history": "2020–2022, Example LLC, specialist\n2022–present, Example Tech, developer",
        "father_name": "Father Testov",
        "father_birth": "1970, Tashkent",
        "father_work": "Company, engineer",
        "father_home": "Tashkent",
        "mother_name": "Mother Testova",
        "mother_birth": "1972, Tashkent",
        "mother_work": "School, teacher",
        "mother_home": "Tashkent",
        "older_brother_name": "Brother Testov",
        "older_brother_birth": "1994, Tashkent",
        "older_brother_work": "Company, manager",
        "older_brother_home": "Tashkent",
        "younger_brother_name": "Younger Testov",
        "younger_brother_birth": "2002, Tashkent",
        "younger_brother_work": "Student",
        "younger_brother_home": "Tashkent",
    })
    return data


def test_official_document_has_complete_localized_prompts():
    assert len(RESUME_COPY["uz"]["prompts"]) == len(RESUME_FIELDS)
    assert len(RESUME_COPY["ru"]["prompts"]) == len(RESUME_FIELDS)
    assert len(RESUME_COPY["en"]["prompts"]) == len(RESUME_FIELDS)
    assert all(len(RESUME_COPY[lang]["relations"]) == 4 for lang in ("uz", "ru", "en"))


def test_official_information_pdf_created_in_all_three_languages(tmp_path):
    for lang in ("uz", "ru", "en"):
        output = tmp_path / f"official_{lang}.pdf"
        build_resume_pdf(sample_data(), None, output, lang)
        assert output.is_file()
        assert output.stat().st_size > 500
        assert output.read_bytes().startswith(b"%PDF-")


def test_official_information_pdf_accepts_photo_and_cleans_temporary_crop(tmp_path):
    photo = tmp_path / "portrait.png"
    Image.new("RGB", (800, 1200), "white").save(photo)
    output = tmp_path / "official_with_photo.pdf"

    build_resume_pdf(sample_data(), photo, output, "uz", "@juklep24_bot — sifatli xizmat!")

    assert output.is_file()
    assert output.read_bytes().startswith(b"%PDF-")
    assert not (tmp_path / "official_with_photo_photo.jpg").exists()
