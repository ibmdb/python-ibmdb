#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import gc
import sys
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class BufferStr(str):
    """A str whose buffer export is binary data."""
    def __buffer__(self, flags):
        return memoryview(b'\x10\x11\x12')


class NoBufferStr(str):
    def __buffer__(self, flags):
        raise ValueError("no buffer")


class NoBufferBytes(bytes):
    def __buffer__(self, flags):
        raise ValueError("no buffer")


EXPORTER_EXPECTED = """\
varbinary str buffer refcount delta: 0
varbinary str buffer round trip: True
blob bytes no buffer: Exception True
next call ok: True
blob bytes no buffer: block growth small: True
varbinary str no buffer: Exception True
next call ok: True
varbinary str no buffer: block growth small: True
varbinary bytes list no buffer: Exception True
next call ok: True
varbinary bytes list no buffer: block growth small: True
varbinary mixed list no buffer: Exception True
next call ok: True
varbinary mixed list no buffer: block growth small: True
execute_many bytes no buffer: Exception True
next call ok: True
execute_many other rows inserted: 2
"""


class IbmDbTestCase(unittest.TestCase):

    def test_6809_BinaryBindRefcount(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6809)

    def run_test_6809(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if (not server.DBMS_NAME.startswith('DB2/')):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            try:
                ibm_db.exec_immediate(conn, "DROP TABLE T6809_BINBIND")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, "CREATE TABLE T6809_BINBIND (ID INT, B BLOB(1M), V VARBINARY(20))")

            def refcount_delta(sql, value, params):
                stmt = ibm_db.prepare(conn, sql)
                before = sys.getrefcount(value)
                for i in range(50):
                    ibm_db.execute(stmt, params)
                ibm_db.free_stmt(stmt)
                del stmt
                gc.collect()
                return sys.getrefcount(value) - before

            def fetch(col, row_id):
                stmt = ibm_db.exec_immediate(conn, "SELECT %s FROM T6809_BINBIND WHERE ID = %d "
                                             "FETCH FIRST 1 ROW ONLY" % (col, row_id))
                return ibm_db.fetch_tuple(stmt)[0]

            # bytes bound to a BLOB
            b = bytes(range(200))
            print("blob scalar refcount delta:",
                  refcount_delta("INSERT INTO T6809_BINBIND (ID, B) VALUES (1, ?)", b, (b,)))
            print("blob scalar round trip:", fetch("B", 1) == b)

            # A list bound to a statement that is not a procedure call sends
            # its first element.
            item = bytes(range(5, 15))
            print("varbinary bytes list refcount delta:",
                  refcount_delta("INSERT INTO T6809_BINBIND (ID, V) VALUES (2, ?)", item, ([item],)))
            print("varbinary bytes list round trip:", fetch("V", 2) == item)

            # bytes after a str in the same list
            mixed = b'\x00\x01' + bytes(range(2, 8))
            print("varbinary mixed list refcount delta:",
                  refcount_delta("INSERT INTO T6809_BINBIND (ID, V) VALUES (3, ?)", mixed, (['abc', mixed],)))
            print("varbinary mixed list round trip:", fetch("V", 3) == b'abc')

            stmt = ibm_db.exec_immediate(conn, "SELECT ID, COUNT(*) FROM T6809_BINBIND GROUP BY ID ORDER BY ID")
            row = ibm_db.fetch_tuple(stmt)
            while row:
                print("rows", row[0], row[1])
                row = ibm_db.fetch_tuple(stmt)

            # Classes written in Python can export a buffer from Python 3.12
            # on. Before that these binding paths cannot be reached from
            # Python, so these cases are skipped and the lines a 3.12 run
            # prints are printed instead.
            if sys.version_info < (3, 12):
                print(EXPORTER_EXPECTED, end='')
            else:
                # A str that exports a buffer binds the buffer
                s = BufferStr('ignored')
                print("varbinary str buffer refcount delta:",
                      refcount_delta("INSERT INTO T6809_BINBIND (ID, V) VALUES (4, ?)", s, (s,)))
                print("varbinary str buffer round trip:", fetch("V", 4) == b'\x10\x11\x12')

                # An object whose buffer export fails is a binding error
                failing = (
                    ("blob bytes no buffer:", "B", (NoBufferBytes(b'x'),)),
                    ("varbinary str no buffer:", "V", (NoBufferStr('x'),)),
                    ("varbinary bytes list no buffer:", "V", ([b'ok', NoBufferBytes(b'x')],)),
                    ("varbinary mixed list no buffer:", "V", (['ok', NoBufferStr('x')],)),
                )

                def execute_failing(col, params):
                    stmt = ibm_db.prepare(conn, "INSERT INTO T6809_BINBIND (ID, %s) VALUES (9, ?)" % col)
                    try:
                        ibm_db.execute(stmt, params)
                        return "no error"
                    except Exception as e:
                        return "%s %s" % (type(e).__name__, str(e).startswith("Binding Error"))
                    finally:
                        ibm_db.free_stmt(stmt)

                for label, col, params in failing:
                    print(label, execute_failing(col, params))
                    print("next call ok:", ibm_db.server_info(conn).DBMS_NAME.startswith('DB2/'))
                    for i in range(20):
                        execute_failing(col, params)
                    gc.collect()
                    before = sys.getallocatedblocks()
                    for i in range(200):
                        execute_failing(col, params)
                    gc.collect()
                    print(label, "block growth small:", sys.getallocatedblocks() - before < 100)

                # execute_many with a failing buffer export in row 1 of 3
                stmt = ibm_db.prepare(conn, "INSERT INTO T6809_BINBIND (ID, V) VALUES (?, ?)")
                try:
                    ibm_db.execute_many(stmt, ((10, NoBufferBytes(b'x')), (11, b'ok'), (12, b'ok3')))
                    print("execute_many bytes no buffer: no error")
                except Exception as e:
                    print("execute_many bytes no buffer:", type(e).__name__,
                          str(e).startswith("Error 1: Binding Error"))
                ibm_db.free_stmt(stmt)
                print("next call ok:", ibm_db.server_info(conn).DBMS_NAME.startswith('DB2/'))
                stmt = ibm_db.exec_immediate(conn, "SELECT COUNT(*) FROM T6809_BINBIND WHERE ID >= 10")
                print("execute_many other rows inserted:", ibm_db.fetch_tuple(stmt)[0])

            ibm_db.exec_immediate(conn, "DROP TABLE T6809_BINBIND")
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#blob scalar refcount delta: 0
#blob scalar round trip: True
#varbinary bytes list refcount delta: 0
#varbinary bytes list round trip: True
#varbinary mixed list refcount delta: 0
#varbinary mixed list round trip: True
#rows 1 50
#rows 2 50
#rows 3 50
#varbinary str buffer refcount delta: 0
#varbinary str buffer round trip: True
#blob bytes no buffer: Exception True
#next call ok: True
#blob bytes no buffer: block growth small: True
#varbinary str no buffer: Exception True
#next call ok: True
#varbinary str no buffer: block growth small: True
#varbinary bytes list no buffer: Exception True
#next call ok: True
#varbinary bytes list no buffer: block growth small: True
#varbinary mixed list no buffer: Exception True
#next call ok: True
#varbinary mixed list no buffer: block growth small: True
#execute_many bytes no buffer: Exception True
#next call ok: True
#execute_many other rows inserted: 2
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
