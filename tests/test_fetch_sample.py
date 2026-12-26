import io
import unittest
from compression import zstd
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import fetch_sample as sample


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.event = "val/events_1_grid.jsonl.zst"
        self.payload = zstd.compress(b'{"round":1}\n')
        self.files = {
            sample.INDEX: b"series_id,file,ability_supplement\n1,a,b\n2,c,\n",
            "meta/games.csv": b"title,series_id,game_id\nval,1,1\n",
            "LICENSE.md": b"## Data License",
            self.event: self.payload,
            "val-ability-supplements/1.jsonl.zst": self.payload,
            "val/events_2_grid.jsonl.zst": self.payload,
        }
        self.enterContext(patch.object(sample.time, "sleep"))
        self.request = self.enterContext(patch.object(sample, "urlopen", side_effect=self.respond))

    def respond(self, url, timeout):
        data = self.files[url.removeprefix(sample.BASE)]
        response = io.BytesIO(data)
        response.headers = {"Content-Length": str(len(data))}
        return response

    def test_incremental_and_optional_supplement(self):
        sample.download(self.root, ["1", "2"])
        self.assertEqual(self.request.call_count, len(self.files))
        self.request.reset_mock()
        sample.download(self.root, ["1", "2"])
        self.request.assert_not_called()
        path = self.root / self.event
        path.write_bytes(self.payload[:-1])
        sample.download(self.root, ["1"])
        self.assertEqual(path.read_bytes(), self.payload)
        self.assertEqual(self.request.call_count, 1)

    def test_failed_replacement_preserves_original(self):
        path = self.root / self.event
        path.parent.mkdir()
        path.write_bytes(b"damaged")
        self.files[self.event] = self.payload[:-1]
        with self.assertRaises(OSError):
            sample.fetch(self.root, self.event)
        self.assertEqual(self.request.call_count, 3)
        self.assertEqual(path.read_bytes(), b"damaged")
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_reject_invalid_inputs_before_network(self):
        with self.assertRaises(ValueError):
            sample.download(sample.PROJECT / "data", ["1"])
        with self.assertRaises(ValueError):
            sample.download(self.root, ["../1"])
        self.request.assert_not_called()
