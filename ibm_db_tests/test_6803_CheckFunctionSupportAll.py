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

    def test_6803_CheckFunctionSupportAll(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6803)

    def run_test_6803(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if not server.DBMS_NAME.startswith('DB2/'):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            # SQL_API_ALL_FUNCTIONS (0) and SQL_API_ODBC3_ALL_FUNCTIONS (999)
            # make the driver fill an array of flags, not a single value
            for function_id in (0, 999):
                result = ibm_db.check_function_support(conn, function_id)
                print("all functions %d: %s" % (function_id, type(result).__name__))
                print("all functions %d supported: %s" % (function_id, result))

            # 13 is SQL_API_SQLFETCH
            print("SQLFetch supported: %s" % ibm_db.check_function_support(conn, 13))
            print("unknown function: %s" % ibm_db.check_function_support(conn, 12345))

            # The connection is still usable afterwards
            stmt = ibm_db.exec_immediate(conn, "SELECT 1 FROM SYSIBM.SYSDUMMY1")
            print("connection still usable: %s" % ibm_db.fetch_tuple(stmt)[0])
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#all functions 0: bool
#all functions 0 supported: True
#all functions 999: bool
#all functions 999 supported: True
#SQLFetch supported: True
#unknown function: False
#connection still usable: 1
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
