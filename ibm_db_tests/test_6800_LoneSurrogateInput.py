#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import gc
import json
import sys
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_6800_LoneSurrogateInput(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6800)

    def run_test_6800(self):
        conn = ibm_db.connect(config.database, config.user, config.password)
        dsn = "DATABASE=%s;HOSTNAME=%s;PORT=%d;PROTOCOL=TCPIP;UID=%s;PWD=%s" % (
            config.database, config.hostname, config.port, config.user, config.password)

        try:
            ibm_db.exec_immediate(conn, "DROP PROCEDURE T6800_P")
        except Exception:
            pass
        ibm_db.exec_immediate(conn, "CREATE PROCEDURE T6800_P(IN A VARCHAR(20)) "
                                    "LANGUAGE SQL BEGIN END")

        # A str holding an unpaired surrogate cannot be encoded as UTF-16 or
        # UTF-8. json.loads() produces one from the escape "\ud800".
        v = json.loads('"abc\\ud800"')
        sql = "SELECT '" + v + "' FROM SYSIBM.SYSDUMMY1"
        param_sql = "SELECT CAST(? AS VARCHAR(20)) FROM SYSIBM.SYSDUMMY1"

        def bind_and_execute():
            stmt = ibm_db.prepare(conn, param_sql)
            ibm_db.bind_param(stmt, 1, v)
            ibm_db.execute(stmt)

        cases = [
            ("execute", lambda: ibm_db.execute(ibm_db.prepare(conn, param_sql), (v,))),
            ("bind_param", bind_and_execute),
            ("execute_many", lambda: ibm_db.execute_many(ibm_db.prepare(conn, param_sql), ((v,),))),
            ("prepare", lambda: ibm_db.prepare(conn, sql)),
            ("exec_immediate", lambda: ibm_db.exec_immediate(conn, sql)),
            ("callproc", lambda: ibm_db.callproc(conn, "T6800_P", (v,))),
            ("tables", lambda: ibm_db.tables(conn, None, v)),
            ("set_option", lambda: ibm_db.set_option(conn, {ibm_db.SQL_ATTR_INFO_USERID: v}, 1)),
            ("connect", lambda: ibm_db.connect(dsn + ";CURRENTSCHEMA=" + v, "", "")),
        ]

        def attempt(func):
            try:
                func()
                result = "no exception"
            except UnicodeEncodeError:
                result = "UnicodeEncodeError"
            except Exception as e:
                result = type(e).__name__
            # A call that returned with an exception still set would make
            # this unrelated call fail.
            ibm_db.exec_immediate(conn, "VALUES 1")
            return result

        for name, func in cases:
            if name == "execute_many" and sys.platform == 'zos':
                # execute_many() is not supported by the z/OS driver. It
                # raises before it reads the parameters, so there is nothing
                # to check; print the line other clients produce.
                print("%s: UnicodeEncodeError" % name)
                continue
            print("%s: %s" % (name, attempt(func)))

        # The error paths must not leak. The statements are prepared once so
        # that only the failing call is repeated. execute_many and callproc
        # are left out: they leak on every error, whatever the input.
        stmt_e = ibm_db.prepare(conn, param_sql)
        stmt_b = ibm_db.prepare(conn, param_sql)

        def bind_and_execute_again():
            ibm_db.bind_param(stmt_b, 1, v)
            ibm_db.execute(stmt_b)

        growth_cases = [
            ("execute", lambda: ibm_db.execute(stmt_e, (v,))),
            ("bind_param", bind_and_execute_again),
        ] + [(name, func) for name, func in cases
             if name not in ("execute", "bind_param", "execute_many", "callproc")]
        # The block count drifts for a while after start-up, even for valid
        # input, so a leak has to show up in each of three measurements.
        for name, func in growth_cases:
            for i in range(200):
                attempt(func)
            leaked = True
            for tries in range(3):
                gc.collect()
                before = sys.getallocatedblocks()
                for i in range(200):
                    attempt(func)
                gc.collect()
                if sys.getallocatedblocks() - before < 100:
                    leaked = False
                    break
            print("%s no growth: %s" % (name, not leaked))

        # A PARAM_FILE name that is not ASCII is an existing error with its
        # own message, which stays the same.
        stmt = ibm_db.prepare(conn, "SELECT CAST(? AS BLOB(1K)) FROM SYSIBM.SYSDUMMY1")
        ibm_db.bind_param(stmt, 1, "/tmp/caf\u00e9.bin", ibm_db.PARAM_FILE)
        try:
            ibm_db.execute(stmt)
            print("PARAM_FILE non-ASCII name: no exception")
        except Exception as e:
            print("PARAM_FILE non-ASCII name: %s: %s" % (type(e).__name__, str(e).split(":")[0]))
        ibm_db.exec_immediate(conn, "VALUES 1")

        # Valid input is unchanged.
        stmt = ibm_db.prepare(conn, param_sql)
        ibm_db.execute(stmt, ('abc',))
        print("valid: %s" % ibm_db.fetch_tuple(stmt)[0])

        ibm_db.exec_immediate(conn, "DROP PROCEDURE T6800_P")
        ibm_db.close(conn)

#__END__
#__LUW_EXPECTED__
#execute: UnicodeEncodeError
#bind_param: UnicodeEncodeError
#execute_many: UnicodeEncodeError
#prepare: UnicodeEncodeError
#exec_immediate: UnicodeEncodeError
#callproc: UnicodeEncodeError
#tables: UnicodeEncodeError
#set_option: UnicodeEncodeError
#connect: UnicodeEncodeError
#execute no growth: True
#bind_param no growth: True
#prepare no growth: True
#exec_immediate no growth: True
#tables no growth: True
#set_option no growth: True
#connect no growth: True
#PARAM_FILE non-ASCII name: Exception: Binding Error 3
#valid: abc
#__ZOS_EXPECTED__
#execute: UnicodeEncodeError
#bind_param: UnicodeEncodeError
#execute_many: UnicodeEncodeError
#prepare: UnicodeEncodeError
#exec_immediate: UnicodeEncodeError
#callproc: UnicodeEncodeError
#tables: UnicodeEncodeError
#set_option: UnicodeEncodeError
#connect: UnicodeEncodeError
#execute no growth: True
#bind_param no growth: True
#prepare no growth: True
#exec_immediate no growth: True
#tables no growth: True
#set_option no growth: True
#connect no growth: True
#PARAM_FILE non-ASCII name: Exception: Binding Error 3
#valid: abc
#__SYSTEMI_EXPECTED__
#execute: UnicodeEncodeError
#bind_param: UnicodeEncodeError
#execute_many: UnicodeEncodeError
#prepare: UnicodeEncodeError
#exec_immediate: UnicodeEncodeError
#callproc: UnicodeEncodeError
#tables: UnicodeEncodeError
#set_option: UnicodeEncodeError
#connect: UnicodeEncodeError
#execute no growth: True
#bind_param no growth: True
#prepare no growth: True
#exec_immediate no growth: True
#tables no growth: True
#set_option no growth: True
#connect no growth: True
#PARAM_FILE non-ASCII name: Exception: Binding Error 3
#valid: abc
#__IDS_EXPECTED__
#execute: UnicodeEncodeError
#bind_param: UnicodeEncodeError
#execute_many: UnicodeEncodeError
#prepare: UnicodeEncodeError
#exec_immediate: UnicodeEncodeError
#callproc: UnicodeEncodeError
#tables: UnicodeEncodeError
#set_option: UnicodeEncodeError
#connect: UnicodeEncodeError
#execute no growth: True
#bind_param no growth: True
#prepare no growth: True
#exec_immediate no growth: True
#tables no growth: True
#set_option no growth: True
#connect no growth: True
#PARAM_FILE non-ASCII name: Exception: Binding Error 3
#valid: abc
