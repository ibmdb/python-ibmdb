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

    def test_6807_BindExecuteErrors(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6807)

    def drop(self, conn, sql):
        try:
            ibm_db.exec_immediate(conn, sql)
        except:
            pass

    def drop_all(self, conn):
        self.drop(conn, "DROP PROCEDURE T6807_P")
        self.drop(conn, "DROP TYPE T6807_TSARR")
        self.drop(conn, "DROP TABLE T6807_A")
        self.drop(conn, "DROP TABLE T6807_B")
        self.drop(conn, "DROP TABLE T6807_TS")

    def rows(self, conn, sql):
        stmt = ibm_db.exec_immediate(conn, sql)
        result = []
        row = ibm_db.fetch_tuple(stmt)
        while row:
            result.append(row)
            row = ibm_db.fetch_tuple(stmt)
        return result

    def call(self, label, func, expect=None):
        try:
            print("%s: %r" % (label, func()))
        except Exception as e:
            if expect is not None:
                print("%s: %s, %s %s" % (label, type(e).__name__, expect, expect in str(e)))
            else:
                print("%s: %s: %s" % (label, type(e).__name__, str(e).strip()))

    def run_test_6807(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if not server.DBMS_NAME.startswith('DB2/'):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            self.drop_all(conn)
            ibm_db.exec_immediate(conn, "CREATE TABLE T6807_A (id INTEGER NOT NULL PRIMARY KEY)")
            ibm_db.exec_immediate(conn, "CREATE TABLE T6807_B (a INTEGER, b INTEGER)")
            ibm_db.exec_immediate(conn, "CREATE TABLE T6807_TS (ts TIMESTAMP)")
            ibm_db.exec_immediate(conn, "CREATE TYPE T6807_TSARR AS TIMESTAMP ARRAY[10]")
            ibm_db.exec_immediate(conn, """CREATE PROCEDURE T6807_P(IN v T6807_TSARR)
            LANGUAGE SQL
            BEGIN
            INSERT INTO T6807_TS VALUES (v[1]);
            END""")

            # bind_param after execute() with a tuple failed on the same statement
            ibm_db.exec_immediate(conn, "INSERT INTO T6807_A VALUES (1)")
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_A VALUES (?)")
            self.call("execute duplicate key", lambda: ibm_db.execute(stmt, (1,)), "SQL0803N")
            self.call("bind_param after failed execute", lambda: ibm_db.bind_param(stmt, 1, 2))
            self.call("execute after bind_param", lambda: ibm_db.execute(stmt))
            print("T6807_A rows: %r" % self.rows(conn, "SELECT id FROM T6807_A ORDER BY id"))

            # execute_many with a short row after a row holding None
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_B VALUES (?, ?)")
            self.call("execute_many short last row", lambda: ibm_db.execute_many(stmt, ((1, 2), (3,))))
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_B VALUES (?, ?)")
            self.call("execute_many None then empty row", lambda: ibm_db.execute_many(stmt, ((1, None), ())))
            print("T6807_B rows: %r" % self.rows(conn, "SELECT a, b FROM T6807_B ORDER BY a, b"))
            ibm_db.exec_immediate(conn, "DELETE FROM T6807_B")

            # parameter count does not match the statement, inside an open
            # transaction, so that nothing stops the statement before it runs
            ibm_db.autocommit(conn, ibm_db.SQL_AUTOCOMMIT_OFF)
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_B VALUES (?, ?)")
            self.call("execute 3 params first", lambda: ibm_db.execute(stmt, (1, 2, 3)))
            self.call("execute 2 params", lambda: ibm_db.execute(stmt, (1, 2)))
            self.call("execute 3 params again", lambda: ibm_db.execute(stmt, (5, 6, 7)))
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_B VALUES (?, ?)")
            self.call("bind_param 1 of 2", lambda: ibm_db.bind_param(stmt, 1, 10))
            self.call("execute with 1 of 2 bound", lambda: ibm_db.execute(stmt))
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_B VALUES (?, ?)")
            self.call("execute with nothing bound", lambda: ibm_db.execute(stmt))
            ibm_db.commit(conn)
            ibm_db.autocommit(conn, ibm_db.SQL_AUTOCOMMIT_ON)
            print("T6807_B rows: %r" % self.rows(conn, "SELECT a, b FROM T6807_B ORDER BY a, b"))

            # timestamps: short bytes value, and ISO 8601 'T' in an array
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_TS VALUES (?)")
            self.call("bind_param short bytes timestamp", lambda: ibm_db.bind_param(stmt, 1, b'2024'))
            self.call("execute short bytes timestamp", lambda: ibm_db.execute(stmt), "SQLSTATE 22007")
            self.call("execute empty bytes timestamp", lambda: ibm_db.execute(stmt, (b'',)), "SQLSTATE 22007")
            stmt = ibm_db.prepare(conn, "INSERT INTO T6807_TS VALUES (?)")
            self.call("execute bytes timestamp with T", lambda: ibm_db.execute(stmt, (b'2001-02-03T04:05:06.000007',)))
            stmt = ibm_db.prepare(conn, "CALL T6807_P(?)")
            ibm_db.bind_param(stmt, 1, ['2002-03-04T05:06:07.000008'])
            self.call("array timestamp with T", lambda: ibm_db.execute(stmt))
            # lists bound with a precision too small for a timestamp
            def bind_list_precision_4(values):
                stmt = ibm_db.prepare(conn, "INSERT INTO T6807_TS VALUES (?)")
                ibm_db.bind_param(stmt, 1, values, ibm_db.SQL_PARAM_INPUT, ibm_db.SQL_TYPE_TIMESTAMP, 4, 0)
                return ibm_db.execute(stmt)
            self.call("str list timestamp precision 4", lambda: bind_list_precision_4(['2024-01-01T10:00:00']), "SQLSTATE 22007")
            self.call("bytes list timestamp precision 4", lambda: bind_list_precision_4([b'2024']), "SQLSTATE 22007")
            print("T6807_TS rows: %r" % self.rows(conn, "SELECT ts FROM T6807_TS ORDER BY ts"))

            self.drop_all(conn)
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#execute duplicate key: Exception, SQL0803N True
#bind_param after failed execute: True
#execute after bind_param: True
#T6807_A rows: [(1,), (2,)]
#execute_many short last row: Exception: Error 1: Value parameter tuple 2 has fewer parameters than previous tuple
#execute_many None then empty row: Exception: Error 1: Value parameter tuple 2 has fewer parameters than previous tuple
#T6807_B rows: [(1, 2), (1, None)]
#execute 3 params first: Exception: 3 params bound not matching 2 required
#execute 2 params: True
#execute 3 params again: Exception: 3 params bound not matching 2 required
#bind_param 1 of 2: True
#execute with 1 of 2 bound: Exception: 1 params bound not matching 2 required
#execute with nothing bound: Exception: Parameters not bound
#T6807_B rows: [(1, 2)]
#bind_param short bytes timestamp: True
#execute short bytes timestamp: Exception, SQLSTATE 22007 True
#execute empty bytes timestamp: Exception, SQLSTATE 22007 True
#execute bytes timestamp with T: True
#array timestamp with T: True
#str list timestamp precision 4: Exception, SQLSTATE 22007 True
#bytes list timestamp precision 4: Exception, SQLSTATE 22007 True
#T6807_TS rows: [(datetime.datetime(2001, 2, 3, 4, 5, 6, 7),), (datetime.datetime(2002, 3, 4, 5, 6, 7, 8),)]
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
