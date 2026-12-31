# SPDX-License-Identifier: MIT
"""Helpers for tests/item13c_http_depth.py: Nox unit-program fixtures,
extracted verbatim to keep each file under the
1200-line cap. The suite entry point stays
tests/item13c_http_depth.py; it imports these names back."""


UNIT = r'''
import "std/http_depth2.nx";
function hexof(s:String):string {
    let out=String();
    for i in range(0,s.length()) {
        let b=(long long)s.byte_at(i);
        let hi=b/16;
        let lo=b%16;
        if hi<10 {out.append_byte((unsigned char)(48+hi));}
        else {out.append_byte((unsigned char)(87+hi));}
        if lo<10 {out.append_byte((unsigned char)(48+lo));}
        else {out.append_byte((unsigned char)(87+lo));}
    }
    return out.to_string();
}
function show_req(name:string,data:String):void {
    let r=hd_parse_request(data.clone());
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let m=r.take();
    print(name,"ok",m.method.to_string(),
        m.target.to_string(),m.version.to_string(),
        m.framing.to_string(),m.consumed,m.keep_alive,
        m.headers.length(),m.body.length());
    print(name,"body",hexof(m.body.clone()));
    print(name,"left",
        hexof(m.leftover(data.clone())));
    for i in range(0,m.headers.length()) {
        print(name,"h",m.headers.name_at(i),
            hexof(String.from(
                m.headers.value_at(i))));
    }
    for i in range(0,m.trailers.length()) {
        print(name,"t",m.trailers.name_at(i),
            m.trailers.value_at(i));
    }
}
function show_resp(name:string,data:String,
        method:string):void {
    let r=hd_parse_response(data.clone(),method);
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let m=r.take();
    print(name,"ok",m.status,hexof(m.reason.clone()),
        m.version.to_string(),m.framing.to_string(),
        m.consumed,m.keep_alive,m.headers.length(),
        m.body.length());
    print(name,"body",hexof(m.body.clone()));
    print(name,"left",
        hexof(m.leftover(data.clone())));
}
function show_ser(name:string,r:Result<String,int>):void {
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let s=r.take();
    print(name,"ok",s.length(),
        hexof(s.clone()));
}

// ---- request parse: valid ----
show_req("simple",String.from(
    "GET /x?y=1 HTTP/1.1\r\nHost: a\r\n\r\n"));
show_req("dup",String.from(
    "GET / HTTP/1.1\r\nX-A: 1\r\nX-A: 2\r\nx-a: 3\r\n\r\n"));
let obs=String.from("GET / HTTP/1.1\r\nX-O: a");
obs.append_byte(233);
obs.append("b\tc\r\n\r\n");
show_req("obs",move obs);
show_req("clbody",String.from(
    "POST /p HTTP/1.1\r\nContent-Length: 5\r\n\r\nhelloGET /next HTTP/1.1\r\n\r\n"));
show_req("dupcl-same",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5\r\nContent-Length: 05\r\n\r\nhello"));
show_req("commacl-same",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5, 5\r\n\r\nhello"));
show_req("chunked",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5;foo=bar;baz\r\nhello\r\n6; x = \"a b\"\r\n world\r\n0\r\nX-Trailer: yes\r\n\r\nNEXT"));
show_req("emptyval",String.from(
    "GET / HTTP/1.1\r\nX-Empty:\r\nX-Spaces:   \r\n\r\n"));
show_req("http10",String.from(
    "GET / HTTP/1.0\r\n\r\n"));
show_req("http10ka",String.from(
    "GET / HTTP/1.0\r\nConnection: keep-alive\r\n\r\n"));
show_req("http11close",String.from(
    "GET / HTTP/1.1\r\nConnection: Close\r\n\r\n"));
show_req("absolute",String.from(
    "GET http://example.com/x HTTP/1.1\r\n\r\n"));
show_req("asterisk",String.from(
    "OPTIONS * HTTP/1.1\r\n\r\n"));

// ---- request parse: strict rejects ----
show_req("folding",String.from(
    "GET / HTTP/1.1\r\nX-A: 1\r\n 2\r\n\r\n"));
show_req("barelf",String.from(
    "GET / HTTP/1.1\nHost: a\n\n"));
show_req("barecr",String.from(
    "GET / HTTP/1.1\rHost: a\r\n\r\n"));
show_req("spacecolon",String.from(
    "GET / HTTP/1.1\r\nHost : a\r\n\r\n"));
show_req("badmethod",String.from(
    "G@T / HTTP/1.1\r\n\r\n"));
show_req("badversion",String.from(
    "GET / HTTP/1.2\r\n\r\n"));
show_req("versionextra",String.from(
    "GET / HTTP/1.1extra\r\n\r\n"));
show_req("targetspace",String.from(
    "GET /a b HTTP/1.1\r\n\r\n"));
show_req("clte",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\nhello"));
show_req("tecl",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\nContent-Length: 5\r\n\r\n0\r\n\r\n"));
show_req("texchunked",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: xchunked\r\n\r\n"));
show_req("tegzip",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: gzip, chunked\r\n\r\n"));
show_req("teparam",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked; x=1\r\n\r\n"));
show_req("dupcl-diff",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5\r\nContent-Length: 6\r\n\r\nhello!"));
show_req("commacl-diff",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5, 6\r\n\r\nhello"));
show_req("clplus",String.from(
    "POST / HTTP/1.1\r\nContent-Length: +5\r\n\r\nhello"));
show_req("clspace",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5 5\r\n\r\n"));
show_req("chunkbadhex",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\nhello\r\n0\r\n\r\n"));
show_req("chunknocrlf",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhelloXX0\r\n\r\n"));
show_req("chunkbadext",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5; =x\r\nhello\r\n0\r\n\r\n"));
show_req("trailercl",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n1\r\na\r\n0\r\nContent-Length: 1\r\n\r\n"));
let ctrl=String.from("GET / HTTP/1.1\r\nX-A: a");
ctrl.append_byte(1);
ctrl.append("b\r\n\r\n");
show_req("ctrlval",move ctrl);
let del=String.from("GET / HTTP/1.1\r\nX-A: a");
del.append_byte(127);
del.append("\r\n\r\n");
show_req("delval",move del);
show_req("chunk10",String.from(
    "POST / HTTP/1.0\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n"));

// ---- incomplete is err 11, distinct ----
show_req("inc-head",String.from("GET / HTTP/1.1\r\nHo"));
show_req("inc-body",String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5\r\n\r\nhel"));
show_req("inc-chunk",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhel"));
show_req("inc-trailer",String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n1\r\na\r\n0\r\nX-T: y\r\n"));
show_req("inc-empty",String.from(""));
let big_head=String.from("GET / HTTP/1.1\r\nX-Big: ");
for i in range(0,70000) {big_head.append("a");}
big_head.append("\r\n\r\n");
show_req("bighead",move big_head);
let many=String.from("GET / HTTP/1.1\r\n");
for i in range(0,101) {
    many.append("X-H");
    many.append_i64(i);
    many.append(": v\r\n");
}
many.append("\r\n");
show_req("manyheaders",move many);
let lim=hd_parse_request_limits(String.from(
    "POST / HTTP/1.1\r\nContent-Length: 5\r\n\r\nhello"),
    65536,4);
print("bodycap",lim.is_err(),lim.unwrap_err());
let lim2=hd_parse_request_limits(String.from(
    "GET / HTTP/1.1\r\nHost: a\r\n\r\n"),10,100);
print("headcap",lim2.is_err(),lim2.unwrap_err());

// ---- response parse ----
show_resp("r200",String.from(
    "HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"),
    "GET");
show_resp("rchunk",String.from(
    "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n"),"GET");
show_resp("rclose",String.from(
    "HTTP/1.0 200 OK\r\n\r\nuntil close"),"GET");
show_resp("r204",String.from(
    "HTTP/1.1 204 No Content\r\nContent-Length: 5\r\n\r\nhello"),"GET");
show_resp("rhead",String.from(
    "HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nhello"),
    "HEAD");
show_resp("r100",String.from(
    "HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"),
    "POST");
show_resp("r304",String.from(
    "HTTP/1.1 304 Not Modified\r\nETag: \"x\"\r\n\r\n"),
    "GET");
show_resp("rconnect",String.from(
    "HTTP/1.1 200 OK\r\n\r\nTUNNEL"),"CONNECT");
show_resp("rbadstatus",String.from(
    "HTTP/1.1 99 Nope\r\n\r\n"),"GET");
show_resp("r600",String.from(
    "HTTP/1.1 600 Nope\r\n\r\n"),"GET");
let robs=String.from("HTTP/1.1 200 caf");
robs.append_byte(233);
robs.append("\r\nContent-Length: 0\r\n\r\n");
show_resp("robs",move robs,"GET");
show_resp("rclte",String.from(
    "HTTP/1.1 200 OK\r\nContent-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\nhello"),"GET");
show_resp("rnoreason",String.from(
    "HTTP/1.1 200\r\nContent-Length: 0\r\n\r\n"),"GET");

// ---- serialize ----
let h1=PyHeaders();
h1.add("Host","example.com");
h1.add("X-A","1");
show_ser("ser-req",hd_serialize_request("POST","/p",
    "HTTP/1.1",h1.clone(),String.from("hello"),
    false,PyHeaders()));
show_ser("ser-req-chunk",hd_serialize_request("POST",
    "/p","HTTP/1.1",h1.clone(),String.from("hello"),
    true,PyHeaders()));
let inj=PyHeaders();
inj.add("X-A","ok\r\nInjected: 1");
show_ser("ser-inject",hd_serialize_request("GET","/",
    "HTTP/1.1",inj.clone(),String(),false,
    PyHeaders()));
let clh=PyHeaders();
clh.add("Content-Length","5");
show_ser("ser-cl-supplied",hd_serialize_request("GET",
    "/","HTTP/1.1",clh.clone(),String(),false,
    PyHeaders()));
show_ser("ser-badtarget",hd_serialize_request("GET",
    "/a b","HTTP/1.1",PyHeaders(),String(),false,
    PyHeaders()));
show_ser("ser-chunk10",hd_serialize_request("POST","/",
    "HTTP/1.0",PyHeaders(),String.from("x"),true,
    PyHeaders()));
show_ser("ser-resp",hd_serialize_response(201,"",
    "HTTP/1.1",PyHeaders(),String.from("hi"),false,
    PyHeaders(),"GET"));
show_ser("ser-head",hd_serialize_response(200,"",
    "HTTP/1.1",PyHeaders(),String.from("hello"),
    false,PyHeaders(),"HEAD"));
show_ser("ser-204body",hd_serialize_response(204,"",
    "HTTP/1.1",PyHeaders(),String.from("x"),false,
    PyHeaders(),"GET"));
show_ser("ser-304",hd_serialize_response(304,"",
    "HTTP/1.1",PyHeaders(),String(),false,
    PyHeaders(),"GET"));
let badname=PyHeaders();
badname.add("Bad Name","v");
show_ser("ser-badname",hd_serialize_response(200,"",
    "HTTP/1.1",badname.clone(),String(),false,
    PyHeaders(),"GET"));

// chunk encode/decode roundtrip
let enc_r=hd_chunk_encode(String.from("hello world"),
    5,PyHeaders());
let enc=enc_r.take();
print("chunkenc",hexof(enc.clone()));
let dec_r=hd_chunk_decode(enc.clone(),100);
let dec=dec_r.take();
print("chunkdec",dec.body.to_string(),dec.consumed,
    enc.length());
let enc0_r=hd_chunk_encode(String(),0,PyHeaders());
print("chunkenc0",
    hexof(enc0_r.take()));
'''

UNIT2_FUNCS = r'''
function show_pipe(name:string,data:String):void {
    let r=hd_parse_request(data.clone());
    let m=r.take();
    let d=hd_pipeline_decision(move m);
    print(name,d.keep_alive,d.can_pipeline,
        d.reason_code);
}
function show_redir(name:string,status:long long,
        method:string,location:string,current:string)
        :void {
    let r=hd_redirect_decision(status,method,location,
                               current);
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let d=r.take();
    print(name,d.is_redirect,d.method.to_string(),
        d.drop_body,d.url.to_string(),
        d.strip_credentials);
}
function show_cookie(name:string,value:string,
        host:string,path:string,now:long long):void {
    let r=hd_cookie_parse_set_cookie(value,host,path,
                                     now);
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let c=r.take();
    print(name,"ok",c.name.to_string(),
        c.value.to_string(),c.domain.to_string(),
        c.path.to_string(),c.host_only,c.secure,
        c.http_only,c.same_site.to_string(),
        c.has_expiry,c.expires_at);
}
function show_neg(name:string,value:string):void {
    let r=hd_negotiate_content_encoding(value);
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let chosen=r.take();
    print(name,chosen.to_string());
}
function show_range(name:string,value:string,
        total:long long):void {
    let r=hd_parse_range(value,total);
    if r.is_err() {
        print(name,"err",r.unwrap_err());
        return;
    }
    let ranges=r.take();
    print(name,"count",ranges.length());
    while ranges.length()>0 {
        let range=ranges.remove(0);
        let rstart=range.start;
        let rend=range.end;
        let cr=hd_range_content_range(move range,total);
        print(name,rstart,rend,cr.to_string());
    }
}
function show_cond(name:string,header_name:string,
        header_value:string,current:string,
        method:string):void {
    let headers=PyHeaders();
    if len(header_name)>0 {
        headers.add(header_name,header_value);
    }
    let d=hd_conditional_status(headers.clone(),
                                current,method);
    print(name,d.status,d.proceed());
}
'''

UNIT2 = r'''
// ---- pipeline decisions ----
show_pipe("pipe11",String.from(
    "GET / HTTP/1.1\r\n\r\n"));
show_pipe("pipe10ka",String.from(
    "GET / HTTP/1.0\r\nConnection: keep-alive\r\n\r\n"));
show_pipe("pipeclose",String.from(
    "GET / HTTP/1.1\r\nConnection: close\r\n\r\n"));

// ---- redirects ----
show_redir("r301post",301,"POST","/new",
    "http://example.com/old");
show_redir("r302post",302,"POST","/new",
    "http://example.com/old");
show_redir("r303put",303,"PUT","/new",
    "http://example.com/old");
show_redir("r303head",303,"HEAD","/new",
    "http://example.com/old");
show_redir("r307post",307,"POST","/new",
    "http://example.com/old");
show_redir("r308delete",308,"DELETE","/new",
    "http://example.com/old");
show_redir("r301put",301,"PUT","/new",
    "http://example.com/old");
show_redir("r200",200,"GET","/new",
    "http://example.com/old");
show_redir("rnoloc",302,"GET","",
    "http://example.com/old");
show_redir("rrelative",302,"GET","../up?x=1",
    "http://example.com/a/b/c");
show_redir("rcross",302,"GET",
    "https://other.example/x",
    "http://example.com/old");
show_redir("rdowngrade",302,"GET",
    "http://example.com/x",
    "https://example.com/old");
show_redir("rfrag",302,"GET","/new",
    "http://example.com/old#section");
show_redir("rfrag2",302,"GET","/new#other",
    "http://example.com/old#section");
show_redir("rquery",302,"GET","?page=2",
    "http://example.com/list?page=1");
show_redir("rspace",302,"GET","/a b",
    "http://example.com/old");

// ---- cookies ----
show_cookie("c-basic","sid=abc; Path=/; HttpOnly",
    "example.com","/login",1000);
show_cookie("c-domain","sid=abc; Domain=.example.com",
    "www.example.com","/",1000);
show_cookie("c-domain-bad","sid=abc; Domain=other.com",
    "www.example.com","/",1000);
show_cookie("c-domain-child",
    "sid=abc; Domain=www.example.com",
    "example.com","/",1000);
show_cookie("c-defaultpath","sid=abc",
    "example.com","/a/b/c",1000);
show_cookie("c-defaultpath2","sid=abc",
    "example.com","/a",1000);
show_cookie("c-maxage","sid=abc; Max-Age=3600",
    "example.com","/",1000);
show_cookie("c-maxage0","sid=abc; Max-Age=0",
    "example.com","/",1000);
show_cookie("c-expires",
    "sid=abc; Expires=Sun, 06 Nov 1994 08:49:37 GMT",
    "example.com","/",1000);
show_cookie("c-expires850",
    "sid=abc; Expires=Sunday, 06-Nov-94 08:49:37 GMT",
    "example.com","/",1000);
show_cookie("c-expires-asctime",
    "sid=abc; Expires=Sun Nov  6 08:49:37 1994",
    "example.com","/",1000);
show_cookie("c-maxage-wins",
    "sid=abc; Max-Age=10; Expires=Sun, 06 Nov 1994 08:49:37 GMT",
    "example.com","/",1000);
show_cookie("c-badexpires","sid=abc; Expires=whenever",
    "example.com","/",1000);
show_cookie("c-samesite-none","sid=abc; SameSite=None",
    "example.com","/",1000);
show_cookie("c-samesite-none-secure",
    "sid=abc; SameSite=None; Secure",
    "example.com","/",1000);
show_cookie("c-host-prefix","__Host-sid=abc; Secure; Path=/",
    "example.com","/",1000);
show_cookie("c-host-prefix-bad",
    "__Host-sid=abc; Secure; Path=/x",
    "example.com","/x",1000);
show_cookie("c-secure-prefix","__Secure-sid=abc",
    "example.com","/",1000);
show_cookie("c-quoted","sid=\"abc\"; Path=/",
    "example.com","/",1000);
show_cookie("c-badvalue","sid=a b; Path=/",
    "example.com","/",1000);
show_cookie("c-badname","si d=abc; Path=/",
    "example.com","/",1000);
show_cookie("c-unknown-attr","sid=abc; Frobnicate=yes; Path=/",
    "example.com","/",1000);
print("date-imf",hd_parse_http_date(
    "Sun, 06 Nov 1994 08:49:37 GMT"));
print("date-bad",hd_parse_http_date("06 Foo 1994"));

let jar=HttpCookieJar();
let sc1=hd_cookie_parse_set_cookie(
    "a=1; Domain=example.com; Path=/","www.example.com",
    "/",1000);
print("jar-store1",jar.store(sc1.take(),1000),
    jar.length());
let sc2=hd_cookie_parse_set_cookie(
    "b=2; Path=/app","www.example.com","/app",1000);
print("jar-store2",jar.store(sc2.take(),1000),
    jar.length());
let sc3=hd_cookie_parse_set_cookie(
    "c=3; Path=/; Secure","www.example.com","/",1000);
print("jar-store3",jar.store(sc3.take(),1000),
    jar.length());
let send1=jar.cookie_header("www.example.com","/app/page",false,1000);
print("jar-send-http",send1.to_string());
let send2=jar.cookie_header("www.example.com","/app/page",true,1000);
print("jar-send-https",send2.to_string());
let send3=jar.cookie_header("other.example.com","/",true,1000);
print("jar-send-other",send3.to_string());
let send4=jar.cookie_header("www.example.com","/apple",true,1000);
print("jar-send-pathmiss",send4.to_string());
let sc4=hd_cookie_parse_set_cookie(
    "a=gone; Domain=example.com; Path=/; Max-Age=0",
    "www.example.com","/",1000);
print("jar-delete",jar.store(sc4.take(),1000),
    jar.length());
let send5=jar.cookie_header("www.example.com","/",true,1000);
print("jar-after-delete",send5.to_string());
let hdr_cookies=hd_cookie_parse_header(
    "x=1; y=\"2\"; bad pair; z=3");
print("cookie-header-count",hdr_cookies.length());
while hdr_cookies.length()>0 {
    let c=hdr_cookies.remove(0);
    print("cookie-header",c.name.to_string(),
        c.value.to_string());
}
print("domain-match",
    hd_cookie_domain_matches("www.example.com",
        "example.com"),
    hd_cookie_domain_matches("example.com",
        "example.com"),
    hd_cookie_domain_matches("badexample.com",
        "example.com"),
    hd_cookie_domain_matches("example.com",
        "www.example.com"));
print("path-match",
    hd_cookie_path_matches("/app/page","/app"),
    hd_cookie_path_matches("/apple","/app"),
    hd_cookie_path_matches("/app","/app"),
    hd_cookie_path_matches("/app/","/app/"),
    hd_cookie_path_matches("/other","/"));

// ---- content-encoding ----
let plain=String.from(
    "hello hello hello hello hello world");
let gz_r=hd_content_encode(plain.clone(),"gzip");
let gz=gz_r.take();
print("gzip-hex",hexof(gz.clone()));
let gz_back_r=hd_content_decode(gz.clone(),"gzip",
                                10000);
let gz_back=gz_back_r.take();
print("gzip-roundtrip",
    gz_back.equals_owned(plain.clone()));
let df_r=hd_content_encode(plain.clone(),"deflate");
let df=df_r.take();
print("deflate-hex",hexof(df.clone()));
let df_back_r=hd_content_decode(df.clone(),"deflate",
                                10000);
let df_back=df_back_r.take();
print("deflate-roundtrip",
    df_back.equals_owned(plain.clone()));
let cap_r=hd_content_decode(gz.clone(),"gzip",10);
print("gzip-cap",cap_r.is_err(),cap_r.unwrap_err());
let bad_r=hd_content_decode(String.from("not gzip"),
                            "gzip",10000);
print("gzip-bad",bad_r.is_err(),bad_r.unwrap_err());
let unk_r=hd_content_encode(plain.clone(),"br");
print("encode-br",unk_r.is_err(),unk_r.unwrap_err());
show_neg("neg-empty","");
show_neg("neg-gzip","gzip");
show_neg("neg-deflate","deflate");
show_neg("neg-both","deflate, gzip");
show_neg("neg-gzip-q0","gzip;q=0, deflate");
show_neg("neg-star","*");
show_neg("neg-star-q0","*;q=0");
show_neg("neg-star-q0-id","*;q=0, identity");
show_neg("neg-id-q0","identity;q=0");
show_neg("neg-q","gzip;q=0.5, deflate;q=1");
show_neg("neg-br-only","br");
show_neg("neg-badq","gzip;q=banana, deflate");

// ---- ranges ----
show_range("range-basic","bytes=0-4",10);
show_range("range-open","bytes=5-",10);
show_range("range-suffix","bytes=-3",10);
show_range("range-clamp","bytes=8-99",10);
show_range("range-multi","bytes=0-1, 4-5, -2",10);
show_range("range-multi-drop","bytes=0-1, 50-60",10);
show_range("range-unsat","bytes=50-60",10);
show_range("range-suffix0","bytes=-0",10);
show_range("range-reversed","bytes=5-2",10);
show_range("range-unit","items=0-4",10);
show_range("range-empty-total","bytes=0-",0);
let unsat_cr=hd_range_unsatisfiable_content_range(10);
print("range-unsat-cr",unsat_cr.to_string());
let applied_r=hd_apply_range(
    String.from("0123456789"),HttpRange(2,4));
let applied=applied_r.take();
print("range-apply",applied.to_string());
let applied_bad=hd_apply_range(
    String.from("0123"),HttpRange(2,9));
print("range-apply-bad",applied_bad.is_err(),
    applied_bad.unwrap_err());

// ---- etag / conditional ----
let etag=hd_etag_strong(String.from("hello"));
print("etag",etag.to_string());
let weak_etag=hd_etag_weak(String.from("hello"));
print("etag-weak",weak_etag.to_string());
print("etag-valid",hd_etag_valid("\"abc\""),
    hd_etag_valid("W/\"abc\""),hd_etag_valid("abc"),
    hd_etag_valid("\"a\"b\""),hd_etag_valid("\"\""));
print("etag-eq",
    hd_etag_weak_equals("W/\"abc\"","\"abc\""),
    hd_etag_strong_equals("W/\"abc\"","\"abc\""),
    hd_etag_strong_equals("\"abc\"","\"abc\""),
    hd_etag_weak_equals("\"abc\"","\"abd\""));
show_cond("cond-none","","","\"abc\"","GET");
show_cond("cond-inm-match","If-None-Match","\"abc\"",
    "\"abc\"","GET");
show_cond("cond-inm-match-put","If-None-Match","\"abc\"",
    "\"abc\"","PUT");
show_cond("cond-inm-weak","If-None-Match","W/\"abc\"",
    "\"abc\"","GET");
show_cond("cond-inm-list","If-None-Match",
    "\"x\", \"abc\"","\"abc\"","GET");
show_cond("cond-inm-star","If-None-Match","*",
    "\"abc\"","GET");
show_cond("cond-inm-star-none","If-None-Match","*",
    "","GET");
show_cond("cond-im-match","If-Match","\"abc\"",
    "\"abc\"","PUT");
show_cond("cond-im-fail","If-Match","\"xyz\"",
    "\"abc\"","PUT");
show_cond("cond-im-weak","If-Match","W/\"abc\"",
    "\"abc\"","PUT");
print("if-range",
    hd_if_range_matches("\"abc\"","\"abc\"",""),
    hd_if_range_matches("W/\"abc\"","\"abc\"",""),
    hd_if_range_matches(
        "Sun, 06 Nov 1994 08:49:37 GMT","",
        "Sun, 06 Nov 1994 08:49:37 GMT"),
    hd_if_range_matches(
        "Sun, 06 Nov 1994 08:49:37 GMT","",
        "Mon, 07 Nov 1994 08:49:37 GMT"));
// ---- extra depth ----
let ext_r=hd_chunk_decode(String.from(
    "5;foo=bar;baz; x=\"a b\"\r\nhello\r\n0\r\n\r\n"),
    100);
let ext=ext_r.take();
print("chunk-ext",ext.body.to_string(),
    ext.extensions.length());
while ext.extensions.length()>0 {
    let e=ext.extensions.remove(0);
    print("chunk-ext-item",e.to_string());
}
let stacked1_r=hd_content_encode(
    String.from("stacked-body"),"gzip");
let stacked1=stacked1_r.take();
let stacked2_r=hd_content_encode(stacked1.clone(),
                                 "deflate");
let stacked2=stacked2_r.take();
let unstacked_r=hd_content_decode_all(stacked2.clone(),
    "gzip, deflate",100000);
let unstacked=unstacked_r.take();
print("stacked",unstacked.to_string());
let jar2=HttpCookieJar();
let exp_cookie_r=hd_cookie_parse_set_cookie(
    "t=1; Path=/; Max-Age=10","example.com","/",1000);
let stored2=jar2.store(exp_cookie_r.take(),1000);
print("jar2-store",stored2,jar2.length());
print("jar2-purge",jar2.purge_expired(2000),
    jar2.length());
show_resp("r101",String.from(
    "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\nFRAME"),"GET");
let rt_r=hd_serialize_request("PUT","/x?y=2",
    "HTTP/1.1",PyHeaders(),String.from("payload"),
    true,PyHeaders());
let rt_wire=rt_r.take();
let rt_parse_r=hd_parse_request(rt_wire.clone());
let rt_msg=rt_parse_r.take();
print("roundtrip",rt_msg.method.to_string(),
    rt_msg.target.to_string(),
    rt_msg.body.to_string(),
    rt_msg.consumed==rt_wire.length());
show_ser("ser-head-chunk",hd_serialize_response(200,"",
    "HTTP/1.1",PyHeaders(),String.from("hello"),true,
    PyHeaders(),"HEAD"));
let te_space=hd_parse_request(String.from(
    "POST / HTTP/1.1\r\nTransfer-Encoding: chunked \r\n\r\n0\r\n\r\n"));
print("te-ows",te_space.is_ok());
'''
