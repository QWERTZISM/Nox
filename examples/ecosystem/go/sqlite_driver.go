// SPDX-License-Identifier: MIT
// Minimal database/sql driver over the system libsqlite3.
//
// Why this file exists is itself an ecosystem finding: Go's
// standard library ships database/sql but no SQLite driver,
// so a real Go service adds an external module (mattn/go-
// sqlite3 via cgo, or modernc.org/sqlite pure Go). This
// sample must build offline with zero module downloads, so
// it vendors the smallest driver that satisfies database/sql
// for the queries in main.go, linking the system libsqlite3
// the same way mattn does. Production Go code should use
// mattn or modernc instead of this file. The Nox twin needs
// no equivalent: std/sql ships the SQLite driver in-tree.
package main

/*
#cgo LDFLAGS: -lsqlite3
#include <sqlite3.h>
#include <stdlib.h>
#include <string.h>
static int bind_text_t(sqlite3_stmt* st,int i,const char* v,int n){return sqlite3_bind_text(st,i,v,n,SQLITE_TRANSIENT);}
static int bind_blob_t(sqlite3_stmt* st,int i,const void* v,int n){return sqlite3_bind_blob(st,i,v,n,SQLITE_TRANSIENT);}
*/
import "C"

import (
	"database/sql"
	"database/sql/driver"
	"errors"
	"fmt"
	"io"
	"sync"
	"unsafe"
)

func init() { sql.Register("ecosystem-sqlite3", &sqliteDriver{}) }

type sqliteDriver struct{}

func (d *sqliteDriver) Open(name string) (driver.Conn, error) {
	cname := C.CString(name)
	defer C.free(unsafe.Pointer(cname))
	var db *C.sqlite3
	if rc := C.sqlite3_open(cname, &db); rc != C.SQLITE_OK {
		msg := C.GoString(C.sqlite3_errmsg(db))
		C.sqlite3_close(db)
		return nil, fmt.Errorf("sqlite open: %s", msg)
	}
	C.sqlite3_busy_timeout(db, 5000)
	return &sqliteConn{db: db}, nil
}

type sqliteConn struct {
	mu sync.Mutex
	db *C.sqlite3
}

func (c *sqliteConn) Prepare(query string) (driver.Stmt, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	stmt, err := c.prepareLocked(query)
	if err != nil {
		return nil, err
	}
	return &sqliteStmt{conn: c, stmt: stmt}, nil
}

func (c *sqliteConn) prepareLocked(query string) (*C.sqlite3_stmt, error) {
	cq := C.CString(query)
	defer C.free(unsafe.Pointer(cq))
	var stmt *C.sqlite3_stmt
	if rc := C.sqlite3_prepare_v2(c.db, cq, -1, &stmt, nil); rc != C.SQLITE_OK {
		return nil, fmt.Errorf("sqlite prepare: %s",
			C.GoString(C.sqlite3_errmsg(c.db)))
	}
	if stmt == nil {
		return nil, errors.New("sqlite prepare: empty statement")
	}
	return stmt, nil
}

func (c *sqliteConn) Close() error {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.db != nil {
		C.sqlite3_close(c.db)
		c.db = nil
	}
	return nil
}

func (c *sqliteConn) Begin() (driver.Tx, error) {
	if _, err := c.exec("BEGIN", nil); err != nil {
		return nil, err
	}
	return &sqliteTx{conn: c}, nil
}

// Execer/Queryer fast paths (database/sql prefers these).
func (c *sqliteConn) Exec(query string, args []driver.Value) (driver.Result, error) {
	return c.exec(query, args)
}

func (c *sqliteConn) Query(query string, args []driver.Value) (driver.Rows, error) {
	c.mu.Lock()
	stmt, err := c.prepareLocked(query)
	if err != nil {
		c.mu.Unlock()
		return nil, err
	}
	if err := bindAll(stmt, args); err != nil {
		C.sqlite3_finalize(stmt)
		c.mu.Unlock()
		return nil, err
	}
	// Rows hold the connection lock until Close, like a real
	// driver pinning its connection.
	return &sqliteRows{conn: c, stmt: stmt}, nil
}

func (c *sqliteConn) exec(query string, args []driver.Value) (driver.Result, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	stmt, err := c.prepareLocked(query)
	if err != nil {
		return nil, err
	}
	defer C.sqlite3_finalize(stmt)
	if err := bindAll(stmt, args); err != nil {
		return nil, err
	}
	for {
		rc := C.sqlite3_step(stmt)
		if rc == C.SQLITE_DONE {
			break
		}
		if rc != C.SQLITE_ROW {
			return nil, fmt.Errorf("sqlite exec: %s",
				C.GoString(C.sqlite3_errmsg(c.db)))
		}
	}
	return sqliteResult{
		rows: int64(C.sqlite3_changes(c.db)),
		id:   int64(C.sqlite3_last_insert_rowid(c.db)),
	}, nil
}

func bindAll(stmt *C.sqlite3_stmt, args []driver.Value) error {
	for i, arg := range args {
		idx := C.int(i + 1)
		var rc C.int
		switch v := arg.(type) {
		case nil:
			rc = C.sqlite3_bind_null(stmt, idx)
		case int64:
			rc = C.sqlite3_bind_int64(stmt, idx, C.sqlite3_int64(v))
		case float64:
			rc = C.sqlite3_bind_double(stmt, idx, C.double(v))
		case bool:
			n := int64(0)
			if v {
				n = 1
			}
			rc = C.sqlite3_bind_int64(stmt, idx, C.sqlite3_int64(n))
		case string:
			cs := C.CString(v)
			// SQLITE_TRANSIENT is (void*)-1; pass via destructor
			// value -1 cast in C terms.
			rc = C.bind_text_t(stmt, idx, cs, C.int(len(v)))
			C.free(unsafe.Pointer(cs))
		case []byte:
			var p unsafe.Pointer
			if len(v) > 0 {
				p = unsafe.Pointer(&v[0])
			}
			rc = C.bind_blob_t(stmt, idx, p, C.int(len(v)))
		default:
			return fmt.Errorf("sqlite bind: unsupported %T", arg)
		}
		if rc != C.SQLITE_OK {
			return fmt.Errorf("sqlite bind %d: rc=%d", i, int(rc))
		}
	}
	return nil
}

type sqliteResult struct{ rows, id int64 }

func (r sqliteResult) LastInsertId() (int64, error) { return r.id, nil }
func (r sqliteResult) RowsAffected() (int64, error) { return r.rows, nil }

type sqliteTx struct{ conn *sqliteConn }

func (t *sqliteTx) Commit() error {
	_, err := t.conn.exec("COMMIT", nil)
	return err
}
func (t *sqliteTx) Rollback() error {
	_, err := t.conn.exec("ROLLBACK", nil)
	return err
}

type sqliteStmt struct {
	conn *sqliteConn
	stmt *C.sqlite3_stmt
}

func (s *sqliteStmt) Close() error {
	s.conn.mu.Lock()
	defer s.conn.mu.Unlock()
	if s.stmt != nil {
		C.sqlite3_finalize(s.stmt)
		s.stmt = nil
	}
	return nil
}
func (s *sqliteStmt) NumInput() int {
	return int(C.sqlite3_bind_parameter_count(s.stmt))
}
func (s *sqliteStmt) Exec(args []driver.Value) (driver.Result, error) {
	s.conn.mu.Lock()
	defer s.conn.mu.Unlock()
	C.sqlite3_reset(s.stmt)
	C.sqlite3_clear_bindings(s.stmt)
	if err := bindAll(s.stmt, args); err != nil {
		return nil, err
	}
	for {
		rc := C.sqlite3_step(s.stmt)
		if rc == C.SQLITE_DONE {
			break
		}
		if rc != C.SQLITE_ROW {
			return nil, fmt.Errorf("sqlite exec: %s",
				C.GoString(C.sqlite3_errmsg(s.conn.db)))
		}
	}
	return sqliteResult{
		rows: int64(C.sqlite3_changes(s.conn.db)),
		id:   int64(C.sqlite3_last_insert_rowid(s.conn.db)),
	}, nil
}
func (s *sqliteStmt) Query(args []driver.Value) (driver.Rows, error) {
	s.conn.mu.Lock()
	C.sqlite3_reset(s.stmt)
	C.sqlite3_clear_bindings(s.stmt)
	if err := bindAll(s.stmt, args); err != nil {
		s.conn.mu.Unlock()
		return nil, err
	}
	return &sqliteRows{conn: s.conn, stmt: s.stmt, shared: true}, nil
}

type sqliteRows struct {
	conn   *sqliteConn
	stmt   *C.sqlite3_stmt
	shared bool // stmt owned by sqliteStmt; do not finalize
}

func (r *sqliteRows) Columns() []string {
	n := int(C.sqlite3_column_count(r.stmt))
	cols := make([]string, n)
	for i := 0; i < n; i++ {
		cols[i] = C.GoString(C.sqlite3_column_name(r.stmt, C.int(i)))
	}
	return cols
}

func (r *sqliteRows) Close() error {
	if !r.shared {
		C.sqlite3_finalize(r.stmt)
	}
	r.conn.mu.Unlock()
	return nil
}

func (r *sqliteRows) Next(dest []driver.Value) error {
	rc := C.sqlite3_step(r.stmt)
	if rc == C.SQLITE_DONE {
		return io.EOF
	}
	if rc != C.SQLITE_ROW {
		return fmt.Errorf("sqlite step: %s",
			C.GoString(C.sqlite3_errmsg(r.conn.db)))
	}
	for i := range dest {
		switch C.sqlite3_column_type(r.stmt, C.int(i)) {
		case C.SQLITE_INTEGER:
			dest[i] = int64(C.sqlite3_column_int64(r.stmt, C.int(i)))
		case C.SQLITE_FLOAT:
			dest[i] = float64(C.sqlite3_column_double(r.stmt, C.int(i)))
		case C.SQLITE_NULL:
			dest[i] = nil
		default:
			text := C.sqlite3_column_text(r.stmt, C.int(i))
			n := C.sqlite3_column_bytes(r.stmt, C.int(i))
			dest[i] = C.GoStringN((*C.char)(unsafe.Pointer(text)), n)
		}
	}
	return nil
}
