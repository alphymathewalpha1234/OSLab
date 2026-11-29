"""Automated tests for OSLab: valid, invalid, boundary and integration cases.

Run:  python3 -m unittest discover -s tests -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# keep test logs/outputs away from the real demo logs
_TMP = tempfile.mkdtemp(prefix="oslab_test_")
os.environ["OSLAB_LOG_DIR"] = os.path.join(_TMP, "logs")
os.environ["OSLAB_OUT_DIR"] = os.path.join(_TMP, "outputs")

import main as app                                    # noqa: E402
from oslab import analysis, deadlock, memory, scheduler, storage   # noqa: E402
from oslab.bash_bridge import BashError, log_summary, run_script, system_info  # noqa: E402
from oslab.validators import (ValidationError, validate_banker, validate_disk,  # noqa: E402
                              validate_frames, validate_int, validate_processes,
                              validate_quantum, validate_reference_string)

TEXTBOOK = [{"pid": "P1", "arrival": 0, "burst": 24},
            {"pid": "P2", "arrival": 0, "burst": 3},
            {"pid": "P3", "arrival": 0, "burst": 3}]
REFS = [7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1]
BELADY = [1, 2, 3, 4, 1, 2, 5, 1, 2, 3, 4, 5]
AVAIL = [3, 3, 2]
MAX = [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]]
ALLOC = [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]]
QUEUE = [98, 183, 37, 122, 14, 124, 65, 67]


def move(fn, queue, head, cyl=200, direction="up"):
    return fn(queue, head, cyl, direction)["total_movement"]


# ======================================================================
class TestScheduler(unittest.TestCase):
    def test_fcfs_classic(self):
        self.assertEqual(scheduler.fcfs(TEXTBOOK)["avg_waiting"], 17.0)

    def test_sjf_classic(self):
        self.assertEqual(scheduler.sjf(TEXTBOOK)["avg_waiting"], 3.0)

    def test_rr_classic(self):
        self.assertEqual(scheduler.round_robin(TEXTBOOK, 4)["avg_waiting"], 5.67)

    def test_srtf_not_worse_than_sjf_dataset_a(self):
        a = analysis.DATASETS["A: mixed"]
        self.assertLessEqual(scheduler.srtf(a)["avg_waiting"], scheduler.sjf(a)["avg_waiting"])

    def test_priority_lower_number_first(self):
        procs = [{"pid": "A", "arrival": 0, "burst": 5, "priority": 3},
                 {"pid": "B", "arrival": 0, "burst": 5, "priority": 1},
                 {"pid": "C", "arrival": 0, "burst": 5, "priority": 2}]
        order = [g[0] for g in scheduler.priority(procs)["gantt"]]
        self.assertEqual(order, ["B", "C", "A"])

    def test_single_process(self):
        r = scheduler.fcfs([{"pid": "P1", "arrival": 0, "burst": 5}])
        self.assertEqual((r["avg_waiting"], r["avg_turnaround"]), (0.0, 5.0))

    def test_idle_gap_at_start(self):
        r = scheduler.fcfs([{"pid": "P1", "arrival": 5, "burst": 3}])
        self.assertEqual(r["gantt"], [("IDLE", 0, 5), ("P1", 5, 8)])
        self.assertEqual(r["avg_waiting"], 0.0)

    def test_idle_gap_in_middle(self):
        r = scheduler.fcfs([{"pid": "P1", "arrival": 0, "burst": 2},
                            {"pid": "P2", "arrival": 10, "burst": 2}])
        self.assertIn(("IDLE", 2, 10), r["gantt"])

    def test_rr_quantum_one(self):
        r = scheduler.round_robin(TEXTBOOK, 1)
        comp = {m["pid"]: m["completion"] for m in r["metrics"]}
        self.assertEqual(comp, {"P1": 30, "P2": 8, "P3": 9})

    def test_rr_quantum_larger_than_all_bursts_equals_fcfs(self):
        self.assertEqual(scheduler.round_robin(TEXTBOOK, 100)["avg_waiting"],
                         scheduler.fcfs(TEXTBOOK)["avg_waiting"])

    def test_gantt_covers_total_burst(self):
        for res in scheduler.run_all(analysis.DATASETS["A: mixed"], 4):
            busy = sum(e - s for p, s, e in res["gantt"] if p != "IDLE")
            self.assertEqual(busy, 28, res["algorithm"])

    def test_turnaround_equals_waiting_plus_burst(self):
        for res in scheduler.run_all(analysis.random_workload(3), 4):
            for m in res["metrics"]:
                self.assertEqual(m["turnaround"], m["waiting"] + m["burst"])

    def test_srtf_preempts_longer_job(self):
        r = scheduler.srtf([{"pid": "P1", "arrival": 0, "burst": 8},
                            {"pid": "P2", "arrival": 1, "burst": 2}])
        self.assertEqual(r["gantt"], [("P1", 0, 1), ("P2", 1, 3), ("P1", 3, 10)])

    def test_convoy_effect(self):
        b = analysis.DATASETS["B: convoy"]
        self.assertLess(scheduler.srtf(b)["avg_waiting"] * 3,
                        scheduler.fcfs(b)["avg_waiting"])

    def test_context_switches_rr_more_than_fcfs(self):
        a = analysis.DATASETS["A: mixed"]
        self.assertGreater(scheduler.round_robin(a, 4)["context_switches"],
                           scheduler.fcfs(a)["context_switches"])


# ======================================================================
class TestMemory(unittest.TestCase):
    def test_fifo_textbook(self):
        self.assertEqual(memory.fifo(REFS, 3)["faults"], 15)

    def test_lru_textbook(self):
        self.assertEqual(memory.lru(REFS, 3)["faults"], 12)

    def test_opt_textbook(self):
        self.assertEqual(memory.opt(REFS, 3)["faults"], 9)

    def test_belady_anomaly_fifo(self):
        self.assertEqual((memory.fifo(BELADY, 3)["faults"], memory.fifo(BELADY, 4)["faults"]),
                         (9, 10))

    def test_lru_and_opt_never_worse_with_more_frames(self):
        curves = memory.faults_vs_frames(BELADY, 7)
        for algo in ("LRU", "OPT"):
            c = curves[algo]
            self.assertTrue(all(a >= b for a, b in zip(c, c[1:])), algo)

    def test_opt_is_lower_bound(self):
        for refs in (REFS, BELADY, analysis.PAGING_STRINGS["Cyclic loop"]):
            curves = memory.faults_vs_frames(refs, 7)
            for i in range(7):
                self.assertLessEqual(curves["OPT"][i], curves["FIFO"][i])
                self.assertLessEqual(curves["OPT"][i], curves["LRU"][i])

    def test_one_frame_every_change_faults(self):
        for fn in (memory.fifo, memory.lru, memory.opt):
            self.assertEqual(fn([1, 2, 3, 1], 1)["faults"], 4)

    def test_frames_at_least_distinct_pages(self):
        for fn in (memory.fifo, memory.lru, memory.opt):
            self.assertEqual(fn([1, 2, 3, 1, 2, 3], 5)["faults"], 3)

    def test_trace_length_matches_references(self):
        self.assertEqual(len(memory.lru(REFS, 3)["trace"]), len(REFS))

    def test_fault_plus_hits_equals_refs(self):
        r = memory.fifo(REFS, 4)
        self.assertEqual(r["faults"] + r["hits"], len(REFS))

    def test_first_fit_leaves_one_unplaced(self):
        r = memory.allocate("first", [100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual(r["unplaced"], [3])

    def test_best_fit_places_all(self):
        r = memory.allocate("best", [100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual((r["unplaced"], r["internal_fragmentation"]), ([], 433))

    def test_worst_fit_leaves_one_unplaced(self):
        r = memory.allocate("worst", [100, 500, 200, 300, 600], [212, 417, 112, 426])
        self.assertEqual(r["unplaced"], [3])

    def test_process_larger_than_every_partition(self):
        self.assertEqual(memory.allocate("best", [10, 20], [50])["unplaced"], [0])

    def test_unknown_strategy_rejected(self):
        with self.assertRaises(ValueError):
            memory.allocate("random", [10], [5])


# ======================================================================
class TestDeadlock(unittest.TestCase):
    def test_safe_sequence(self):
        r = deadlock.safety(AVAIL, MAX, ALLOC)
        self.assertEqual((r["safe"], r["sequence"]), (True, ["P1", "P3", "P4", "P0", "P2"]))

    def test_unsafe_state(self):
        r = deadlock.safety([0, 0, 0], MAX, ALLOC)
        self.assertFalse(r["safe"])
        self.assertTrue(r["stuck"])

    def test_need_matrix(self):
        self.assertEqual(deadlock.need_matrix(MAX, ALLOC)[0], [7, 4, 3])

    def test_request_granted(self):
        self.assertTrue(deadlock.request_resources(1, [1, 0, 2], AVAIL, MAX, ALLOC)["granted"])

    def test_request_exceeds_max_claim(self):
        r = deadlock.request_resources(1, [2, 0, 0], AVAIL, MAX, ALLOC)
        self.assertFalse(r["granted"])
        self.assertIn("maximum", r["reason"])

    def test_request_exceeds_available(self):
        r = deadlock.request_resources(4, [4, 0, 0], AVAIL, MAX, ALLOC)
        self.assertFalse(r["granted"])
        self.assertIn("not available", r["reason"])

    def test_request_that_leaves_unsafe_state(self):
        avail = [2, 3, 0]
        alloc = [row[:] for row in ALLOC]
        alloc[1] = [3, 0, 2]
        r = deadlock.request_resources(0, [0, 2, 0], avail, MAX, alloc)
        self.assertFalse(r["granted"])
        self.assertIn("unsafe", r["reason"])

    def test_zero_request_is_granted(self):
        self.assertTrue(deadlock.request_resources(2, [0, 0, 0], AVAIL, MAX, ALLOC)["granted"])

    def test_detection_finds_deadlock(self):
        alloc = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]
        req = [[0, 0, 0], [2, 0, 2], [0, 0, 1], [1, 0, 0], [0, 0, 2]]
        r = deadlock.detect([0, 0, 0], alloc, req)
        self.assertEqual(r["processes"], ["P1", "P2", "P3", "P4"])

    def test_detection_no_deadlock(self):
        alloc = [[0, 1, 0], [2, 0, 0], [3, 0, 3], [2, 1, 1], [0, 0, 2]]
        req = [[0, 0, 0]] * 5
        self.assertFalse(deadlock.detect([0, 0, 0], alloc, req)["deadlocked"])

    def test_mismatched_matrix_rows_rejected(self):
        with self.assertRaises(ValidationError):
            deadlock.safety(AVAIL, MAX, ALLOC[:3])

    def test_allocation_exceeding_max_rejected(self):
        with self.assertRaises(ValidationError):
            validate_banker([1], [[2]], [[3]])

    def test_wrong_column_count_rejected(self):
        with self.assertRaises(ValidationError):
            validate_banker([1, 1], [[1]], [[0]])

    def test_request_bad_pid_rejected(self):
        with self.assertRaises(ValidationError):
            deadlock.request_resources(9, [0, 0, 0], AVAIL, MAX, ALLOC)


# ======================================================================
class TestDisk(unittest.TestCase):
    def test_fcfs(self):
        self.assertEqual(move(storage.disk_fcfs, QUEUE, 53), 640)

    def test_sstf(self):
        self.assertEqual(move(storage.disk_sstf, QUEUE, 53), 236)

    def test_scan(self):
        self.assertEqual(move(storage.disk_scan, QUEUE, 53), 331)

    def test_cscan(self):
        self.assertEqual(move(storage.disk_cscan, QUEUE, 53), 382)

    def test_look(self):
        self.assertEqual(move(storage.disk_look, QUEUE, 53), 299)

    def test_clook(self):
        self.assertEqual(move(storage.disk_clook, QUEUE, 53), 322)

    def test_scan_direction_down(self):
        self.assertEqual(move(storage.disk_scan, QUEUE, 53, direction="down"), 236)

    def test_head_at_cylinder_zero(self):
        self.assertEqual(move(storage.disk_scan, [10, 20], 0, 50), 49)
        self.assertEqual(move(storage.disk_look, [10, 20], 0, 50), 20)

    def test_head_at_last_cylinder(self):
        self.assertEqual(move(storage.disk_look, [10, 50], 199), 189)
        self.assertEqual(move(storage.disk_scan, [10, 50], 199), 189)

    def test_duplicate_requests(self):
        self.assertEqual(move(storage.disk_fcfs, [50, 50, 60], 50), 10)

    def test_single_request_all_algorithms_agree(self):
        vals = {r["algorithm"]: r["total_movement"] for r in storage.compare_disk([70], 53, 200)}
        self.assertEqual(vals["FCFS"], 17)
        self.assertEqual(vals["SSTF"], 17)
        self.assertEqual(vals["LOOK"], 17)

    def test_sstf_is_minimum_on_textbook(self):
        res = storage.compare_disk(QUEUE, 53, 200)
        self.assertEqual(min(r["total_movement"] for r in res), 236)

    def test_look_beats_scan(self):
        self.assertLess(move(storage.disk_look, QUEUE, 53), move(storage.disk_scan, QUEUE, 53))

    def test_request_out_of_range_rejected(self):
        with self.assertRaises(ValidationError):
            storage.disk_fcfs([250], 53, 200)

    def test_head_out_of_range_rejected(self):
        with self.assertRaises(ValidationError):
            validate_disk([1], 200, 200)

    def test_bad_direction_rejected(self):
        with self.assertRaises(ValidationError):
            validate_disk([1], 5, 100, "sideways")


class TestFiles(unittest.TestCase):
    def test_contiguous_fails_when_fragmented(self):
        r = storage.allocate_files("contiguous", 10, [2, 5, 8], [{"name": "f", "size": 3}])
        self.assertEqual(r["failed"], ["f"])
        self.assertEqual(r["external_fragmentation"], 7 - 2)   # 7 free blocks, largest run 2

    def test_linked_uses_scattered_blocks(self):
        r = storage.allocate_files("linked", 10, [2, 5, 8], [{"name": "f", "size": 3}])
        self.assertEqual(r["failed"], [])
        self.assertEqual(r["allocations"]["f"]["blocks"], [0, 1, 3])

    def test_indexed_needs_extra_index_block(self):
        r = storage.allocate_files("indexed", 5, [], [{"name": "f", "size": 5}])
        self.assertEqual(r["failed"], ["f"])
        ok = storage.allocate_files("linked", 5, [], [{"name": "f", "size": 5}])
        self.assertEqual(ok["failed"], [])

    def test_bitmap(self):
        self.assertEqual(storage.bitmap(6, [1, 4]), "010010")

    def test_free_runs(self):
        self.assertEqual(storage.free_runs(6, [1, 4]), [(0, 1), (2, 2), (5, 1)])

    def test_contiguous_first_fit_start(self):
        r = storage.allocate_files("contiguous", 12, [0, 1], [{"name": "f", "size": 4}])
        self.assertEqual(r["allocations"]["f"]["start"], 2)

    def test_zero_size_file_rejected(self):
        with self.assertRaises(ValidationError):
            storage.allocate_files("linked", 10, [], [{"name": "f", "size": 0}])

    def test_duplicate_used_blocks_rejected(self):
        with self.assertRaises(ValidationError):
            storage.allocate_files("linked", 10, [1, 1], [{"name": "f", "size": 1}])

    def test_duplicate_file_name_rejected(self):
        with self.assertRaises(ValidationError):
            storage.allocate_files("linked", 10, [], [{"name": "f", "size": 1},
                                                      {"name": "f", "size": 2}])

    def test_unknown_method_rejected(self):
        with self.assertRaises(ValueError):
            storage.allocate_files("hashed", 10, [], [{"name": "f", "size": 1}])


# ======================================================================
class TestValidators(unittest.TestCase):
    def test_empty_process_list(self):
        with self.assertRaises(ValidationError):
            validate_processes([])

    def test_zero_burst(self):
        with self.assertRaises(ValidationError):
            validate_processes([{"pid": "P1", "arrival": 0, "burst": 0}])

    def test_negative_arrival(self):
        with self.assertRaises(ValidationError):
            validate_processes([{"pid": "P1", "arrival": -1, "burst": 2}])

    def test_duplicate_pid(self):
        with self.assertRaises(ValidationError):
            validate_processes([{"pid": "P1", "arrival": 0, "burst": 2},
                                {"pid": "P1", "arrival": 1, "burst": 2}])

    def test_missing_field(self):
        with self.assertRaises(ValidationError):
            validate_processes([{"pid": "P1", "arrival": 0}])

    def test_quantum_zero(self):
        with self.assertRaises(ValidationError):
            validate_quantum(0)

    def test_frames_zero_and_too_many(self):
        for bad in (0, 65):
            with self.assertRaises(ValidationError):
                validate_frames(bad)

    def test_text_is_not_an_integer(self):
        with self.assertRaises(ValidationError):
            validate_int("abc", "x")

    def test_bool_is_not_an_integer(self):
        with self.assertRaises(ValidationError):
            validate_int(True, "x")

    def test_integer_strings_and_floats_accepted(self):
        self.assertEqual(validate_int(" 7 ", "x"), 7)
        self.assertEqual(validate_int(4.0, "x"), 4)
        with self.assertRaises(ValidationError):
            validate_int(4.5, "x")

    def test_empty_reference_string(self):
        with self.assertRaises(ValidationError):
            validate_reference_string([])

    def test_negative_page_number(self):
        with self.assertRaises(ValidationError):
            memory.fifo([1, -2], 3)

    def test_schedulers_reject_invalid_input(self):
        with self.assertRaises(ValidationError):
            scheduler.round_robin(TEXTBOOK, 0)


# ======================================================================
def run_main(*args, stdin="", env_extra=None, timeout=120):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(ROOT / "main.py"), *args], input=stdin,
                          capture_output=True, text=True, cwd=ROOT, env=env, timeout=timeout)


class TestIntegration(unittest.TestCase):
    def test_auto_run_exit_code_zero_and_files_written(self):
        r = run_main("--auto")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = Path(os.environ["OSLAB_OUT_DIR"])
        self.assertTrue((out / "traces" / "scheduling.txt").exists())
        self.assertTrue((out / "charts" / "cpu_avg_waiting.png").exists())
        self.assertTrue((out / "tables" / "disk_head_movement.csv").exists())

    def test_bad_dataset_exit_code_two(self):
        bad = Path(_TMP) / "bad.json"
        bad.write_text("{not valid json")
        r = run_main("--auto", "--data", str(bad))
        self.assertEqual(r.returncode, 2)
        self.assertIn("valid JSON", r.stderr)

    def test_missing_dataset_exit_code_two(self):
        r = run_main("--auto", "--data", str(Path(_TMP) / "nope.json"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("not found", r.stderr)

    def test_invalid_values_in_dataset_exit_code_two(self):
        bad = Path(_TMP) / "burst0.json"
        bad.write_text(json.dumps({"processes": [{"pid": "P1", "arrival": 0, "burst": 0}]}))
        self.assertEqual(run_main("--auto", "--data", str(bad)).returncode, 2)

    def test_eof_on_stdin_exits_cleanly(self):
        r = run_main(stdin="")
        self.assertEqual(r.returncode, 0)
        self.assertIn("exiting", r.stdout)

    def test_menu_reprompts_on_invalid_choice_and_logs_warning(self):
        r = run_main(stdin="9\n0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Please pick one of", r.stdout)
        log = (Path(os.environ["OSLAB_LOG_DIR"]) / "activity.log").read_text()
        self.assertIn("WARNING", log)

    def test_bad_manual_entry_then_recovery(self):
        # menu 1 -> manual -> "abc" (bad) -> 2 processes -> quantum 2 -> back to exit
        stdin = "1\n2\nabc\n2\n0 5\n1 3\n2\n0\n"
        r = run_main(stdin=stdin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Invalid input", r.stdout)
        self.assertIn("FCFS", r.stdout)

    def test_zero_burst_in_manual_entry_is_rejected_and_reprompted(self):
        stdin = "1\n2\n1\n0 0\n0 4\n2\n0\n"
        r = run_main(stdin=stdin)
        self.assertIn("Invalid input", r.stdout)
        self.assertIn("RR(q=2)", r.stdout)

    def test_missing_dataset_section_does_not_crash_menu(self):
        partial = Path(_TMP) / "partial.json"
        partial.write_text(json.dumps({"processes": [{"pid": "P1", "arrival": 0, "burst": 3}]}))
        r = run_main("--data", str(partial), stdin="3\n1\n0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Input problem", r.stdout)

    def test_error_is_logged(self):
        log = (Path(os.environ["OSLAB_LOG_DIR"]) / "activity.log").read_text()
        self.assertIn("ERROR", log)

    def test_load_dataset_rejects_non_object(self):
        p = Path(_TMP) / "list.json"
        p.write_text("[1, 2, 3]")
        with self.assertRaises(ValidationError):
            app.load_dataset(p)

    def test_section_helper_reports_missing_key(self):
        with self.assertRaises(ValidationError):
            app.section({"a": {}}, "a", "b")


class TestBash(unittest.TestCase):
    def test_sysinfo_reports_cpu_memory_disk(self):
        out = system_info()
        for key in ("CPU cores", "Memory (MB)", "Disk (/)"):
            self.assertIn(key, out)

    def test_log_summary_counts_levels(self):
        log = Path(_TMP) / "sample.log"
        log.write_text("2026-01-01 10:00:00 | INFO | MENU choice=1\n"
                       "2026-01-01 10:00:01 | WARNING | MENU invalid choice '9'\n"
                       "2026-01-01 10:00:02 | ERROR | VALIDATION burst must be >= 1\n")
        out = log_summary(str(log))
        self.assertIn("Entries  : 3", out)
        self.assertIn("ERROR    : 1", out)

    def test_missing_script_raises_basherror(self):
        with self.assertRaises(BashError):
            run_script("does_not_exist.sh")

    def test_missing_log_raises_basherror(self):
        with self.assertRaises(BashError):
            log_summary(str(Path(_TMP) / "no_such.log"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
