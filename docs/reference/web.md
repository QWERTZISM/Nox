# std/web

Epoll reactor workers + supervisor, router :param/*wildcard, middleware CORS/rate-limit/bearer/logging/static/gzip, sessions, multipart, SSE, WebSockets, tasks/channels/context tokens, PostgreSQL pure-Nox (SCRAM verified) + Redis RESP2 (fake-server proof; live pending). Proof vs Go: parity under Python load harness (7,301 vs 6,563 req/s, client ceiling), 576 KiB vs 7,140 KiB. Remainder in WEB.md. API pages: api-std-web-*.md.
