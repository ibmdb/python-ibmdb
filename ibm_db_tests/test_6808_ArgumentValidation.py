#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import gc
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_debug_open_failure_disables_logging(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "missing", "debug.log")
            script = (
                "import os, sys\n"
                "if sys.platform == 'win32' and os.environ.get('IBM_DB_HOME'):\n"
                "    dll_dir = os.add_dll_directory(os.path.join(os.environ['IBM_DB_HOME'], 'bin'))\n"
                "import ibm_db\n"
                "try:\n"
                "    ibm_db.debug(sys.argv[1])\n"
                "except OSError:\n"
                "    pass\n"
                "else:\n"
                "    raise AssertionError('debug did not raise OSError')\n"
                "ibm_db.debug(False)\n"
            )
            result = subprocess.run(
                [sys.executable, "-c", script, path],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("Failed to open log file:", result.stdout)

    def test_coordinated_failed_connection_releases_arguments(self):
        env = ibm_db.alloc_env_handle()
        dsn = "".join(("x" * 999, "x"))
        user = "".join(("test", "_user"))
        password = "".join(("test", "_password"))
        before = tuple(sys.getrefcount(value) for value in (dsn, user, password))
        try:
            for _ in range(10):
                with self.assertRaises(Exception):
                    ibm_db.connect_coordinated(env, dsn, user, password)
            after = tuple(sys.getrefcount(value) for value in (dsn, user, password))
            self.assertEqual(after, before)
        finally:
            ibm_db.free_env_handle(env)

    def test_6808_ArgumentValidation(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6808)

    def run_test_6808(self):
        conn = ibm_db.connect(config.database, config.user, config.password)
        sql = "SELECT 1 FROM SYSIBM.SYSDUMMY1"

        def attempt(label, func):
            try:
                result = func()
                print("%s: returned %r" % (label, result))
            except Exception as e:
                print("%s: %s" % (label, type(e).__name__))
            # No exception may be left pending after a clean error.
            print("active: %s" % ibm_db.active(conn))

        def errmsg(label, func):
            try:
                func()
                print("%s: no error" % label)
            except Exception as e:
                print("%s: %s: %s" % (label, type(e).__name__, e))

        def growth(label, func, n=200):
            for i in range(n):
                func()
            gc.collect()
            before = sys.getallocatedblocks()
            for i in range(n):
                func()
            gc.collect()
            grew = sys.getallocatedblocks() - before
            print("%s growth ok: %s" % (label, grew < n // 2))

        def quiet(func):
            def run():
                try:
                    func()
                except Exception:
                    pass
            return run

        # debug() with no argument, with a name that cannot be encoded as
        # UTF-8, and with a type it does not accept.
        attempt("debug()", lambda: ibm_db.debug())
        attempt("debug(surrogate)", lambda: ibm_db.debug("x\udc80"))
        attempt("debug(5)", lambda: ibm_db.debug(5))
        print("debug(False): %s" % ibm_db.debug(False))

        # debug() must keep its own copy of the log file name. The name below
        # is a temporary string that is freed as soon as debug() returns.
        tmp = tempfile.mkdtemp()
        try:
            ibm_db.debug(tmp + "/" + "a")
            churn = [os.path.join(tmp, "b") for i in range(1000)]
            del churn
            gc.collect()
            stmt = ibm_db.prepare(conn, sql)
            ibm_db.debug(False)
            with open(os.path.join(tmp, "a"), "rb") as f:
                print("log file has Preparing: %s" % (b"Preparing" in f.read()))
            log = os.path.join(tmp, "c")
            # Setting the same file name again reuses the kept copy.
            growth("debug(file)", lambda: ibm_db.debug(log))
            ibm_db.debug(False)
        finally:
            ibm_db.debug(False)
            shutil.rmtree(tmp, ignore_errors=True)

        # get_option() on an object that is not a statement handle.
        errmsg("get_option(bytes)", lambda: ibm_db.get_option(b"A" * 200, ibm_db.SQL_ATTR_ROW_ARRAY_SIZE, 0))
        print("active: %s" % ibm_db.active(conn))
        print("get_option(stmt): %s" % ibm_db.get_option(stmt, ibm_db.SQL_ATTR_ROW_ARRAY_SIZE, 0))

        # Options that are not a dictionary.
        errmsg("set_option(stmt, 5)", lambda: ibm_db.set_option(stmt, 5, 0))
        print("active: %s" % ibm_db.active(conn))
        errmsg("set_option(conn, 5)", lambda: ibm_db.set_option(conn, 5, 1))
        print("active: %s" % ibm_db.active(conn))
        errmsg("prepare(options=5)", lambda: ibm_db.prepare(conn, sql, 5))
        print("active: %s" % ibm_db.active(conn))
        errmsg("exec_immediate(options=5)", lambda: ibm_db.exec_immediate(conn, sql, 5))
        print("active: %s" % ibm_db.active(conn))
        print("set_option(stmt, dict): %s" % ibm_db.set_option(stmt, {ibm_db.SQL_ATTR_QUERY_TIMEOUT: 5}, 0))
        print("get_option(stmt): %s" % ibm_db.get_option(stmt, ibm_db.SQL_ATTR_QUERY_TIMEOUT, 0))

        # callproc() with a procedure name that is not a str.
        errmsg("callproc(bytes, params)", lambda: ibm_db.callproc(conn, b"P", (1,)))
        print("active: %s" % ibm_db.active(conn))
        errmsg("callproc(bytes)", lambda: ibm_db.callproc(conn, b"P"))
        print("active: %s" % ibm_db.active(conn))

        # createdb() with a mode that cannot be converted. The error is
        # raised before any database is created.
        attempt("createdb(mode=5)", lambda: ibm_db.createdb(conn, "T6808DB", "UTF-8", 5))
        attempt("createdb(mode=None)", lambda: ibm_db.createdb(conn, "T6808DB", "UTF-8", None))

        # connect_coordinated() with a user or password that is not a str.
        env = ibm_db.alloc_env_handle()
        attempt("connect_coordinated(None user)", lambda: ibm_db.connect_coordinated(env, "x", None, None))
        attempt("connect_coordinated(None password)", lambda: ibm_db.connect_coordinated(env, "x", "u", None))
        errmsg("connect_coordinated(None database)", lambda: ibm_db.connect_coordinated(env, None, "u", "p"))
        # A new database string each time, so a reference left on it shows.
        growth("connect_coordinated", quiet(lambda: ibm_db.connect_coordinated(env, "_".join(("T6808", "DB")), None, None)))
        ibm_db.free_env_handle(env)

        # A column name the client code page returns as bytes that are not
        # valid UTF-8 (the client code page is set to ISO 8859-1 here).
        conn819 = ibm_db.connect(config.database, config.user, config.password,
                                 {ibm_db.SQL_ATTR_CLIENT_CODEPAGE: 819})
        name_sql = 'SELECT 1 AS "CAF\u00c9" FROM SYSIBM.SYSDUMMY1'
        attempt("fetch_assoc(latin-1 name)", lambda: ibm_db.fetch_assoc(ibm_db.exec_immediate(conn819, name_sql)))
        attempt("fetch_both(latin-1 name)", lambda: ibm_db.fetch_both(ibm_db.exec_immediate(conn819, name_sql)))
        print("fetch_tuple: %s" % (ibm_db.fetch_tuple(ibm_db.exec_immediate(conn819, name_sql)),))
        # Re-execute one statement so that only the failing fetch repeats.
        stmt819 = ibm_db.prepare(conn819, name_sql)

        def execute_and_fetch():
            ibm_db.execute(stmt819)
            ibm_db.fetch_assoc(stmt819)
        growth("fetch_assoc", quiet(execute_and_fetch), 1000)
        ibm_db.free_stmt(stmt819)
        ibm_db.close(conn819)
        print("fetch_assoc: %s" % ascii(ibm_db.fetch_assoc(ibm_db.exec_immediate(conn, name_sql))))

        ibm_db.free_stmt(stmt)
        ibm_db.close(conn)

#__END__
#__LUW_EXPECTED__
#debug(): TypeError
#active: True
#debug(surrogate): UnicodeEncodeError
#active: True
#debug(5): TypeError
#active: True
#debug(False): None
#log file has Preparing: True
#debug(file) growth ok: True
#get_option(bytes): Exception: Supplied statement object parameter is invalid
#active: True
#get_option(stmt): 1000
#set_option(stmt, 5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(conn, 5): Exception: options Parameter must be of type dictionary
#active: True
#prepare(options=5): Exception: options Parameter must be of type dictionary
#active: True
#exec_immediate(options=5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(stmt, dict): True
#get_option(stmt): 5
#callproc(bytes, params): Exception: Procedure name must be a string
#active: True
#callproc(bytes): Exception: Procedure name must be a string
#active: True
#createdb(mode=5): TypeError
#active: True
#createdb(mode=None): TypeError
#active: True
#connect_coordinated(None user): TypeError
#active: True
#connect_coordinated(None password): TypeError
#active: True
#connect_coordinated(None database): Exception: Database parameter is required
#connect_coordinated growth ok: True
#fetch_assoc(latin-1 name): UnicodeDecodeError
#active: True
#fetch_both(latin-1 name): UnicodeDecodeError
#active: True
#fetch_tuple: (1,)
#fetch_assoc growth ok: True
#fetch_assoc: {'CAF\xc9': 1}
#__ZOS_EXPECTED__
#debug(): TypeError
#active: True
#debug(surrogate): UnicodeEncodeError
#active: True
#debug(5): TypeError
#active: True
#debug(False): None
#log file has Preparing: True
#debug(file) growth ok: True
#get_option(bytes): Exception: Supplied statement object parameter is invalid
#active: True
#get_option(stmt): 1000
#set_option(stmt, 5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(conn, 5): Exception: options Parameter must be of type dictionary
#active: True
#prepare(options=5): Exception: options Parameter must be of type dictionary
#active: True
#exec_immediate(options=5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(stmt, dict): True
#get_option(stmt): 5
#callproc(bytes, params): Exception: Procedure name must be a string
#active: True
#callproc(bytes): Exception: Procedure name must be a string
#active: True
#createdb(mode=5): TypeError
#active: True
#createdb(mode=None): TypeError
#active: True
#connect_coordinated(None user): TypeError
#active: True
#connect_coordinated(None password): TypeError
#active: True
#connect_coordinated(None database): Exception: Database parameter is required
#connect_coordinated growth ok: True
#fetch_assoc(latin-1 name): UnicodeDecodeError
#active: True
#fetch_both(latin-1 name): UnicodeDecodeError
#active: True
#fetch_tuple: (1,)
#fetch_assoc growth ok: True
#fetch_assoc: {'CAF\xc9': 1}
#__SYSTEMI_EXPECTED__
#debug(): TypeError
#active: True
#debug(surrogate): UnicodeEncodeError
#active: True
#debug(5): TypeError
#active: True
#debug(False): None
#log file has Preparing: True
#debug(file) growth ok: True
#get_option(bytes): Exception: Supplied statement object parameter is invalid
#active: True
#get_option(stmt): 1000
#set_option(stmt, 5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(conn, 5): Exception: options Parameter must be of type dictionary
#active: True
#prepare(options=5): Exception: options Parameter must be of type dictionary
#active: True
#exec_immediate(options=5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(stmt, dict): True
#get_option(stmt): 5
#callproc(bytes, params): Exception: Procedure name must be a string
#active: True
#callproc(bytes): Exception: Procedure name must be a string
#active: True
#createdb(mode=5): TypeError
#active: True
#createdb(mode=None): TypeError
#active: True
#connect_coordinated(None user): TypeError
#active: True
#connect_coordinated(None password): TypeError
#active: True
#connect_coordinated(None database): Exception: Database parameter is required
#connect_coordinated growth ok: True
#fetch_assoc(latin-1 name): UnicodeDecodeError
#active: True
#fetch_both(latin-1 name): UnicodeDecodeError
#active: True
#fetch_tuple: (1,)
#fetch_assoc growth ok: True
#fetch_assoc: {'CAF\xc9': 1}
#__IDS_EXPECTED__
#debug(): TypeError
#active: True
#debug(surrogate): UnicodeEncodeError
#active: True
#debug(5): TypeError
#active: True
#debug(False): None
#log file has Preparing: True
#debug(file) growth ok: True
#get_option(bytes): Exception: Supplied statement object parameter is invalid
#active: True
#get_option(stmt): 1000
#set_option(stmt, 5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(conn, 5): Exception: options Parameter must be of type dictionary
#active: True
#prepare(options=5): Exception: options Parameter must be of type dictionary
#active: True
#exec_immediate(options=5): Exception: options Parameter must be of type dictionary
#active: True
#set_option(stmt, dict): True
#get_option(stmt): 5
#callproc(bytes, params): Exception: Procedure name must be a string
#active: True
#callproc(bytes): Exception: Procedure name must be a string
#active: True
#createdb(mode=5): TypeError
#active: True
#createdb(mode=None): TypeError
#active: True
#connect_coordinated(None user): TypeError
#active: True
#connect_coordinated(None password): TypeError
#active: True
#connect_coordinated(None database): Exception: Database parameter is required
#connect_coordinated growth ok: True
#fetch_assoc(latin-1 name): UnicodeDecodeError
#active: True
#fetch_both(latin-1 name): UnicodeDecodeError
#active: True
#fetch_tuple: (1,)
#fetch_assoc growth ok: True
#fetch_assoc: {'CAF\xc9': 1}
