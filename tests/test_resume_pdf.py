from pathlib import Path

from bot import build_resume_pdf


def test_resume_pdf_is_created_without_photo(tmp_path):
    output = tmp_path / "resume.pdf"
    data = {
        "full_name": "Azat Test",
        "phone": "901234567",
        "birth_date": "01.02.1998",
        "email": "test@example.com",
        "location": "Tashkent",
        "role": "Python developer",
        "experience": "One year",
        "education": "University",
        "skills": "Python, SQL",
        "languages": "Uzbek, English",
        "additional": "—",
    }

    build_resume_pdf(data, None, output, "uz", "@juklep24_bot — sifatli xizmat!")

    assert output.is_file()
    assert output.stat().st_size > 500
    assert output.read_bytes().startswith(b"%PDF-")


def test_resume_pdf_is_created_with_photo(tmp_path):
    from PIL import Image

    photo = tmp_path / "profile.png"
    Image.new("RGB", (200, 240), "white").save(photo)
    output = tmp_path / "resume_with_photo.pdf"

    build_resume_pdf({"full_name": "Test User", "role": "Engineer"}, photo, output, "en")

    assert output.is_file()
    assert output.stat().st_size > 500
    assert output.read_bytes().startswith(b"%PDF-")
