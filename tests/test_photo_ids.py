"""photo ids: stable ordinals in sorted order of the original name, restyle suffixes kept, private map required"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
pi = pytest.importorskip("photo_ids")

# synthetic camera-style names, built from pieces so this file holds no real pattern
CAM = "IM" + "G_"
PX = "PX" + "L_"
A, B, C = f"{CAM}0001", f"{CAM}0002", f"{PX}20210101_120000000"


def test_split_name_separates_folder_suffix_and_extension():
    assert pi.split_name(f"d0.45/{A}-s1798496667.png") == ("d0.45/", A, "-s1798496667", ".png")
    assert pi.split_name(f"{C}-f019-lift-s1798496667.png")[1:] == (C, "-f019-lift-s1798496667", ".png")
    assert pi.split_name(f"{C}.PORTRAIT.jpg")[1:] == (f"{C}.PORTRAIT", "", ".jpg")
    assert pi.split_name("noextension")[1:] == ("noextension", "", "")


def test_ids_follow_sorted_order_of_the_original_names():
    ids = pi.PhotoIds.assign_sorted([C, B, A, A])
    assert [ids.photos[k] for k in sorted(ids.photos)] == ["photo-0001", "photo-0002", "photo-0003"]
    assert ids.photos[A] == "photo-0001" and ids.photos[C] == "photo-0003"


def test_original_and_restyle_share_an_id_and_keep_their_suffix():
    ids = pi.PhotoIds.assign_sorted([A, B])
    assert ids.name(f"{A}.jpg") == "photo-0001.jpg"
    assert ids.name(f"d0.45-id/{A}-s1798496667.png") == "d0.45-id/photo-0001-s1798496667.png"
    assert not ids.dirty


def test_generated_names_are_kept_and_sample_render_timestamps_are_dropped():
    ids = pi.PhotoIds.assign_sorted([A])
    assert ids.name("cat-front.png") == "cat-front.png"
    render = "buddy-lora-x-v0.3_e000001_00_" + "202611" "25122129" + "_" + "1798496666.png"
    assert ids.name(render) == "buddy-lora-x-v0.3_e000001_00_s1798496666.png"
    assert pi.leaks(render) and not pi.leaks(ids.name(render))


def test_text_replaces_longest_name_first_and_respects_boundaries():
    ids = pi.PhotoIds.assign_sorted([A, f"{A}~2", B])
    out = ids.text(f"see {A}~2 and {A}.jpg, not {A}9 or x{B}")
    assert out == f"see {ids.photos[A + '~2']} and {ids.photos[A]}.jpg, not {A}9 or x{B}"


def test_unknown_name_gets_the_next_id_and_marks_the_map_dirty():
    ids = pi.PhotoIds.assign_sorted([A, B])
    assert ids.name(f"{C}.png") == "photo-0003.png" and ids.dirty
    assert ids.text(C) == "photo-0003"


def test_row_scrubs_files_prompt_reply_and_labels():
    ids = pi.PhotoIds.assign_sorted([A, B])
    r = ids.row({"files": [f"{A}.jpg", f"{B}.jpg"], "prompt": f"look at {A}", "reply": json.dumps([{"note": f"{B}.jpg is blurry"}]), "labels": ["PHOTO 1"], "n": 3})
    s = json.dumps(r)
    assert not pi.leaks(s) and r["files"] == ["photo-0001.jpg", "photo-0002.jpg"] and r["n"] == 3 and "photo-0002.jpg is blurry" in s


def test_map_round_trip_and_missing_map_is_an_error(tmp_path, monkeypatch):
    ids = pi.PhotoIds.assign_sorted([A, B])
    p = tmp_path / "map.json"
    ids.save(p)
    assert pi.PhotoIds.load(p).photos == ids.photos
    monkeypatch.delenv("PHOTO_ID_MAP", raising=False)
    with pytest.raises(SystemExit):
        pi.PhotoIds.load()
    p.write_text(json.dumps({"version": 99, "photos": {}}))
    with pytest.raises(SystemExit):
        pi.PhotoIds.load(p)


def test_bases_in_finds_names_in_free_text():
    assert pi.bases_in(f"the file {A}.jpg. and {C}-s1798496667.png, ok") == {A, C}
    assert pi.bases_in("cat-front.png and nothing else") == set()
