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

    def test_6804_FreeResultRebind(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6804)

    def run_test_6804(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            try:
                ibm_db.exec_immediate(conn, "DROP TABLE T6804_ROWS")
            except:
                pass
            ibm_db.exec_immediate(conn, "CREATE TABLE T6804_ROWS (ID INTEGER, NAME VARCHAR(20))")
            for i in range(1, 5):
                ibm_db.exec_immediate(conn, "INSERT INTO T6804_ROWS VALUES (%d, 'name%d')" % (i, i))

            stmt = ibm_db.prepare(conn, "SELECT ID, NAME FROM T6804_ROWS WHERE ID > ? ORDER BY ID")

            # fetch_tuple binds the columns to buffers owned by the statement.
            ibm_db.execute(stmt, (0,))
            print("fetch_tuple: %s" % (ibm_db.fetch_tuple(stmt),))

            # free_result frees those buffers. fetch_row does not bind columns,
            # so after a new execute the driver must not write into them.
            print("free_result: %s" % ibm_db.free_result(stmt))
            ibm_db.execute(stmt, (1,))
            print("fetch_row: %s" % ibm_db.fetch_row(stmt))
            print("result: %s %s" % (ibm_db.result(stmt, 0), ibm_db.result(stmt, 1)))
            print("fetch_row: %s" % ibm_db.fetch_row(stmt))
            print("result: %s %s" % (ibm_db.result(stmt, 0), ibm_db.result(stmt, 1)))

            print("free_result: %s" % ibm_db.free_result(stmt))
            ibm_db.execute(stmt, (3,))
            print("fetch_assoc: %s" % ibm_db.fetch_assoc(stmt))

            ibm_db.free_stmt(stmt)
            ibm_db.exec_immediate(conn, "DROP TABLE T6804_ROWS")
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#fetch_tuple: (1, 'name1')
#free_result: True
#fetch_row: True
#result: 2 name2
#fetch_row: True
#result: 3 name3
#free_result: True
#fetch_assoc: {'ID': 4, 'NAME': 'name4'}
#__ZOS_EXPECTED__
#fetch_tuple: (1, 'name1')
#free_result: True
#fetch_row: True
#result: 2 name2
#fetch_row: True
#result: 3 name3
#free_result: True
#fetch_assoc: {'ID': 4, 'NAME': 'name4'}
#__SYSTEMI_EXPECTED__
#fetch_tuple: (1, 'name1')
#free_result: True
#fetch_row: True
#result: 2 name2
#fetch_row: True
#result: 3 name3
#free_result: True
#fetch_assoc: {'ID': 4, 'NAME': 'name4'}
#__IDS_EXPECTED__
#fetch_tuple: (1, 'name1')
#free_result: True
#fetch_row: True
#result: 2 name2
#fetch_row: True
#result: 3 name3
#free_result: True
#fetch_assoc: {'id': 4, 'name': 'name4'}
