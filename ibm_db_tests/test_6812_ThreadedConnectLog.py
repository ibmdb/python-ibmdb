#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import os
import re
import sys
import tempfile
import threading
import unittest
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_6812_ThreadedConnectLog(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6812)

    def debug_log(self, connect):
        # Returns the debug log lines written while connect() runs.
        fd, log_path = tempfile.mkstemp(suffix=".log")
        os.close(fd)
        try:
            ibm_db.debug(log_path)
            conn = connect()
            ibm_db.debug(False)
            ibm_db.close(conn)
            with open(log_path, "rb") as f:
                lines = [l.decode("utf-8", "replace") for l in f]
        finally:
            ibm_db.debug(False)
            os.remove(log_path)
        return lines

    def refused_connect_log(self, conn_str):
        # Returns the debug log lines of a connect() to a port where the
        # connection is refused before any authentication, so the made-up
        # passwords in conn_str are never sent.
        fd, log_path = tempfile.mkstemp(suffix=".log")
        os.close(fd)
        try:
            ibm_db.debug(log_path)
            try:
                ibm_db.close(ibm_db.connect(conn_str, '', ''))
            except Exception:
                pass
            ibm_db.debug(False)
            with open(log_path, "rb") as f:
                lines = [l.decode("utf-8", "replace") for l in f]
        finally:
            ibm_db.debug(False)
            os.remove(log_path)
        return lines

    def password_logged(self, lines, password):
        # True if a line holds PWD=<password> or the password as a
        # separate token. A password shorter than 4 characters would match
        # unrelated text, so for an empty or short password the check is
        # skipped and False is returned.
        if len(password) < 4:
            return False
        for line in lines:
            if ("PWD=%s" % password) in line:
                return True
            if password in re.split(r"[\s,;=()'\"{}]+", line):
                return True
        return False

    def check_connect_log(self):
        # connect() with a database name that has no '=' goes through
        # SQLConnectW. Its debug log line must name the uid, and the
        # password must not appear anywhere in the log.
        lines = self.debug_log(lambda: ibm_db.connect(config.database, config.user, config.password))
        connect_lines = [l for l in lines if "SQLConnectW called with" in l]
        print("connect log lines: %d" % len(connect_lines))
        for line in connect_lines:
            print("uid in connect log line: %s" % (("uid=%s," % config.user) in line))
        print("password in log: %s" % self.password_logged(lines, config.password))

        # A connection string goes through SQLDriverConnectW, and its log
        # line must show PWD=**** instead of the password.
        conn_str = "DATABASE=%s;HOSTNAME=%s;PORT=%d;PROTOCOL=TCPIP;UID=%s;PWD=%s;" % (
            config.database, config.hostname, config.port, config.user, config.password)
        lines = self.debug_log(lambda: ibm_db.connect(conn_str, '', ''))
        connect_lines = [l for l in lines if "SQLDriverConnectW called with" in l]
        print("connection string log lines: %d" % len(connect_lines))
        for line in connect_lines:
            print("PWD=**** in connection string log line: %s" % ("PWD=****;" in line))
        print("password in log: %s" % self.password_logged(lines, config.password))

        # NEWPWD= is masked too.
        conn_str = "DATABASE=%s;HOSTNAME=127.0.0.1;PORT=1;PROTOCOL=TCPIP;UID=nobody;PWD=Oldpass1x;NEWPWD=Newpass2y;" % (
            config.database)
        lines = self.refused_connect_log(conn_str)
        connect_lines = [l for l in lines if "SQLDriverConnectW called with" in l]
        print("NEWPWD connection string log lines: %d" % len(connect_lines))
        for line in connect_lines:
            print("NEWPWD=**** in connection string log line: %s" % ("PWD=****;NEWPWD=****;" in line))
        print("old or new password in log: %s" % (self.password_logged(lines, "Oldpass1x") or
                                                  self.password_logged(lines, "Newpass2y")))

        # A tab around the keyword is whitespace too.
        conn_str = "DATABASE=%s;HOSTNAME=127.0.0.1;PORT=1;PROTOCOL=TCPIP;UID=nobody;\tPWD=Tabpass3x;NEWPWD\t=Tabpass4y;" % (
            config.database)
        lines = self.refused_connect_log(conn_str)
        connect_lines = [l for l in lines if "SQLDriverConnectW called with" in l]
        print("tab connection string log lines: %d" % len(connect_lines))
        for line in connect_lines:
            print("tab PWD=**** in connection string log line: %s" % ("\tPWD=****;NEWPWD\t=****;" in line))
        print("tab passwords in log: %s" % (self.password_logged(lines, "Tabpass3x") or
                                            self.password_logged(lines, "Tabpass4y")))

    def run_threads(self):
        n_threads = 8
        iterations = 200
        lock = threading.Lock()
        errors = []
        good = [0]

        def worker(t):
            try:
                for i in range(iterations):
                    conn = ibm_db.connect(config.database, config.user, config.password)
                    stmt = ibm_db.prepare(conn, "SELECT CAST(? AS INTEGER), CAST(? AS VARCHAR(20)) FROM SYSIBM.SYSDUMMY1")
                    value = t * 1000 + i
                    text = "t%d-%d" % (t, i)
                    ibm_db.execute(stmt, (value, text))
                    row = ibm_db.fetch_tuple(stmt)
                    ibm_db.free_stmt(stmt)
                    ibm_db.close(conn)
                    if row != (value, text):
                        with lock:
                            errors.append("thread %d iteration %d: %r" % (t, i, row))
                        return
                    with lock:
                        good[0] += 1
            except Exception as e:
                with lock:
                    errors.append("thread %d: %s" % (t, type(e).__name__))

        threads = [threading.Thread(target=worker, args=(t,)) for t in range(n_threads)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        print("threads: %d, correct results: %d of %d" % (n_threads, good[0], n_threads * iterations))
        print("errors: %d" % len(errors))
        for e in errors[:5]:
            print(e)

    def run_test_6812(self):
        if sys.platform == 'zos':
            # On z/OS config.database is a DSN= string, which uses
            # SQLDriverConnectW, not SQLConnectW.
            print("SKIPPED")
            return
        self.check_connect_log()
        self.run_threads()

#__END__
#__LUW_EXPECTED__
#connect log lines: 1
#uid in connect log line: True
#password in log: False
#connection string log lines: 1
#PWD=**** in connection string log line: True
#password in log: False
#NEWPWD connection string log lines: 1
#NEWPWD=**** in connection string log line: True
#old or new password in log: False
#tab connection string log lines: 1
#tab PWD=**** in connection string log line: True
#tab passwords in log: False
#threads: 8, correct results: 1600 of 1600
#errors: 0
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#connect log lines: 1
#uid in connect log line: True
#password in log: False
#connection string log lines: 1
#PWD=**** in connection string log line: True
#password in log: False
#NEWPWD connection string log lines: 1
#NEWPWD=**** in connection string log line: True
#old or new password in log: False
#tab connection string log lines: 1
#tab PWD=**** in connection string log line: True
#tab passwords in log: False
#threads: 8, correct results: 1600 of 1600
#errors: 0
#__IDS_EXPECTED__
#connect log lines: 1
#uid in connect log line: True
#password in log: False
#connection string log lines: 1
#PWD=**** in connection string log line: True
#password in log: False
#NEWPWD connection string log lines: 1
#NEWPWD=**** in connection string log line: True
#old or new password in log: False
#tab connection string log lines: 1
#tab PWD=**** in connection string log line: True
#tab passwords in log: False
#threads: 8, correct results: 1600 of 1600
#errors: 0
