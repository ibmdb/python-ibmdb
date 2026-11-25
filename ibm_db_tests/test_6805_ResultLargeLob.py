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

    def test_6805_ResultLargeLob(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6805)

    def fetch(self, conn, row_id, col, api):
        sql = "SELECT b, c FROM T6805_LOB WHERE id = %d" % row_id
        stmt = ibm_db.exec_immediate(conn, sql)
        if api == "result":
            ibm_db.fetch_row(stmt)
            value = ibm_db.result(stmt, col)
        elif api == "fetch_tuple":
            value = ibm_db.fetch_tuple(stmt)[col]
        else:
            value = ibm_db.fetchmany(stmt, 1)[0][col]
        ibm_db.free_stmt(stmt)
        return value

    def check(self, conn, row_id, blob, clob, apis):
        for api in apis:
            value = self.fetch(conn, row_id, 0, api)
            print("%s BLOB(%d): %d bytes, same: %s" % (api, len(blob), len(value), value == blob))
            value = self.fetch(conn, row_id, 1, api)
            print("%s CLOB(%d): %d chars, same: %s" % (api, len(clob), len(value), value == clob))

    def run_test_6805(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if not server.DBMS_NAME.startswith('DB2/'):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            try:
                ibm_db.exec_immediate(conn, "DROP TABLE T6805_LOB")
            except:
                pass
            ibm_db.exec_immediate(conn, "CREATE TABLE T6805_LOB (id INTEGER, b BLOB(2M), c CLOB(2M))")

            # Larger than the 10240-byte first SQLGetData chunk.
            blob = bytes(range(256)) * 78 + b'xy' * 16
            clob = "abcdefghij" * 2500
            # Larger than 1 MB: with StreamGetData=1, CLI reports SQL_NO_TOTAL
            # instead of the length when the value is streamed.
            big_blob = bytes(range(256)) * 4296 + b'xy' * 112
            big_clob = "abcdefghij" * 110000
            stmt = ibm_db.prepare(conn, "INSERT INTO T6805_LOB VALUES (?, ?, ?)")
            ibm_db.execute(stmt, (1, blob, clob))
            ibm_db.execute(stmt, (2, blob[:100], clob[:100]))
            ibm_db.execute(stmt, (3, big_blob, big_clob))
            ibm_db.free_stmt(stmt)

            self.check(conn, 1, blob, clob, ("result", "fetch_tuple"))
            self.check(conn, 2, blob[:100], clob[:100], ("result",))

            conn_str = "DATABASE=%s;HOSTNAME=%s;PORT=%d;PROTOCOL=TCPIP;UID=%s;PWD=%s;StreamGetData=1;" % (
                config.database, config.hostname, config.port, config.user, config.password)
            stream_conn = ibm_db.connect(conn_str, "", "")
            self.check(stream_conn, 3, big_blob, big_clob, ("result", "fetch_tuple", "fetchmany"))
            ibm_db.close(stream_conn)

            ibm_db.exec_immediate(conn, "DROP TABLE T6805_LOB")
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#result BLOB(20000): 20000 bytes, same: True
#result CLOB(25000): 25000 chars, same: True
#fetch_tuple BLOB(20000): 20000 bytes, same: True
#fetch_tuple CLOB(25000): 25000 chars, same: True
#result BLOB(100): 100 bytes, same: True
#result CLOB(100): 100 chars, same: True
#result BLOB(1100000): 1100000 bytes, same: True
#result CLOB(1100000): 1100000 chars, same: True
#fetch_tuple BLOB(1100000): 1100000 bytes, same: True
#fetch_tuple CLOB(1100000): 1100000 chars, same: True
#fetchmany BLOB(1100000): 1100000 bytes, same: True
#fetchmany CLOB(1100000): 1100000 chars, same: True
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
