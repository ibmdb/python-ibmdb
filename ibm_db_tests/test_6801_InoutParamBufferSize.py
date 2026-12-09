#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_6801_InoutParamBufferSize(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6801)

    def run_test_6801(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if (server.DBMS_NAME[0:3] == 'IDS'):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            try:
                ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_P")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, """CREATE PROCEDURE T6801_P (INOUT B VARCHAR(32))
                LANGUAGE SQL BEGIN SET B = REPEAT('X', 32); END""")

            expected = 'X' * 32

            # A short input already works: the bound buffer is widened to
            # the column size.
            print("short:", ibm_db.callproc(conn, 'T6801_P', ('abc',))[1])

            # Inputs longer than half the column size left the buffer smaller
            # than the BufferLength given to the driver, which then wrote the
            # 32-character output past its end.
            bad = []
            for n in range(1, 33):
                out = ibm_db.callproc(conn, 'T6801_P', ('a' * n,))[1]
                if out != expected:
                    bad.append(n)
            print("callproc mismatches:", bad)

            # The same through bind_param() with an explicit size.
            bad = []
            for n in range(1, 33):
                stmt = ibm_db.prepare(conn, "CALL T6801_P(?)")
                ibm_db.bind_param(stmt, 1, 'a' * n, ibm_db.SQL_PARAM_INPUT_OUTPUT,
                                  ibm_db.SQL_VARCHAR, 32, 0, 40)
                ibm_db.execute(stmt)
                out = ibm_db.fetch_callproc(stmt)[1]
                if out != expected:
                    bad.append(n)
                ibm_db.free_stmt(stmt)
            print("bind_param mismatches:", bad)

            # An explicit size smaller than the output truncates it. Only the
            # part the driver wrote into the buffer is returned, without the
            # terminator or stale bytes from the input.
            try:
                ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_C")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, """CREATE PROCEDURE T6801_C (INOUT B CHAR(32))
                LANGUAGE SQL BEGIN SET B = REPEAT('X', 32); END""")
            for n in (3, 20):
                stmt = ibm_db.prepare(conn, "CALL T6801_C(?)")
                ibm_db.bind_param(stmt, 1, 'a' * n, ibm_db.SQL_PARAM_INPUT_OUTPUT,
                                  ibm_db.SQL_CHAR, 32, 0, 5)
                ibm_db.execute(stmt)
                print("truncated:", repr(ibm_db.fetch_callproc(stmt)[1]))
                ibm_db.free_stmt(stmt)

            # With precision 0 the column size gives no capacity, but an
            # explicit size still does.
            stmt = ibm_db.prepare(conn, "CALL T6801_C(?)")
            ibm_db.bind_param(stmt, 1, 'abc', ibm_db.SQL_PARAM_INPUT_OUTPUT,
                              ibm_db.SQL_CHAR, 0, 0, 40)
            ibm_db.execute(stmt)
            print("precision 0, size 40:", repr(ibm_db.fetch_callproc(stmt)[1]))
            ibm_db.free_stmt(stmt)

            # The same for the other output types. The driver reports the
            # full output length, but only what fit in the buffer is returned.
            def truncated(proc, value, sql_type, precision):
                stmt = ibm_db.prepare(conn, "CALL %s(?)" % proc)
                ibm_db.bind_param(stmt, 1, value, ibm_db.SQL_PARAM_INPUT_OUTPUT,
                                  sql_type, precision, 0, 5)
                ibm_db.execute(stmt)
                out = ibm_db.fetch_callproc(stmt)[1]
                ibm_db.free_stmt(stmt)
                return repr(out)
            for proc, decl, result in (("T6801_B", "VARBINARY(32)", "CAST(REPEAT('X', 32) AS VARBINARY(32))"),
                                       ("T6801_LC", "CLOB(100)", "REPEAT('X', 64)"),
                                       ("T6801_LB", "BLOB(100)", "CAST(REPEAT('X', 64) AS BLOB(100))")):
                try:
                    ibm_db.exec_immediate(conn, "DROP PROCEDURE " + proc)
                except Exception:
                    pass
                ibm_db.exec_immediate(conn, "CREATE PROCEDURE %s (INOUT B %s) "
                                      "LANGUAGE SQL BEGIN SET B = %s; END" % (proc, decl, result))
            print("truncated varchar:", truncated("T6801_P", 'a' * 20, ibm_db.SQL_VARCHAR, 32))
            print("truncated char bytes:", truncated("T6801_C", b'abc', ibm_db.SQL_CHAR, 32))
            print("truncated varbinary:", truncated("T6801_B", b'abc', ibm_db.SQL_VARBINARY, 32))
            print("truncated clob str:", truncated("T6801_LC", 'abc', ibm_db.SQL_CLOB, 100))
            print("truncated clob bytes:", truncated("T6801_LC", b'abc', ibm_db.SQL_CLOB, 100))
            print("truncated blob:", truncated("T6801_LB", b'abc', ibm_db.SQL_BLOB, 100))
            for proc in ("T6801_B", "T6801_LC", "T6801_LB"):
                ibm_db.exec_immediate(conn, "DROP PROCEDURE " + proc)

            # The same through callproc(): an INOUT CLOB with an odd declared
            # length gets an odd BufferLength, and the truncated output is
            # still returned as whole characters.
            try:
                ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_L")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, """CREATE PROCEDURE T6801_L (INOUT B CLOB(33))
                LANGUAGE SQL BEGIN SET B = REPEAT('X', 20); END""")
            print("truncated clob:", repr(ibm_db.callproc(conn, 'T6801_L', ('abc',))[1]))

            ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_L")
            ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_C")
            ibm_db.exec_immediate(conn, "DROP PROCEDURE T6801_P")
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#short: XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
#callproc mismatches: []
#bind_param mismatches: []
#truncated: 'XXXXX'
#truncated: 'XXXXX'
#precision 0, size 40: 'XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX'
#truncated varchar: 'XXXXX'
#truncated char bytes: b'XXXX'
#truncated varbinary: b'XXXX'
#truncated clob str: 'XXXXX'
#truncated clob bytes: b'XXXX'
#truncated blob: b'XXXX'
#truncated clob: 'XXXXXXXXXXXXXXXX'
#__ZOS_EXPECTED__
#short: XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
#callproc mismatches: []
#bind_param mismatches: []
#truncated: 'XXXXX'
#truncated: 'XXXXX'
#precision 0, size 40: 'XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX'
#truncated varchar: 'XXXXX'
#truncated char bytes: b'XXXX'
#truncated varbinary: b'XXXX'
#truncated clob str: 'XXXXX'
#truncated clob bytes: b'XXXX'
#truncated blob: b'XXXX'
#truncated clob: 'XXXXXXXXXXXXXXXX'
#__SYSTEMI_EXPECTED__
#short: XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
#callproc mismatches: []
#bind_param mismatches: []
#truncated: 'XXXXX'
#truncated: 'XXXXX'
#precision 0, size 40: 'XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX'
#truncated varchar: 'XXXXX'
#truncated char bytes: b'XXXX'
#truncated varbinary: b'XXXX'
#truncated clob str: 'XXXXX'
#truncated clob bytes: b'XXXX'
#truncated blob: b'XXXX'
#truncated clob: 'XXXXXXXXXXXXXXXX'
#__IDS_EXPECTED__
#SKIPPED
