#
#  Licensed Materials - Property of IBM
#
#  (c) Copyright IBM Corp. 2007-2026
#

from __future__ import print_function
import re
import sys
import unittest
from decimal import Decimal
import ibm_db
import config
from testfunctions import IbmDbTestFunctions


class IbmDbTestCase(unittest.TestCase):

    def test_6802_BindBufferSize(self):
        obj = IbmDbTestFunctions()
        obj.assert_expect(self.run_test_6802)

    def run_test_6802(self):
        conn = ibm_db.connect(config.database, config.user, config.password)

        if conn:
            server = ibm_db.server_info(conn)
            if (not server.DBMS_NAME.startswith('DB2/')):
                print("SKIPPED")
                ibm_db.close(conn)
                return

            def drop_objects():
                for obj in ("TABLE T6802_BINDBUF", "PROCEDURE T6802_BIGSUM",
                            "PROCEDURE T6802_DECSUM", "PROCEDURE T6802_DECINOUT",
                            "PROCEDURE T6802_VCOUT", "PROCEDURE T6802_VCINOUT",
                            "TYPE T6802_BIGARR", "TYPE T6802_DECARR", "TYPE T6802_VCARR"):
                    try:
                        ibm_db.exec_immediate(conn, "DROP " + obj)
                    except Exception:
                        pass

            drop_objects()
            ibm_db.exec_immediate(conn, "CREATE TABLE T6802_BINDBUF (B BIGINT, D DECIMAL(31,1), V VARBINARY(10))")
            ibm_db.exec_immediate(conn, "CREATE TYPE T6802_BIGARR AS BIGINT ARRAY[10]")
            ibm_db.exec_immediate(conn, "CREATE TYPE T6802_DECARR AS DECIMAL(31,0) ARRAY[10]")
            ibm_db.exec_immediate(conn, "CREATE TYPE T6802_VCARR AS VARCHAR(10) ARRAY[10]")
            ibm_db.exec_immediate(conn, "CREATE PROCEDURE T6802_VCOUT (IN X INT, OUT A T6802_VCARR) "
                                  "BEGIN SET A = ARRAY['p', 'qq', 'rrr']; END")
            ibm_db.exec_immediate(conn, "CREATE PROCEDURE T6802_VCINOUT (IN X INT, INOUT A T6802_VCARR) "
                                  "BEGIN SET A[2] = A[2] || '2'; END")
            ibm_db.exec_immediate(conn, "CREATE PROCEDURE T6802_DECINOUT (IN X INT, INOUT A T6802_DECARR) "
                                  "BEGIN SET A[2] = -9999999999999999999999999999999; END")
            for proc, arr in (("T6802_BIGSUM", "T6802_BIGARR"), ("T6802_DECSUM", "T6802_DECARR")):
                ibm_db.exec_immediate(conn, "CREATE PROCEDURE %s (IN A %s, OUT S VARCHAR(40)) "
                                      "BEGIN DECLARE I INT DEFAULT 1; DECLARE T DECIMAL(31,0) DEFAULT 0; "
                                      "WHILE I <= CARDINALITY(A) DO SET T = T + A[I]; SET I = I + 1; END WHILE; "
                                      "SET S = VARCHAR(T); END" % (proc, arr))

            def insert(col):
                return ibm_db.prepare(conn, "INSERT INTO T6802_BINDBUF (%s) VALUES (?)" % col)

            def attempt(label, func, full=False):
                try:
                    print(label, func())
                except Exception as e:
                    if full:
                        print(label, type(e).__name__, e)
                    else:
                        m = re.search(r'SQLSTATE=(\w+)', str(e))
                        print(label, type(e).__name__, m.group(1) if m else e)

            # Values longer than the bind buffer slot. A list bound to a
            # statement that is not a procedure call sends its first element.
            big = 10**40
            attempt("bigint scalar:", lambda: ibm_db.execute(insert('B'), (big,)), True)
            attempt("bigint list first:", lambda: ibm_db.execute(insert('B'), ([big, 5],)), True)
            attempt("bigint list second:", lambda: ibm_db.execute(insert('B'), ([5, big],)), True)

            dec = Decimal('-1234567890123456789012345678901.5')
            attempt("decimal scalar:", lambda: ibm_db.execute(insert('D'), (dec,)))
            attempt("decimal list:", lambda: ibm_db.execute(insert('D'), ([dec],)))
            attempt("decimal execute_many:", lambda: ibm_db.execute_many(insert('D'), ((dec,),)))
            attempt("decimal execute_many list:", lambda: ibm_db.execute_many(insert('D'), (([dec],),)))

            blob = b'A' * 200
            attempt("varbinary scalar:", lambda: ibm_db.execute(insert('V'), (blob,)))
            attempt("varbinary list:", lambda: ibm_db.execute(insert('V'), ([blob],)))
            attempt("varbinary execute_many:", lambda: ibm_db.execute_many(insert('V'), ((blob,),)))
            attempt("varbinary execute_many list:", lambda: ibm_db.execute_many(insert('V'), (([blob],),)))

            # bind_param with a size smaller than the value
            def bind_with_size():
                stmt = insert('V')
                ibm_db.bind_param(stmt, 1, b'A' * 300, ibm_db.SQL_PARAM_INPUT,
                                  ibm_db.SQL_VARBINARY, 10, 0, 8)
                return ibm_db.execute(stmt)
            attempt("varbinary bind_param size 8:", bind_with_size)

            # A list bound to a procedure's array parameter sends every element
            def array_sum(proc, values):
                stmt = ibm_db.prepare(conn, "CALL %s (?, ?)" % proc)
                ibm_db.bind_param(stmt, 1, values, ibm_db.SQL_PARAM_INPUT)
                ibm_db.bind_param(stmt, 2, " " * 40, ibm_db.SQL_PARAM_OUTPUT)
                ibm_db.execute(stmt)
                return ibm_db.fetch_callproc(stmt)[2]
            attempt("bigint array second:", lambda: array_sum("T6802_BIGSUM", [5, big]), True)
            attempt("bigint array valid:", lambda: array_sum("T6802_BIGSUM", [1, -2, 2**62]))
            # 31 digits fill the old 31-byte slot and left no room for the terminator
            attempt("decimal array 31 digits:", lambda: array_sum("T6802_DECSUM", [10**30, 5]))

            # Array output is read back at the stride the list was bound with
            def array_out(proc, values, param_type):
                stmt = ibm_db.prepare(conn, "CALL %s (?, ?)" % proc)
                ibm_db.bind_param(stmt, 1, 1, ibm_db.SQL_PARAM_INPUT)
                ibm_db.bind_param(stmt, 2, values, param_type)
                ibm_db.execute(stmt)
                return ibm_db.fetch_callproc(stmt)[2]
            def decimal_inout_full():
                values = [Decimal("1234567890123456789012345678901"), Decimal(1)]
                result = array_out("T6802_DECINOUT", values, ibm_db.SQL_PARAM_INPUT_OUTPUT)
                return result == [values[0], Decimal("-9999999999999999999999999999999")]
            attempt("decimal array inout full:", decimal_inout_full)
            attempt("varchar array out:", lambda: array_out("T6802_VCOUT", [b'Z' * 10] * 3, ibm_db.SQL_PARAM_OUTPUT))
            attempt("varchar array out long:", lambda: array_out("T6802_VCOUT", [b'Z' * 50] * 3, ibm_db.SQL_PARAM_OUTPUT))
            attempt("varchar array inout:", lambda: array_out("T6802_VCINOUT", [b'abc', b'de'], ibm_db.SQL_PARAM_INPUT_OUTPUT))
            # trailing blanks past the element size are trimmed by the server
            attempt("varchar array inout long:", lambda: array_out("T6802_VCINOUT", [b'abc' + b' ' * 40, b'de'], ibm_db.SQL_PARAM_INPUT_OUTPUT))
            # an element the size of the array element still gets its terminator
            attempt("varchar array inout full:", lambda: array_out("T6802_VCINOUT", [b'abcdefghij', b'k'], ibm_db.SQL_PARAM_INPUT_OUTPUT))

            # Values that fit are stored unchanged
            attempt("bigint list valid:", lambda: ibm_db.execute(insert('B'), ([1, -2, 2**62],)))
            attempt("decimal list valid:", lambda: ibm_db.execute(insert('D'), ([Decimal('1.5')],)))
            attempt("varbinary list valid:", lambda: ibm_db.execute(insert('V'), ([b'abc'],)))

            for col in ('B', 'D', 'HEX(V)'):
                stmt = ibm_db.exec_immediate(conn, "SELECT %s FROM T6802_BINDBUF WHERE %s IS NOT NULL ORDER BY 1" % (col, col))
                row = ibm_db.fetch_tuple(stmt)
                while row:
                    print(col, row[0])
                    row = ibm_db.fetch_tuple(stmt)

            # An item whose str() or buffer grows between sizing the slots and
            # copying into them is cut to the slot it was sized for
            class GrowingStr(object):
                def __init__(self, first, later):
                    self.calls = 0
                    self.first = first
                    self.later = later

                def __str__(self):
                    self.calls += 1
                    return self.first if self.calls == 1 else self.later
            attempt("bigint list growing str:", lambda: ibm_db.execute(insert('B'), ([5, GrowingStr('6', '9' * 4000)],)))
            attempt("decimal list growing str:", lambda: ibm_db.execute(insert('D'), ([Decimal('1.5'), GrowingStr('2.5', '9' * 4000)],)))
            if sys.version_info >= (3, 12):
                class GrowingBuffer(object):
                    def __init__(self):
                        self.calls = 0

                    def __buffer__(self, flags):
                        self.calls += 1
                        return memoryview(b'b' * (3 if self.calls == 1 else 4000))
                attempt("varbinary list growing buffer:", lambda: ibm_db.execute(insert('V'), ([b'abc', GrowingBuffer()],)))
            else:
                # Python classes cannot export a buffer before 3.12
                print("varbinary list growing buffer: True")

            drop_objects()
            ibm_db.close(conn)
        else:
            print("Connection failed.")

#__END__
#__LUW_EXPECTED__
#bigint scalar: Exception Statement Execute Failed: [IBM][CLI Driver] CLI0112E  Error in assignment. SQLSTATE=22005 SQLCODE=-99999
#bigint list first: Exception Statement Execute Failed: [IBM][CLI Driver] CLI0112E  Error in assignment. SQLSTATE=22005 SQLCODE=-99999
#bigint list second: True
#decimal scalar: Exception 22005
#decimal list: Exception 22005
#decimal execute_many: Exception 22005
#decimal execute_many list: Exception 22005
#varbinary scalar: Exception 22001
#varbinary list: Exception 22001
#varbinary execute_many: Exception 22001
#varbinary execute_many list: Exception 22001
#varbinary bind_param size 8: True
#bigint array second: Exception Statement Execute Failed: [IBM][CLI Driver] CLI0112E  Error in assignment. SQLSTATE=22005 SQLCODE=-99999
#bigint array valid: 4611686018427387903
#decimal array 31 digits: 1000000000000000000000000000005
#decimal array inout full: True
#varchar array out: [b'p', b'qq', b'rrr']
#varchar array out long: [b'p', b'qq', b'rrr']
#varchar array inout: [b'abc', b'de2']
#varchar array inout long: [b'abc       ', b'de2']
#varchar array inout full: [b'abcdefghij', b'k2']
#bigint list valid: True
#decimal list valid: True
#varbinary list valid: True
#B 1
#B 5
#D 1.5
#HEX(V) 4141414141414141
#HEX(V) 616263
#bigint list growing str: True
#decimal list growing str: True
#varbinary list growing buffer: True
#__ZOS_EXPECTED__
#SKIPPED
#__SYSTEMI_EXPECTED__
#SKIPPED
#__IDS_EXPECTED__
#SKIPPED
