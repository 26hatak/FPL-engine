"""The website loads its tab icon and header logo from assets/brand/ (drawn by src/make_logo.py).
A missing or wrongly sized file would break the page or blur the profile picture."""
from pathlib import Path

from PIL import Image

BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"


def test_brand_files_exist_with_expected_sizes():
    assert Image.open(BRAND / "profile.png").size == (1080, 1080)   # Instagram/TikTok upload
    assert Image.open(BRAND / "icon.png").size == (256, 256)        # browser tab
    w, h = Image.open(BRAND / "logo_header.png").size
    assert h == 128 and w > 2 * h                                    # wide lockup for st.logo


def test_icon_has_transparent_corners():
    """The tab icon is a disc; its corners must be see-through, not a navy square."""
    icon = Image.open(BRAND / "icon.png").convert("RGBA")
    assert icon.getpixel((0, 0))[3] == 0
    assert icon.getpixel((128, 128))[3] == 255
