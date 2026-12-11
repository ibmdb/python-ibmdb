"""New result metadata must be released after the result is closed."""
import gc
import os
import tracemalloc
import unittest

import config
import ibm_db


class IbmDbTestCase(unittest.TestCase):
    def _metadata(self, stmt, accessor):
        value = accessor(stmt, 0)
        self.assertIsInstance(value, str)
        self.assertTrue(value)
        del value

    def _assert_metadata_released(self, accessor):
        conn = ibm_db.connect(config.database, config.user, config.password)
        stmt = None
        was_tracing = tracemalloc.is_tracing()
        try:
            if not ibm_db.server_info(conn).DBMS_NAME.startswith('DB2/'):
                self.skipTest('The constant query is verified against Db2 LUW')

            # Warm up before taking the baseline. A reused result would hide
            # the bug, so every measured iteration creates a new result.
            stmt = ibm_db.exec_immediate(
                conn, 'SELECT 1 AS LEAK_PROBE FROM SYSIBM.SYSDUMMY1')
            self._metadata(stmt, accessor)
            ibm_db.free_result(stmt)
            stmt = None
            gc.collect()
            if not was_tracing:
                tracemalloc.start()
            baseline = tracemalloc.take_snapshot()

            for _ in range(20):
                stmt = ibm_db.exec_immediate(
                    conn, 'SELECT 1 AS LEAK_PROBE FROM SYSIBM.SYSDUMMY1')
                self._metadata(stmt, accessor)
                self.assertEqual(ibm_db.fetch_tuple(stmt), (1,))
                ibm_db.free_result(stmt)
                stmt = None

            ibm_db.close(conn)
            conn = None
            gc.collect()
            snapshot = tracemalloc.take_snapshot()
            # Only count allocations made by the metadata call, not the
            # test's snapshots, connection setup, or statement execution.
            line = IbmDbTestCase._metadata.__code__.co_firstlineno + 1
            retained = sum(
                stat.size_diff
                for stat in snapshot.compare_to(baseline, 'lineno')
                if stat.traceback[0].filename == os.path.abspath(__file__)
                and stat.traceback[0].lineno == line
            )
            self.assertEqual(
                retained, 0,
                'Result metadata remains allocated after close and GC')
        finally:
            if stmt is not None:
                ibm_db.free_result(stmt)
            if conn is not None:
                ibm_db.close(conn)
            if not was_tracing and tracemalloc.is_tracing():
                tracemalloc.stop()

    def test_6813_ResultMetadataLeaks(self):
        for accessor in (ibm_db.field_name, ibm_db.field_type):
            with self.subTest(accessor=accessor.__name__):
                self._assert_metadata_released(accessor)


if __name__ == '__main__':
    unittest.main()
