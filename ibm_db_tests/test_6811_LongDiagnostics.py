#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2020
#

from __future__ import print_function
import sys
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions

class IbmDbTestCase(unittest.TestCase):
    def test_6811_LongDiagnostics(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6811)

    def run_test_6811(self):
        conn = ibm_db.connect(config.database, config.user, config.password)
        if conn:
            tab = 'T6811_TAB'
            try:
                ibm_db.exec_immediate(conn, 'DROP TABLE ' + tab)
            except:
                pass
            ibm_db.exec_immediate(conn, 'CREATE TABLE ' + tab + ' (id INTEGER, name VARCHAR(10))')

            # Error text through the statement error buffer (valid-input path).
            try:
                ibm_db.exec_immediate(conn, 'SELECT * FROM T6811_NOSUCHTABLE')
            except Exception:
                print(ibm_db.stmt_errormsg()[-40:])

            # Long object name embedded in the diagnostic.
            longname = 'T6811_' + 'N' * 120
            try:
                ibm_db.exec_immediate(conn, 'SELECT * FROM "%s"' % longname)
            except Exception as e:
                print(str(e).endswith('SQLSTATE=42704 SQLCODE=-204'))

            # execute_many aggregates per-row driver errors and client errors.
            stmt = ibm_db.prepare(conn, 'INSERT INTO ' + tab + ' VALUES (?, ?)')
            try:
                ibm_db.execute_many(stmt, ((1, 'a'), 5, (3, 'c')))
            except Exception as e:
                print(str(e).strip())
            try:
                ibm_db.execute_many(stmt, ((1, 'a'), (2, 'this value is far too long'), (3, 'c')))
            except Exception as e:
                print('too long:', 'SQLSTATE=22001' in str(e) or 'SQLCODE=-302' in str(e) or 'CLI0109E' in str(e))

            # Column error path in field_name/result lookup.
            stmt2 = ibm_db.exec_immediate(conn, 'SELECT id FROM ' + tab)
            print(ibm_db.field_name(stmt2, 7))

            # No pending exception: unrelated calls must still succeed.
            print(ibm_db.exec_immediate(conn, 'INSERT INTO ' + tab + " VALUES (9, 'ok')") is not False)

            ibm_db.exec_immediate(conn, 'DROP TABLE ' + tab)
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#fined name.  SQLSTATE=42704 SQLCODE=-204
#True
#Error 1: Value parameter 2 is not a tuple
#too long: True
#False
#True
#__ZOS_EXPECTED__
#fined name.  SQLSTATE=42704 SQLCODE=-204
#True
#Error 1: Value parameter 2 is not a tuple
#too long: True
#False
#True
#__SYSTEMI_EXPECTED__
#fined name.  SQLSTATE=42704 SQLCODE=-204
#True
#Error 1: Value parameter 2 is not a tuple
#too long: True
#False
#True
#__IDS_EXPECTED__
#fined name.  SQLSTATE=42704 SQLCODE=-204
#True
#Error 1: Value parameter 2 is not a tuple
#too long: True
#False
#True
