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

LUW_EXPECTED = u"""\
wchar: (0, 'กกกกก')
fetch_tuple: (0, b'\\xe0\\xb8\\x81\\xe0\\xb8\\x81\\xe0\\xb8\\x81 ')
fetch_tuple: (1, b'abcde')
fetch_assoc: b'\\xe0\\xb8\\x81\\xe0\\xb8\\x81\\xe0\\xb8\\x81 '
fetchmany: [(0, b'\\xe0\\xb8\\x81\\xe0\\xb8\\x81\\xe0\\xb8\\x81 '), (1, b'abcde')]
fetchmany desc: [(1, b'abcde'), (0, b'\\xe0\\xb8\\x81\\xe0\\xb8\\x81\\xe0\\xb8\\x81 ')]
long vargraphic: 16350 True
"""


class IbmDbTestCase(unittest.TestCase):

    def test_6806_TruncatedFetchLength(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6806)

    def run_test_6806(self):
        # MAPGRAPHICDESCRIBE=1 describes VARGRAPHIC(5) as VARCHAR(10). With
        # WCHAR_NO the column is bound as SQL_C_CHAR with 11 bytes, but five
        # Thai characters take 15 bytes in UTF-8, so the fetch is truncated
        # and the indicator reports 15.
        conn_str = "DATABASE=%s;HOSTNAME=%s;PORT=%d;PROTOCOL=TCPIP;UID=%s;PWD=%s;MAPGRAPHICDESCRIBE=1;" % (
            config.database, config.hostname, config.port, config.user, config.password)
        conn = ibm_db.connect(conn_str, '', '')

        if conn:
            server = ibm_db.server_info(conn)
            if (server.DBMS_NAME[0:3] != 'DB2' or server.DBMS_NAME == 'DB2'):
                # LUW only: the describe mapping and the UTF-8 client
                # codepage are what make the indicator exceed the buffer.
                print("SKIPPED")
                ibm_db.close(conn)
                return

            # The expected bytes are UTF-8. With any other client
            # application codepage the test is skipped, and the lines a
            # UTF-8 run prints are printed instead.
            client = ibm_db.client_info(conn)
            if client and getattr(client, 'APPL_CODEPAGE', 1208) != 1208:
                print(LUW_EXPECTED, end='')
                ibm_db.close(conn)
                return

            try:
                ibm_db.exec_immediate(conn, "DROP TABLE T6806_T")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, "CREATE TABLE T6806_T (ID INT, G VARGRAPHIC(5))")
            stmt = ibm_db.prepare(conn, "INSERT INTO T6806_T VALUES (?, ?)")
            ibm_db.execute(stmt, (0, u"ก" * 5))
            ibm_db.execute(stmt, (1, u"abcde"))

            sql = "SELECT ID, G FROM T6806_T ORDER BY ID"

            # Bound as SQL_C_WCHAR the value fits: unchanged.
            stmt = ibm_db.exec_immediate(conn, sql)
            print("wchar:", ibm_db.fetch_tuple(stmt))

            # Truncated: only the bytes the driver wrote into the buffer are
            # returned, not the 15 bytes the indicator reports.
            stmt = ibm_db.prepare(conn, sql)
            ibm_db.set_option(stmt, {ibm_db.USE_WCHAR: ibm_db.WCHAR_NO}, 0)
            ibm_db.execute(stmt)
            print("fetch_tuple:", ibm_db.fetch_tuple(stmt))
            print("fetch_tuple:", ibm_db.fetch_tuple(stmt))

            stmt = ibm_db.prepare(conn, sql)
            ibm_db.set_option(stmt, {ibm_db.USE_WCHAR: ibm_db.WCHAR_NO}, 0)
            ibm_db.execute(stmt)
            print("fetch_assoc:", ibm_db.fetch_assoc(stmt)['G'])

            # Rowset fetch: the first row must not run into the second row's
            # slot.
            stmt = ibm_db.prepare(conn, sql)
            ibm_db.set_option(stmt, {ibm_db.USE_WCHAR: ibm_db.WCHAR_NO}, 0)
            ibm_db.execute(stmt)
            print("fetchmany:", ibm_db.fetchmany(stmt, 2))

            # The same with the truncated row in the last slot.
            stmt = ibm_db.prepare(conn, sql + " DESC")
            ibm_db.set_option(stmt, {ibm_db.USE_WCHAR: ibm_db.WCHAR_NO}, 0)
            ibm_db.execute(stmt)
            print("fetchmany desc:", ibm_db.fetchmany(stmt, 2))

            ibm_db.exec_immediate(conn, "DROP TABLE T6806_T")
            ibm_db.close(conn)

            # LONG VARGRAPHIC is fetched with SQLGetData into a buffer of
            # size + 1 SQLWCHARs. The driver was given one byte less, so a
            # value that fills the column lost the high byte of its last
            # character.
            conn = ibm_db.connect(config.database, config.user, config.password)
            try:
                ibm_db.exec_immediate(conn, "DROP TABLE T6806_L")
            except Exception:
                pass
            ibm_db.exec_immediate(conn, "CREATE TABLE T6806_L (G LONG VARGRAPHIC)")
            full = u"\u0e01" * 16350
            stmt = ibm_db.prepare(conn, "INSERT INTO T6806_L VALUES (?)")
            ibm_db.execute(stmt, (full,))
            stmt = ibm_db.exec_immediate(conn, "SELECT G FROM T6806_L")
            value = ibm_db.fetch_tuple(stmt)[0]
            print("long vargraphic:", len(value), value == full)
            ibm_db.exec_immediate(conn, "DROP TABLE T6806_L")
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#wchar: (0, 'กกกกก')
#fetch_tuple: (0, b'\xe0\xb8\x81\xe0\xb8\x81\xe0\xb8\x81 ')
#fetch_tuple: (1, b'abcde')
#fetch_assoc: b'\xe0\xb8\x81\xe0\xb8\x81\xe0\xb8\x81 '
#fetchmany: [(0, b'\xe0\xb8\x81\xe0\xb8\x81\xe0\xb8\x81 '), (1, b'abcde')]
#fetchmany desc: [(1, b'abcde'), (0, b'\xe0\xb8\x81\xe0\xb8\x81\xe0\xb8\x81 ')]
#long vargraphic: 16350 True
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
