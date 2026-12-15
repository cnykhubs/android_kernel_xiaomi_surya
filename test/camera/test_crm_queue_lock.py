"""Source-contract checks for CRM input-queue synchronization.

These checks prove lock placement and cancellation guards in the checked-in
source. They are not a runtime concurrency test or device validation.
"""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "drivers/media/platform/msm/camera/cam_req_mgr/cam_req_mgr_core.c"


def function_body(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for pos in range(opening, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1 : pos]
    raise AssertionError(f"unterminated function: {signature}")


class CrmQueueLockSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.read_text(encoding="utf-8")

    def test_callback_lookup_uses_input_queue_mutex(self):
        body = function_body(
            self.source,
            "static int cam_req_mgr_cb_add_req(",
        )
        lock = body.index("mutex_lock(&link->req.lock);")
        lookup = body.index(
            "idx = __cam_req_mgr_find_slot_for_req(link->req.in_q,"
        )
        unlock = body.index("mutex_unlock(&link->req.lock);", lookup)
        self.assertLess(lock, lookup)
        self.assertLess(lookup, unlock)

    def test_unknown_or_flushed_request_is_still_rejected(self):
        body = function_body(
            self.source,
            "static int cam_req_mgr_cb_add_req(",
        )
        self.assertIn('CAM_ERR(CAM_CRM, "req %lld not found in in_q"', body)
        self.assertIn("rc = -ENOENT;", body)

    def test_flush_mutation_uses_same_queue_mutex(self):
        body = function_body(
            self.source,
            "int cam_req_mgr_process_flush_req(",
        )
        lock = body.index("mutex_lock(&link->req.lock);")
        clear = body.index("slot->req_id = -1;", lock)
        reset = body.index("in_q->rd_idx = 0;", clear)
        unlock = body.index("mutex_unlock(&link->req.lock);", reset)
        self.assertLess(lock, clear)
        self.assertLess(clear, reset)
        self.assertLess(reset, unlock)

    def test_worker_revalidates_request_after_callback(self):
        body = function_body(
            self.source,
            "int cam_req_mgr_process_add_req(",
        )
        lock = body.index("mutex_lock(&link->req.lock);")
        lookup = body.index(
            "idx = __cam_req_mgr_find_slot_for_req(link->req.in_q,"
        )
        unlock = body.index("mutex_unlock(&link->req.lock);", lookup)
        self.assertLess(lock, lookup)
        self.assertLess(lookup, unlock)
        self.assertIn('"req %lld not found in in_q for dev %s', body)


if __name__ == "__main__":
    unittest.main()
