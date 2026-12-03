import pytest

from make_fixtures_ai import jpeg_with_c2pa, jpeg_with_xmp, jumbf_c2pa, png_with_c2pa, xmp_packet
from rulegate_gr import scan
from rulegate_gr.data import provenance

# (fixture site, expected T2 status) — ground truth
CASES = [
    ("t2_no_images", "pass"),
    ("t2_plain_image", "pass"),
    ("t2_c2pa_ai_unlabeled", "warn"),
    ("t2_c2pa_ai_labeled", "pass"),
    ("t2_iptc_ai_unlabeled", "warn"),
    ("t2_c2pa_camera", "pass"),
    ("t2_png_c2pa_ai_unlabeled", "warn"),
    ("t2_tiny_icon_ignored", "pass"),
    ("t2_article_about_ai", "warn"),
]


def _scan(server, site, settle=400):
    return scan(f"{server}/{site}/", settle_ms=settle, stub_external=True, interact=False)


@pytest.mark.parametrize("site,expected", CASES)
def test_t2_fixtures(local_server, site, expected):
    assert _scan(local_server, site).result("T2") == expected


def test_t2_warning_never_blocks(local_server):
    rep = _scan(local_server, "t2_c2pa_ai_unlabeled")
    assert rep.result("T2") == "warn" and not rep.blockers


def test_t2_finding_detail(local_server):
    (f,) = _scan(local_server, "t2_c2pa_ai_unlabeled").get("T2").findings
    assert f.detail["c2pa"] is True and f.detail["ai"] is True and f.detail["labelled"] is False
    assert f.detail["digital_source_type"] == "trainedAlgorithmicMedia"
    assert f.detail["format"] == "jpeg"


def test_t2_iptc_detail(local_server):
    (f,) = _scan(local_server, "t2_iptc_ai_unlabeled").get("T2").findings
    assert f.detail["c2pa"] is False and f.detail["ai"] is True
    assert "IPTC/XMP" in f.message


def test_t2_camera_provenance_is_reported_not_flagged(local_server):
    r = _scan(local_server, "t2_c2pa_camera").get("T2")
    (f,) = r.findings
    assert f.detail["digital_source_type"] == "digitalCapture" and f.detail["ai"] is False
    assert "όχι AI" in f.message


def test_t2_counts_checked_images(local_server):
    rep = _scan(local_server, "t2_plain_image")
    assert rep.meta["images_checked"] == 1
    assert rep.get("T2").findings[0].detail["images_checked"] == 1


# ---- provenance parser unit tests (no browser)

# minimal JPEG / PNG skeletons: enough structure for the segment/chunk walkers
JPEG = b"\xff\xd8" + b"\xff\xdb\x00\x04\x00\x00" + b"\xff\xda\x00\x02" + b"\x00" * 8 + b"\xff\xd9"
PNG = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + b"\x00" * 13 + b"\x00" * 4
       + b"\x00\x00\x00\x00IEND" + b"\xaeB`\x82")


def test_inspect_plain():
    assert provenance.inspect(JPEG) == {"format": "jpeg", "c2pa": False, "xmp": False,
                                        "digital_source_type": None, "ai": False}
    assert provenance.inspect(b"GIF89a")["format"] == "unknown"


def test_inspect_c2pa_ai_jpeg():
    r = provenance.inspect(jpeg_with_c2pa(JPEG, jumbf_c2pa("trainedAlgorithmicMedia")))
    assert r["format"] == "jpeg" and r["c2pa"] and r["ai"]
    assert r["digital_source_type"] == "trainedAlgorithmicMedia"


def test_inspect_c2pa_camera_jpeg():
    r = provenance.inspect(jpeg_with_c2pa(JPEG, jumbf_c2pa("digitalCapture")))
    assert r["c2pa"] and not r["ai"] and r["digital_source_type"] == "digitalCapture"


def test_inspect_xmp_iptc_jpeg():
    r = provenance.inspect(jpeg_with_xmp(JPEG, xmp_packet("compositeWithTrainedAlgorithmicMedia")))
    assert r["xmp"] and not r["c2pa"] and r["ai"]


def test_inspect_png_c2pa():
    r = provenance.inspect(png_with_c2pa(PNG, jumbf_c2pa("algorithmicMedia")))
    assert r["format"] == "png" and r["c2pa"] and r["ai"]


def test_c2pa_wins_over_xmp():
    data = jpeg_with_xmp(jpeg_with_c2pa(JPEG, jumbf_c2pa("digitalCapture")), xmp_packet("trainedAlgorithmicMedia"))
    r = provenance.inspect(data)
    assert r["digital_source_type"] == "digitalCapture" and not r["ai"]


@pytest.mark.parametrize("dst,ai", [
    ("trainedAlgorithmicMedia", True), ("compositeWithTrainedAlgorithmicMedia", True),
    ("algorithmicMedia", True), ("compositeSynthetic", True),
    ("digitalCapture", False), ("positiveFilm", False), ("digitalCreation", False),
])
def test_ai_source_types(dst, ai):
    assert (dst in provenance.AI_SOURCE_TYPES) is ai
