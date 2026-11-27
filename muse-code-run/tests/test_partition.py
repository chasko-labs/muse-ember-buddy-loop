import json

import pytest

import partition


def touch(root, *names):
    for n in names:
        p = root / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")


def test_list_ids_is_sorted_recursive_posix_and_filters_extensions(tmp_path):
    touch(tmp_path, "b.png", "a.JPG", "sub/c.webp", "sub/deep/d.jpeg", "notes.txt", "sub/e.gif")
    assert partition.list_ids(tmp_path) == ["a.JPG", "b.png", "sub/c.webp", "sub/deep/d.jpeg"]


@pytest.mark.parametrize("total,shards", [(0, 4), (1, 4), (7, 3), (16, 16), (1752, 16), (100, 7), (5, 8)])
def test_split_is_balanced_complete_ordered_and_disjoint(total, shards):
    ids = [f"p{i:04d}.png" for i in range(total)]
    out = partition.split(ids, shards)
    assert list(out) == [str(i) for i in range(shards)]
    sizes = [len(v) for v in out.values()]
    assert max(sizes) - min(sizes) <= 1 and sum(sizes) == total
    assert [i for v in out.values() for i in v] == ids


def test_main_writes_the_manifest_in_runs(tmp_path, monkeypatch, capsys):
    touch(tmp_path / "images", *[f"{i}.png" for i in range(10)])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["partition.py", "--images", "images", "--shards", "3"])
    partition.main()
    m = json.loads((tmp_path / "runs/manifest.json").read_text())
    assert [len(v) for v in m.values()] == [4, 3, 3] and "total=10" in capsys.readouterr().out


def test_main_stops_when_there_are_no_pictures(tmp_path, monkeypatch):
    (tmp_path / "images").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["partition.py", "--images", "images"])
    with pytest.raises(SystemExit):
        partition.main()
