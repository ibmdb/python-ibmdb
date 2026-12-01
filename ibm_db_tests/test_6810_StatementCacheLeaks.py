#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import sys
import gc
import datetime
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_6810_StatementCacheLeaks(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6810)

    def raised(self, func):
        try:
            func()
        except Exception as e:
            return e
        return None

    def leaks(self, func, measure=sys.getallocatedblocks):
        # Warm up, then count the growth over 300 calls. A leak grows in
        # every window, so the smallest of three windows is used to ignore
        # one-off allocations by the interpreter.
        for i in range(300):
            func()
        growth = []
        for window in range(3):
            gc.collect()
            before = measure()
            for i in range(300):
                func()
            gc.collect()
            growth.append(measure() - before)
        return "yes" if min(growth) >= 50 else "no"

    def drop_tables(self, conn):
        for table in ("T6810_MANY", "T6810_BIN", "T6810_WCHAR"):
            self.raised(lambda: ibm_db.exec_immediate(conn, "DROP TABLE " + table))

    def run_test_6810(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            # execute_many is not available on z/OS, and the column types
            # used here are only verified against Db2 LUW
            if sys.platform == 'zos' or not server.DBMS_NAME.startswith('DB2/'):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            self.drop_tables(conn)
            ibm_db.exec_immediate(conn, "CREATE TABLE T6810_MANY (ID BIGINT, TS TIMESTAMP)")
            ibm_db.exec_immediate(conn, "CREATE TABLE T6810_BIN (B1 BINARY(4), B2 VARBINARY(32))")
            ibm_db.exec_immediate(conn, "INSERT INTO T6810_BIN VALUES (BX'01020304', BX'0A0B0C')")
            ibm_db.exec_immediate(conn, "CREATE TABLE T6810_WCHAR (G VARGRAPHIC(20), N NVARCHAR(20))")
            ibm_db.exec_immediate(conn, "INSERT INTO T6810_WCHAR VALUES ('graphic', 'nvarchar')")

            # execute_many with BIGINT and TIMESTAMP parameters, 5 rows per call
            ts = datetime.datetime(2026, 11, 24, 12, 30, 45, 123456)
            rows = tuple((10**12 + i, ts) for i in range(5))
            insert = ibm_db.prepare(conn, "INSERT INTO T6810_MANY VALUES (?, ?)")
            print("execute_many: %s" % ibm_db.execute_many(insert, rows))
            stmt = ibm_db.exec_immediate(conn, "SELECT ID, TS FROM T6810_MANY ORDER BY ID")
            print("first row: %s" % (ibm_db.fetch_tuple(stmt),))
            print("execute_many leaks: %s" % self.leaks(lambda: ibm_db.execute_many(insert, rows)))

            # BINARY and VARBINARY column buffers
            def select_binary():
                stmt = ibm_db.prepare(conn, "SELECT B1, B2, B2, B2, B2, B2, B2, B2, B2, B2 FROM T6810_BIN")
                ibm_db.execute(stmt)
                row = ibm_db.fetch_tuple(stmt)
                ibm_db.free_result(stmt)
                ibm_db.free_stmt(stmt)
                return row
            print("binary row: %s" % (select_binary()[:2],))
            print("binary select leaks: %s" % self.leaks(select_binary))

            # A statement the driver rejects at prepare time
            e = self.raised(lambda: ibm_db.prepare(conn, ""))
            print("prepare rejected: %s %s" % (type(e).__name__, "CLI0124E" in str(e)))
            print("server_info after rejected prepare: %s" % ("ok" if ibm_db.server_info(conn) else "failed"))
            print("rejected prepare leaks: %s" % self.leaks(lambda: self.raised(lambda: ibm_db.prepare(conn, ""))))

            # Graphic and national character columns are decoded from SQLWCHAR.
            # The decoder leaked references to sys, not memory blocks.
            select = ibm_db.prepare(conn, "SELECT G, N FROM T6810_WCHAR")
            def fetch_wchar():
                ibm_db.execute(select)
                return ibm_db.fetch_tuple(select)
            print("wchar row: %s" % (fetch_wchar(),))
            print("wchar fetch leaks: %s" % self.leaks(fetch_wchar, lambda: sys.getrefcount(sys)))

            self.drop_tables(conn)
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#execute_many: 5
#first row: (1000000000000, datetime.datetime(2026, 11, 24, 12, 30, 45, 123456))
#execute_many leaks: no
#binary row: (b'\x01\x02\x03\x04', b'\n\x0b\x0c')
#binary select leaks: no
#prepare rejected: Exception True
#server_info after rejected prepare: ok
#rejected prepare leaks: no
#wchar row: ('graphic', 'nvarchar')
#wchar fetch leaks: no
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
