#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2026
#

from __future__ import print_function
import sys
import unittest
import ibm_db
import ibm_db_dbi
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_executemany_restores_autocommit_DBI(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_executemany_restores_autocommit_DBI)

    def run_test_executemany_restores_autocommit_DBI(self):
        conn = ibm_db_dbi.connect(config.database, config.user, config.password)
        conn.set_autocommit(True)
        cur = conn.cursor()

        try:
            cur.execute("DROP TABLE EXECMANY_AC")
        except Exception:
            pass
        cur.execute("CREATE TABLE EXECMANY_AC (id INT NOT NULL PRIMARY KEY)")

        print("autocommit before: %d" % ibm_db.autocommit(conn.conn_handler))

        # The second row repeats the primary key, so the batch fails.
        try:
            cur.executemany("INSERT INTO EXECMANY_AC (id) VALUES (?)", [(1,), (1,)])
            print("executemany succeeded")
        except Exception:
            print("executemany failed")

        print("autocommit after: %d" % ibm_db.autocommit(conn.conn_handler))

        cur.execute("SELECT COUNT(*) FROM EXECMANY_AC")
        print("rows after failed batch: %d" % cur.fetchone()[0])

        cur.execute("DROP TABLE EXECMANY_AC")
        conn.close()

#__END__
#__LUW_EXPECTED__
#autocommit before: 1
#executemany failed
#autocommit after: 1
#rows after failed batch: 0
#__ZOS_EXPECTED__
#autocommit before: 1
#executemany failed
#autocommit after: 1
#rows after failed batch: 0
#__SYSTEMI_EXPECTED__
#autocommit before: 1
#executemany failed
#autocommit after: 1
#rows after failed batch: 0
#__IDS_EXPECTED__
#autocommit before: 1
#executemany failed
#autocommit after: 1
#rows after failed batch: 0
