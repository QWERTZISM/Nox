"""Embedded Nox sources for tests/stdlib_nx2.py (0.85 split)."""

PURE = r'''
import "std/nx/argparse.nx";
import "std/nx/configparser.nx";
import "std/nx/logging.nx";
import "std/nx/fnmatch.nx";
import "std/nx/hmac.nx";
import "std/nx/uuid.nx";
import "std/nx/secrets.nx";
import "std/nx/queue.nx";
import "std/nx/zlib.nx";
import "std/nx/gzip.nx";
import "std/nx/zipfile.nx";
import "std/nx/tarfile.nx";
static let counter:long long=0;
static let counter_lock_id:int=-1;
function worker(index:long long):void {
    for i in range(0,1000) {
        let lock=threading_lock();
        counter=counter+1;
    }
}
function ps(s:String):void {print(s.to_string());}
let h=hmac_hexdigest(String.from("key"),
    String.from("The quick brown fox jumps over the lazy dog"),
    "sha256");
ps(h.take());
let h512=hmac_hexdigest(String.from("key"),String.from("msg"),"sha512");
ps(h512.take());
print(hmac_compare_digest_text("abc","abc"));
print(hmac_compare_digest_text("abc","abd"));
let u5=uuid_uuid5(uuid_namespace_dns(),"python.org");
ps(u5.to_string());
print(u5.version());
let u3=uuid_uuid3(uuid_namespace_dns(),"python.org");
ps(u3.to_string());
let parsed=uuid_parse("{886313e1-3b8a-5372-9b90-0c9aee199e5d}");
let pu=parsed.take();
ps(pu.hex());
ps(pu.int_value());
let bad_uuid=uuid_parse("not-a-uuid");
print(bad_uuid.is_err());
let u4_r=uuid_uuid4();
let u4=u4_r.take();
print(u4.version());
let tok=secrets_token_hex(16);
let tok_text=tok.take();
print(tok_text.length());
let urlsafe=secrets_token_urlsafe(16);
let urlsafe_text=urlsafe.take();
print(urlsafe_text.length()>=22);
let rb=secrets_randbelow(1);
print(rb.unwrap());
print(zlib_crc32(String.from("hello")));
print(zlib_adler32(String.from("hello")));
let comp=zlib_compress(String.from("hello hello hello"));
let comp_bytes=comp.take();
let decomp=zlib_decompress(comp_bytes.clone());
ps(decomp.take());
let capped=zlib_decompress_capped(comp_bytes.clone(),4);
print(capped.is_err());
let gz=gzip_compress(String.from("gzip-data"),-1,0);
let gz_bytes=gz.take();
print(gz_bytes.byte_at(0));
print(gz_bytes.byte_at(1));
let gun=gzip_decompress(gz_bytes.clone());
ps(gun.take());
let corrupt=gz_bytes.clone();
corrupt.set_byte(corrupt.length()-5,0);
let bad_gz=gzip_decompress(move corrupt);
print(bad_gz.is_err());
let zw=PyZipWriter();
zw.writestr("a.txt",String.from("alpha alpha alpha"),
    zipfile_ZIP_DEFLATED());
zw.writestr("dir/b.txt",String.from("beta"),zipfile_ZIP_STORED());
let zb=zw.to_bytes();
let zbytes=zb.take();
let zr_r=zipfile_open_bytes(zbytes.clone());
let zr=zr_r.take();
let znames=zr.namelist();
print(znames.length());
let za=zr.read("a.txt");
ps(za.take());
let zbad=zr.testzip();
print(zbad.is_none());
let zmissing=zr.read("nope.txt");
print(zmissing.is_err());
let tw=PyTarWriter();
tw.add_bytes("x.txt",String.from("x-content"),420,1700000000);
tw.add_dir("sub",493,1700000000);
tw.add_bytes("sub/y.txt",String.from("y-content"),420,1700000000);
let tb=tw.to_bytes();
let tbytes=tb.take();
let tr_r=tarfile_open_bytes(tbytes.clone());
let tr=tr_r.take();
let tnames=tr.getnames();
print(tnames.length());
let tx=tr.extractfile("sub/y.txt");
ps(tx.take());
print(fnmatch_fnmatch("hello.txt","*.txt"));
print(fnmatch_fnmatch("hello.txt","*.py"));
print(fnmatch_fnmatch("a1","a[0-9]"));
print(fnmatch_fnmatch("ab","a[!0-9]"));
print(fnmatch_fnmatch("abc","a?c"));
let cfg=configparser_parser();
let cfg_r=cfg.read_string(
    "[DEFAULT]\nbase = /srv\n[app]\nname = demo\npath = %(base)s/%(name)s\nport = 8080\ndebug = yes\nratio = 1.5\n");
print(cfg_r.unwrap());
let cfg_path=cfg.get("app","path");
ps(cfg_path.take());
let cfg_port=cfg.getint("app","port");
print(cfg_port.unwrap());
let cfg_debug=cfg.getboolean("app","debug");
print(cfg_debug.unwrap());
let cfg_missing=cfg.get("app","nope");
print(cfg_missing.is_err());
let parser=argparse_parser("tool","does things");
parser.add_argument_typed("--count","int",false,"3","how many");
parser.add_flag("--verbose","-v","loud");
parser.add_flag("--quiet","-q","quiet");
parser.add_append("--tag","tags");
parser.add_positional("input","string","input file");
let argv=Vector<String>();
argv.push(String.from("-vq"));
argv.push(String.from("--count=7"));
argv.push(String.from("--tag"));
argv.push(String.from("a"));
argv.push(String.from("--tag=b"));
argv.push(String.from("in.txt"));
let parsed_args=parser.parse_args(move argv);
let ns=parsed_args.take();
let count_value=ns.get_int("count");
print(count_value.unwrap());
print(ns.get_bool("verbose"));
print(ns.get_bool("quiet"));
let tags=ns.get_all("tag");
print(tags.length());
ps(ns.get_string_or("input",""));
let bad_argv=Vector<String>();
bad_argv.push(String.from("--count"));
bad_argv.push(String.from("xyz"));
bad_argv.push(String.from("in.txt"));
let bad_parse=parser.parse_args(move bad_argv);
print(bad_parse.is_err());
let help_argv=Vector<String>();
help_argv.push(String.from("--help"));
let help_parse=parser.parse_args(move help_argv);
print(help_parse.unwrap_err());
logging_basic_config(logging_INFO(),"",
    "%(levelname)s %(name)s %(message)s");
let logger=logging_get_logger("app");
let record=logger.format_record(logging_WARNING(),"careful");
ps(move record);
print(logger.is_enabled_for(logging_DEBUG()));
let queue=PyQueue<long long>(2);
let put1=queue.put(10,100);
print(put1.unwrap());
let put2=queue.put_nowait(20);
print(put2.unwrap());
let put3=queue.put_nowait(30);
print(put3.unwrap_err());
let get1=queue.get(100);
print(get1.unwrap());
print(queue.qsize());
let empty_queue=PyQueue<long long>(0);
let empty_get=empty_queue.get(20);
print(empty_get.unwrap_err());
let pq=PyPriorityQueue();
pq.put(5,50);
pq.put(1,10);
pq.put(1,11);
pq.put(3,30);
let pq1=pq.get_nowait();
print(pq1.unwrap());
let pq2=pq.get_nowait();
print(pq2.unwrap());
let pq3=pq.get_nowait();
print(pq3.unwrap());
let event=PyEvent();
print(event.wait(10));
event.set();
print(event.wait(10));
let sem=threading_bounded_semaphore(1);
print(sem.acquire(100));
let sem_release=sem.release();
print(sem_release.unwrap());
let sem_over=sem.release();
print(sem_over.is_err());
'''

CLIENT = r'''
import "std/nx/urllib_request.nx";
import "std/nx/smtplib.nx";
import "std/nx/ftplib.nx";
function ps(s:String):void {print(s.to_string());}
let mode=arg(1);
if mode=="tcp" {
    let port_r=pyi_parse_i64(arg(3));
    let sock_r=socket_create_connection(arg(2),port_r.unwrap(),5000);
    if sock_r.is_err() {print(sock_r.unwrap_err());}
    else {
        let sock=sock_r.take();
        let sent=sock.sendall(String.from("ping\n"));
        assert(sent.is_ok());
        let line_r=sock.recv_line(1024);
        let line=line_r.take();
        print(line.to_string());
        let peer_r=sock.getpeername();
        let peer=peer_r.take();
        ps(peer.host.clone());
    }
}
if mode=="udp" {
    let port_r=pyi_parse_i64(arg(3));
    let sock_r=socket_socket(socket_AF_INET(),socket_SOCK_DGRAM());
    let sock=sock_r.take();
    let timeout_set=sock.settimeout_ms(5000);
    assert(timeout_set.is_ok());
    let sent=sock.sendto(String.from("udp-ping"),arg(2),
        port_r.unwrap());
    print(sent.unwrap());
    let reply_r=sock.recvfrom(1024);
    let reply=reply_r.take();
    ps(reply.data.clone());
    print(reply.port>0);
}
if mode=="http" {
    let response_r=urllib_request_urlopen(arg(2),5000);
    if response_r.is_err() {print(response_r.unwrap_err());}
    else {
        let response=response_r.take();
        print(response.status);
        ps(response.text());
        let header=response.header("X-Test");
        if header.is_some() {ps(header.take());}
    }
}
if mode=="http-post" {
    let response_r=urllib_request_post(arg(2),
        String.from("{\"k\": 1}"),"application/json",5000);
    if response_r.is_err() {print(response_r.unwrap_err());}
    else {
        let response=response_r.take();
        print(response.status);
        ps(response.text());
    }
}
if mode=="https-ca" {
    let ctx_r=ssl_client_context(ssl_CERT_REQUIRED());
    let ctx=ctx_r.take();
    let loaded=ctx.load_verify_locations(arg(3));
    print(loaded.unwrap());
    let parts=urllib_parse_urlparse(arg(2));
    let addr=pyi2_split_netloc(parts.netloc.to_string(),443);
    let client=PyHTTPConnection(addr.host.to_string(),addr.port,
        5000,true);
    client.set_context(move ctx);
    let response_r=client.get(parts.path.to_string());
    if response_r.is_err() {print(response_r.unwrap_err());}
    else {
        let response=response_r.take();
        print(response.status);
        ps(response.text());
    }
}
if mode=="https-default" {
    let response_r=http_client_get(arg(2),5000);
    if response_r.is_err() {print(response_r.unwrap_err());}
    else {
        let response=response_r.take();
        print(response.status);
    }
}
if mode=="https-unverified" {
    let ctx_r=ssl_create_unverified_context();
    let ctx=ctx_r.take();
    let parts=urllib_parse_urlparse(arg(2));
    let addr=pyi2_split_netloc(parts.netloc.to_string(),443);
    let client=PyHTTPConnection(addr.host.to_string(),addr.port,
        5000,true);
    client.set_context(move ctx);
    let response_r=client.get(parts.path.to_string());
    if response_r.is_err() {print(response_r.unwrap_err());}
    else {
        let response=response_r.take();
        print(response.status);
        ps(response.text());
    }
}
if mode=="smtp" {
    let port_r=pyi_parse_i64(arg(3));
    let smtp=smtplib_smtp(5000);
    let connected=smtp.connect(arg(2),port_r.unwrap());
    let greeting=connected.take();
    print(greeting.code);
    let ehlo_r=smtp.ehlo("localhost");
    let ehlo_reply=ehlo_r.take();
    print(ehlo_reply.code);
    print(smtp.has_extn("STARTTLS"));
    let ctx_r=ssl_client_context(ssl_CERT_REQUIRED());
    let ctx=ctx_r.take();
    let loaded=ctx.load_verify_locations(arg(4));
    assert(loaded.is_ok());
    let tls_r=smtp.starttls(move ctx);
    print(tls_r.is_ok());
    let ehlo2_r=smtp.ehlo("localhost");
    let ehlo2=ehlo2_r.take();
    print(ehlo2.code);
    let login_r=smtp.login("user@example.com","secret");
    let login_reply=login_r.take();
    print(login_reply.code);
    let recipients=Vector<String>();
    recipients.push(String.from("rcpt@example.com"));
    let sent_r=smtp.sendmail("from@example.com",move recipients,
        String.from("Subject: hi\r\n\r\nbody line\r\n.hidden\r\n"));
    let sent_reply=sent_r.take();
    print(sent_reply.code);
    let quit_r=smtp.quit();
    let quit_reply=quit_r.take();
    print(quit_reply.code);
}
if mode=="ftp" {
    let port_r=pyi_parse_i64(arg(3));
    let ftp=ftplib_ftp(5000);
    let connected=ftp.connect(arg(2),port_r.unwrap());
    let greeting=connected.take();
    print(greeting.code);
    let login_r=ftp.login("user","pass");
    let login_reply=login_r.take();
    print(login_reply.code);
    let pwd_r=ftp.pwd();
    ps(pwd_r.take());
    let names_r=ftp.nlst("");
    let names=names_r.take();
    print(names.length());
    let data_r=ftp.retrbinary("hello.txt");
    ps(data_r.take());
    let stored=ftp.storbinary("upload.txt",
        String.from("uploaded-data"));
    print(stored.is_ok());
    let size_r=ftp.size("upload.txt");
    print(size_r.unwrap());
    let deleted=ftp.delete("upload.txt");
    print(deleted.is_ok());
    let quit_r=ftp.quit();
    let quit_reply=quit_r.take();
    print(quit_reply.code);
}
'''

SERVER = r'''
import "std/nx/http_server.nx";
import "std/nx/sys.nx";
function announce(port:long long):void {
    let text=pyi_i64_text(port);
    text.append("\n");
    let written=sys_stdout_write(text.to_string());
}
let mode=arg(1);
if mode=="http" {
    let server_r=http_server_bind_timeout("127.0.0.1",0,10000);
    let server=server_r.take();
    let port_r=server.port();
    announce(port_r.unwrap());
    let handled:long long=0;
    while handled<4 {
        let conn_r=server.accept_connection();
        if conn_r.is_err() {break;}
        let conn=conn_r.take();
        while handled<4 {
            let request_r=conn.read_request();
            if request_r.is_err() {
                let error_code=request_r.unwrap_err();
                if error_code!=104 {
                    let sent=conn.send_error(400);
                    assert(sent.is_ok());
                    handled=handled+1;
                }
                break;
            }
            let request=request_r.take();
            handled=handled+1;
            let path=request.path();
            if path.equals_text("/hello") {
                let headers=PyHeaders();
                headers.add("Content-Type","text/plain");
                headers.add("X-Test","nix-server");
                let sent=conn.send_response_full(200,move headers,
                    String.from("hello-from-nix"));
                assert(sent.is_ok());
            }else {
                if path.equals_text("/echo") {
                    let sent=conn.send_response(200,
                        "application/octet-stream",
                        request.body.clone());
                    assert(sent.is_ok());
                }else {
                    if path.equals_text("/chunked") {
                        let headers=PyHeaders();
                        headers.add("Content-Type","text/plain");
                        let head_sent=conn.send_chunked_head(200,
                            move headers);
                        assert(head_sent.is_ok());
                        let chunk1=conn.send_chunk(
                            String.from("chunk-one-"));
                        assert(chunk1.is_ok());
                        let chunk2=conn.send_chunk(
                            String.from("chunk-two"));
                        assert(chunk2.is_ok());
                        let finished=conn.finish_chunks();
                        assert(finished.is_ok());
                    }else {
                        let sent=conn.send_error(404);
                        assert(sent.is_ok());
                    }
                }
            }
            if !conn.keep_alive() {break;}
        }
        conn.close();
    }
    print(handled);
}
if mode=="tcp-echo" {
    let sock_r=socket_socket(socket_AF_INET(),socket_SOCK_STREAM());
    let listener=sock_r.take();
    let reuse=listener.setsockopt(socket_SOL_SOCKET(),
        socket_SO_REUSEADDR(),1);
    assert(reuse.is_ok());
    let bound=listener.bind("127.0.0.1",0);
    assert(bound.is_ok());
    let listening=listener.listen(5);
    assert(listening.is_ok());
    let addr_r=listener.getsockname();
    let addr=addr_r.take();
    announce(addr.port);
    let peer_r=listener.accept();
    let peer=peer_r.take();
    let line_r=peer.recv_line(1024);
    let line=line_r.take();
    let reply=String.from("echo:");
    reply.append_owned(move line);
    let sent=peer.sendall(move reply);
    assert(sent.is_ok());
    peer.close();
    listener.close();
    print("done");
}
if mode=="udp-echo" {
    let sock_r=socket_socket(socket_AF_INET(),socket_SOCK_DGRAM());
    let sock=sock_r.take();
    let bound=sock.bind("127.0.0.1",0);
    assert(bound.is_ok());
    let addr_r=sock.getsockname();
    let addr=addr_r.take();
    announce(addr.port);
    let timeout_set=sock.settimeout_ms(10000);
    assert(timeout_set.is_ok());
    let datagram_r=sock.recvfrom(1024);
    let datagram=datagram_r.take();
    let reply=String.from("echo:");
    reply.append_owned(datagram.data.clone());
    let sent=sock.sendto(move reply,datagram.host.to_string(),
        datagram.port);
    assert(sent.is_ok());
    print("done");
}
if mode=="tls-echo" {
    let server_r=http_server_bind_timeout("127.0.0.1",0,10000);
    let server=server_r.take();
    let port_r=server.port();
    announce(port_r.unwrap());
    let ctx_r=ssl_server_context(arg(2),arg(3));
    let ctx=ctx_r.take();
    let conn_r=server.accept_tls_connection(move ctx);
    let conn=conn_r.take();
    let request_r=conn.read_request();
    let request=request_r.take();
    let sent=conn.send_response(200,"text/plain",
        String.from("tls-hello"));
    assert(sent.is_ok());
    conn.close();
    print("done");
}
'''

SYS = r'''
import "std/nx/subprocess.nx";
import "std/nx/sqlite3.nx";
import "std/nx/shutil.nx";
import "std/nx/glob.nx";
import "std/nx/tempfile.nx";
import "std/nx/json.nx";
function ps(s:String):void {print(s.to_string());}
let root=arg(1);
let argv=Vector<String>();
argv.push(String.from("/bin/echo"));
argv.push(String.from("hello subprocess"));
let run_r=subprocess_run_simple(move argv);
let run_done=run_r.take();
print(run_done.returncode);
ps(run_done.stdout.clone());
let cat_argv=Vector<String>();
cat_argv.push(String.from("/bin/cat"));
let cat_r=subprocess_run(move cat_argv,
    String.from("stdin-data"),5000,"",Vector<Vector<String>>());
let cat_done=cat_r.take();
ps(cat_done.stdout.clone());
let env_argv=Vector<String>();
env_argv.push(String.from("/bin/sh"));
env_argv.push(String.from("-c"));
env_argv.push(String.from("printf %s $NIX_TIER2"));
let env_pairs=Vector<Vector<String>>();
let pair=Vector<String>();
pair.push(String.from("NIX_TIER2"));
pair.push(String.from("env-ok"));
env_pairs.push(move pair);
let env_r=subprocess_run(move env_argv,String(),5000,root,
    move env_pairs);
let env_done=env_r.take();
ps(env_done.stdout.clone());
let sleep_argv=Vector<String>();
sleep_argv.push(String.from("/bin/sleep"));
sleep_argv.push(String.from("5"));
let sleep_r=subprocess_run(move sleep_argv,String(),200,"",
    Vector<Vector<String>>());
print(sleep_r.unwrap_err());
let missing_argv=Vector<String>();
missing_argv.push(String.from("/nonexistent/nix-binary"));
let missing_r=subprocess_run_simple(move missing_argv);
print(missing_r.unwrap_err());
let fail_argv=Vector<String>();
fail_argv.push(String.from("/bin/false"));
let fail_r=subprocess_check_output(move fail_argv,String(),5000);
print(fail_r.unwrap_err());
let db_path=String.from(root);
db_path.append("/nix.db");
let conn_r=sqlite_connect(db_path.to_string());
let conn=conn_r.take();
let script_r=conn.executescript(
    "CREATE TABLE items(id INTEGER PRIMARY KEY, name TEXT, price REAL, data BLOB);");
print(script_r.unwrap());
let begin_r=conn.begin();
print(begin_r.is_ok());
let params=Vector<PySqlValue>();
params.push(sqlite_text("o'reilly; DROP TABLE items;--"));
params.push(sqlite_double(9.5));
params.push(sqlite_blob(String.from("blob-bytes")));
let insert_r=conn.execute_dml(
    "INSERT INTO items(name,price,data) VALUES(?,?,?)",move params);
print(insert_r.unwrap());
let commit_r=conn.commit();
print(commit_r.is_ok());
let cursor_r=conn.execute(
    "SELECT name,price,data FROM items WHERE id=?",
    Vector<PySqlValue>());
let cursor=cursor_r.take();
let row_r=cursor.fetchone();
let row_opt=row_r.take();
print(row_opt.is_none());
let params2=Vector<PySqlValue>();
params2.push(sqlite_int(1));
let cursor2_r=conn.execute(
    "SELECT name,price,data FROM items WHERE id=?",move params2);
let cursor2=cursor2_r.take();
let rows_r=cursor2.fetchall();
let rows=rows_r.take();
print(rows.length());
let row=rows.remove(0);
let name_value=row.remove(0);
let name_text=name_value.as_text();
ps(name_text.take());
let price_value=row.remove(0);
let price=price_value.as_double();
print(price.unwrap());
let blob_value=row.remove(0);
let blob_text=blob_value.as_text();
ps(blob_text.take());
let zip_path=String.from(root);
zip_path.append("/nix.zip");
let zip_writer=PyZipWriter();
zip_writer.writestr("from-nix.txt",
    String.from("zip from Nox zip from Nox"),zipfile_ZIP_DEFLATED());
let zip_written=zip_writer.write_to_file(zip_path.to_string());
print(zip_written.is_ok());
let py_zip_path=String.from(root);
py_zip_path.append("/py.zip");
let py_zip_r=zipfile_open_file(py_zip_path.to_string());
let py_zip=py_zip_r.take();
let py_zip_data=py_zip.read("from-python.txt");
ps(py_zip_data.take());
let tar_path=String.from(root);
tar_path.append("/nix.tar.gz");
let tar_writer=PyTarWriter();
tar_writer.add_bytes("from-nix.txt",String.from("tar from Nox"),
    420,1700000000);
let tar_written=tar_writer.write_to_file(tar_path.to_string(),true);
print(tar_written.is_ok());
let py_tar_path=String.from(root);
py_tar_path.append("/py.tar.gz");
let py_tar_r=tarfile_open_file(py_tar_path.to_string(),true);
let py_tar=py_tar_r.take();
let py_tar_data=py_tar.extractfile("from-python.txt");
ps(py_tar_data.take());
let gz_path=String.from(root);
gz_path.append("/nix.gz");
let gz_written=gzip_open_write(gz_path.to_string(),
    String.from("gzip from Nox"),-1);
print(gz_written.is_ok());
let py_gz_path=String.from(root);
py_gz_path.append("/py.gz");
let py_gz_data=gzip_open_read(py_gz_path.to_string());
ps(py_gz_data.take());
let tree_src=String.from(root);
tree_src.append("/tree");
let made=os_makedirs(tree_src.to_string());
assert(made.is_ok());
let tree_file=String.from(tree_src.to_string());
tree_file.append("/a.txt");
let wrote=io_open_write_text(tree_file.to_string(),"tree-data");
assert(wrote.is_ok());
let tree_sub=String.from(tree_src.to_string());
tree_sub.append("/sub");
let made_sub=os_makedirs(tree_sub.to_string());
assert(made_sub.is_ok());
let tree_file2=String.from(tree_sub.to_string());
tree_file2.append("/b.txt");
let wrote2=io_open_write_text(tree_file2.to_string(),"tree-data-2");
assert(wrote2.is_ok());
let tree_dst=String.from(root);
tree_dst.append("/tree-copy");
let copied=shutil_copytree(tree_src.to_string(),
    tree_dst.to_string());
print(copied.is_ok());
let pattern=String.from(root);
pattern.append("/tree/**/*.txt");
let found=glob_glob(pattern.to_string(),true);
print(found.length());
let archive_base=String.from(root);
archive_base.append("/archive");
let archive=shutil_make_archive(archive_base.to_string(),"zip",
    tree_src.to_string());
print(archive.is_ok());
let moved_src=String.from(root);
moved_src.append("/tree-copy/sub/b.txt");
let moved_dst=String.from(root);
moved_dst.append("/moved.txt");
let moved=shutil_move(moved_src.to_string(),moved_dst.to_string());
print(moved.is_ok());
let removed=shutil_rmtree(tree_dst.to_string());
print(removed.unwrap());
let usage_r=shutil_disk_usage(root);
let usage=usage_r.take();
print(usage.total>0);
let which=shutil_which("python3");
print(which.is_some());
let temp_r=tempfile_named_temporary_file("nix-",".txt",root,true);
let temp_file=temp_r.take();
let temp_name=temp_file.name();
let temp_written=temp_file.write(String.from("temp-data"));
print(temp_written.unwrap());
let temp_read=temp_file.read();
ps(temp_read.take());
temp_file.close();
print(os_path_exists(temp_name.to_string()));
let json_r=json_loads("{\"tier\": 2, \"ok\": true}");
let json_value=json_r.take();
let dumped=json_dumps(move json_value);
ps(move dumped);
'''


