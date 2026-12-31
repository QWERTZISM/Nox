// SPDX-License-Identifier: MIT
// Ecosystem proof (0.99): the reference Go service. A
// representative net/http JSON API: mux routing, middleware
// (request-id, bearer auth, metrics), database/sql over
// SQLite, Prometheus-style /metrics and /healthz probes.
// The Nox twin is ../nix/service.nx; tests/ecosystem.py runs
// the identical contract against both. See ECOSYSTEM.md.
//
// Usage: service <port> <db-path> <token>
package main

import (
	"database/sql"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync/atomic"
	"time"
)

type item struct {
	ID   int64  `json:"id"`
	Name string `json:"name"`
	Qty  int64  `json:"qty"`
}

type server struct {
	db       *sql.DB
	token    string
	requests atomic.Int64
	byStatus [6]atomic.Int64 // index = status/100
	started  time.Time
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	body, _ := json.Marshal(v)
	w.Write(body)
}

func writeError(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}

// statusWriter records the status for the metrics middleware.
type statusWriter struct {
	http.ResponseWriter
	status int
}

func (s *statusWriter) WriteHeader(code int) {
	s.status = code
	s.ResponseWriter.WriteHeader(code)
}

// middleware: request-id echo + service header + metrics,
// outermost; then bearer auth (health probes stay open,
// matching the Nox twin's built-in auth hook).
func (s *server) middleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if id := r.Header.Get("X-Request-Id"); id != "" {
			w.Header().Set("X-Request-Id", id)
		}
		w.Header().Set("X-Service", "ecosystem")
		sw := &statusWriter{ResponseWriter: w, status: 200}
		if r.URL.Path != "/healthz" && r.URL.Path != "/readyz" &&
			r.URL.Path != "/livez" && r.URL.Path != "/startupz" {
			if r.Header.Get("Authorization") != "Bearer "+s.token {
				writeError(sw, http.StatusUnauthorized, "unauthorized")
				s.record(sw.status)
				return
			}
		}
		next.ServeHTTP(sw, r)
		s.record(sw.status)
	})
}

func (s *server) record(status int) {
	s.requests.Add(1)
	if status/100 >= 2 && status/100 <= 5 {
		s.byStatus[status/100].Add(1)
	}
}

func (s *server) health(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		writeError(w, http.StatusMethodNotAllowed, "method not allowed")
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"status": "up",
		"checks": map[string]any{
			"db": map[string]string{"status": "up", "detail": "sqlite ok"},
		},
	})
}

func (s *server) metrics(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		writeError(w, http.StatusMethodNotAllowed, "method not allowed")
		return
	}
	w.Header().Set("Content-Type",
		"text/plain; version=0.0.4; charset=utf-8")
	fmt.Fprintf(w, "# HELP http_requests_total HTTP requests by status class.\n")
	fmt.Fprintf(w, "# TYPE http_requests_total counter\n")
	for class := 2; class <= 5; class++ {
		fmt.Fprintf(w, "http_requests_total{status=\"%dxx\"} %d\n",
			class, s.byStatus[class].Load())
	}
	fmt.Fprintf(w, "# HELP process_uptime_seconds Seconds since start.\n")
	fmt.Fprintf(w, "# TYPE process_uptime_seconds gauge\n")
	fmt.Fprintf(w, "process_uptime_seconds %.3f\n",
		time.Since(s.started).Seconds())
}

func decodeItem(r *http.Request) (item, bool) {
	var in struct {
		Name *string `json:"name"`
		Qty  *int64  `json:"qty"`
	}
	dec := json.NewDecoder(r.Body)
	if err := dec.Decode(&in); err != nil {
		return item{}, false
	}
	if in.Name == nil || *in.Name == "" || in.Qty == nil || *in.Qty < 0 {
		return item{}, false
	}
	return item{Name: *in.Name, Qty: *in.Qty}, true
}

func (s *server) listItems(w http.ResponseWriter, r *http.Request) {
	rows, err := s.db.Query(
		"SELECT id,name,qty FROM items ORDER BY id")
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	defer rows.Close()
	items := []item{}
	for rows.Next() {
		var it item
		if err := rows.Scan(&it.ID, &it.Name, &it.Qty); err != nil {
			writeError(w, 500, "db error")
			return
		}
		items = append(items, it)
	}
	writeJSON(w, 200, map[string]any{"items": items})
}

func (s *server) createItem(w http.ResponseWriter, r *http.Request) {
	in, ok := decodeItem(r)
	if !ok {
		writeError(w, 400, "invalid item")
		return
	}
	res, err := s.db.Exec(
		"INSERT INTO items(name,qty) VALUES(?,?)", in.Name, in.Qty)
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	id, _ := res.LastInsertId()
	writeJSON(w, 201, item{ID: id, Name: in.Name, Qty: in.Qty})
}

func (s *server) getItem(w http.ResponseWriter, id int64) {
	var it item
	err := s.db.QueryRow(
		"SELECT id,name,qty FROM items WHERE id=?", id).
		Scan(&it.ID, &it.Name, &it.Qty)
	if err == sql.ErrNoRows {
		writeError(w, 404, "item not found")
		return
	}
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	writeJSON(w, 200, it)
}

func (s *server) updateItem(w http.ResponseWriter, r *http.Request, id int64) {
	in, ok := decodeItem(r)
	if !ok {
		writeError(w, 400, "invalid item")
		return
	}
	res, err := s.db.Exec(
		"UPDATE items SET name=?,qty=? WHERE id=?",
		in.Name, in.Qty, id)
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	if n, _ := res.RowsAffected(); n == 0 {
		writeError(w, 404, "item not found")
		return
	}
	writeJSON(w, 200, item{ID: id, Name: in.Name, Qty: in.Qty})
}

func (s *server) deleteItem(w http.ResponseWriter, id int64) {
	res, err := s.db.Exec("DELETE FROM items WHERE id=?", id)
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	if n, _ := res.RowsAffected(); n == 0 {
		writeError(w, 404, "item not found")
		return
	}
	writeJSON(w, 200, map[string]any{"deleted": true, "id": id})
}

func (s *server) stats(w http.ResponseWriter, r *http.Request) {
	var count, total int64
	err := s.db.QueryRow(
		"SELECT COUNT(*),COALESCE(SUM(qty),0) FROM items").
		Scan(&count, &total)
	if err != nil {
		writeError(w, 500, "db error")
		return
	}
	writeJSON(w, 200, map[string]any{
		"count": count, "total_qty": total})
}

// routes dispatches by hand (Go 1.22 ServeMux patterns would
// also do; explicit dispatch keeps the 404/405 split and the
// error bodies identical to the Nox twin).
func (s *server) routes(w http.ResponseWriter, r *http.Request) {
	path := r.URL.Path
	switch {
	case path == "/healthz" || path == "/readyz" ||
		path == "/livez" || path == "/startupz":
		s.health(w, r)
	case path == "/metrics":
		s.metrics(w, r)
	case path == "/api/items":
		switch r.Method {
		case http.MethodGet:
			s.listItems(w, r)
		case http.MethodPost:
			s.createItem(w, r)
		default:
			writeError(w, 405, "method not allowed")
		}
	case path == "/api/stats":
		if r.Method == http.MethodGet {
			s.stats(w, r)
		} else {
			writeError(w, 405, "method not allowed")
		}
	case strings.HasPrefix(path, "/api/items/"):
		id, err := strconv.ParseInt(
			strings.TrimPrefix(path, "/api/items/"), 10, 64)
		if err != nil {
			writeError(w, 404, "item not found")
			return
		}
		switch r.Method {
		case http.MethodGet:
			s.getItem(w, id)
		case http.MethodPut:
			s.updateItem(w, r, id)
		case http.MethodDelete:
			s.deleteItem(w, id)
		default:
			writeError(w, 405, "method not allowed")
		}
	default:
		writeError(w, 404, "not found")
	}
}

func main() {
	if len(os.Args) != 4 {
		log.Fatalf("usage: service <port> <db-path> <token>")
	}
	db, err := sql.Open("ecosystem-sqlite3", os.Args[2])
	if err != nil {
		log.Fatal(err)
	}
	db.SetMaxOpenConns(4)
	if _, err := db.Exec("PRAGMA journal_mode=WAL"); err != nil {
		log.Fatal(err)
	}
	if _, err := db.Exec(
		"CREATE TABLE IF NOT EXISTS items(" +
			"id INTEGER PRIMARY KEY AUTOINCREMENT," +
			"name TEXT NOT NULL,qty INTEGER NOT NULL)"); err != nil {
		log.Fatal(err)
	}
	s := &server{db: db, token: os.Args[3], started: time.Now()}
	srv := &http.Server{
		Addr:              "127.0.0.1:" + os.Args[1],
		Handler:           s.middleware(http.HandlerFunc(s.routes)),
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       60 * time.Second,
	}
	log.Fatal(srv.ListenAndServe())
}
