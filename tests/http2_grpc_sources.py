"""Embedded Nox sources for tests/http2_grpc.py (0.85 split:
protocol peer programs as data, no test logic)."""

UNIT = r'''
import "std:web/grpc";
function hex_of(data:String):String {
    let out=pb_hex(data.clone());
    return move out;
}
function show(label:string,value:String):void {
    print(label,value.to_string());
}
function show_num(label:string,value:long long):void {
    print(label,value);
}
function show_bool(label:string,value:bool):void {
    print(label,value);
}
// --- Huffman RFC 7541 vectors ---
let vectors=Vector<string>();
vectors.push("www.example.com");
vectors.push("no-cache");
vectors.push("custom-key");
vectors.push("custom-value");
vectors.push("302");
vectors.push("private");
vectors.push("Mon, 21 Oct 2013 20:13:21 GMT");
vectors.push("https://www.example.com");
for i in range(0,vectors.length()) {
    let coded=h2_huffman_encode(String.from(vectors.at(i)));
    show("huff",hex_of(coded.clone()));
    let decoded=h2_huffman_decode(move coded);
    let text=decoded.take();
    show_bool("huff_rt",text.equals_text(vectors.at(i)));
}
// All-bytes Huffman round trip.
let all=String();
for i in range(0,256) {all.append_byte((unsigned char)i);}
for i in range(0,256) {all.append_byte((unsigned char)(255-i));}
let all_coded=h2_huffman_encode(all.clone());
let all_back=h2_huffman_decode(move all_coded);
let all_back_text=all_back.take();
show_bool("huff_all",all_back_text.equals_owned(all.clone()));
// Invalid Huffman: zero padding, EOS, truncated code.
let bad1=h2_huffman_decode(pb_from_hex("18"));
show_bool("huff_bad_pad",bad1.is_err());
let bad2=h2_huffman_decode(pb_from_hex("ffffffff"));
show_bool("huff_eos",bad2.is_err());
let bad3=h2_huffman_decode(pb_from_hex("fe"));
show_bool("huff_trunc",bad3.is_err());
let good_a=h2_huffman_decode(pb_from_hex("1f"));
show("huff_a",good_a.take());
// --- HPACK RFC 7541 C.3 (no Huffman) ---
let dec=HpackDecoder();
let req1_r=dec.decode(pb_from_hex(
    "828684410f7777772e6578616d706c652e636f6d"));
let req1=req1_r.take();
show_num("c3_1_count",req1.length());
show("c3_1_authority",req1.get(":authority"));
show_num("c3_1_table_size",dec.table.size);
let req2_r=dec.decode(pb_from_hex("828684be58086e6f2d6361636865"));
let req2=req2_r.take();
show("c3_2_cache",req2.get("cache-control"));
show_num("c3_2_table_size",dec.table.size);
let req3_r=dec.decode(pb_from_hex(
    "828785bf400a637573746f6d2d6b65790c637573746f6d2d76616c7565"));
let req3=req3_r.take();
show("c3_3_method",req3.get(":method"));
show("c3_3_path",req3.get(":path"));
show("c3_3_custom",req3.get("custom-key"));
show_num("c3_3_table_size",dec.table.size);
// --- HPACK RFC 7541 C.4 (Huffman) ---
let dec4=HpackDecoder();
let hreq1_r=dec4.decode(pb_from_hex(
    "828684418cf1e3c2e5f23a6ba0ab90f4ff"));
let hreq1=hreq1_r.take();
show("c4_1_authority",hreq1.get(":authority"));
let hreq2_r=dec4.decode(pb_from_hex(
    "828684be5886a8eb10649cbf"));
let hreq2=hreq2_r.take();
show("c4_2_cache",hreq2.get("cache-control"));
let hreq3_r=dec4.decode(pb_from_hex(
    "828785bf408825a849e95ba97d7f8925a849e95bb8e8b4bf"));
let hreq3=hreq3_r.take();
show("c4_3_custom",hreq3.get("custom-key"));
// --- HPACK C.5/C.6 responses (dynamic eviction at 256) ---
let dec5=HpackDecoder();
dec5.set_max_capacity(256);
let resp1_r=dec5.decode(pb_from_hex(
    "4803333032580770726976617465611d4d6f6e2c203231204f637420323031332032303a31333a323120474d546e1768747470733a2f2f7777772e6578616d706c652e636f6d"));
let resp1=resp1_r.take();
show("c5_1_status",resp1.get(":status"));
show("c5_1_location",resp1.get("location"));
show_num("c5_1_table_size",dec5.table.size);
let resp2_r=dec5.decode(pb_from_hex("4803333037c1c0bf"));
let resp2=resp2_r.take();
show("c5_2_status",resp2.get(":status"));
show("c5_2_cache",resp2.get("cache-control"));
show_num("c5_2_table_size",dec5.table.size);
let resp3_r=dec5.decode(pb_from_hex(
    "88c1611d4d6f6e2c203231204f637420323031332032303a31333a323120474d54c05a04677a6970"));
let resp3=resp3_r.take();
show("c5_3_status",resp3.get(":status"));
show("c5_3_encoding",resp3.get("content-encoding"));
show_num("c5_3_table_size",dec5.table.size);
// --- HPACK encoder: RFC C.4.1 bytes, dynamic reuse, sensitive ---
let enc=HpackEncoder();
let headers=H2HeaderList();
headers.add(":method","GET");
headers.add(":scheme","http");
headers.add(":path","/");
headers.add(":authority","www.example.com");
show("enc1",hex_of(enc.encode(headers.clone())));
show("enc2",hex_of(enc.encode(move headers)));
let secret=H2HeaderList();
secret.add("authorization","Bearer xyz");
let secret_block=enc.encode(move secret);
show_num("enc_sensitive_first",
         (long long)secret_block.byte_at(0)/16);
show_num("enc_sensitive_table",enc.table.size);
// Table size update emission after capacity change.
enc.set_capacity(128);
let small=H2HeaderList();
small.add(":status","200");
let small_block=enc.encode(move small);
show("enc_size_update",hex_of(small_block.clone()));
// Decoder rejects: index 0, unknown index, size update too big,
// size update after a field.
let dec_err=HpackDecoder();
let dec_e1=dec_err.decode(pb_from_hex("80"));
show_bool("dec_index0",dec_e1.is_err());
let dec_e2=dec_err.decode(pb_from_hex("fe"));
show_bool("dec_bad_index",dec_e2.is_err());
let dec_e3=dec_err.decode(pb_from_hex("3fe13f"));
show_bool("dec_big_update",dec_e3.is_err());
let dec_e4=dec_err.decode(pb_from_hex("8220"));
show_bool("dec_late_update",dec_e4.is_err());
// Literal without/never indexed decode (C.2.2/C.2.3 shapes).
let lit_dec=HpackDecoder();
let lit_r=lit_dec.decode(pb_from_hex(
    "040c2f73616d706c652f70617468"));
let lit=lit_r.take();
show("c2_path",lit.get(":path"));
let never_dec=HpackDecoder();
let never_r=never_dec.decode(pb_from_hex(
    "100870617373776f726406736563726574"));
let never=never_r.take();
show("c2_password",never.get("password"));
// --- Header validation ---
let ok_headers=H2HeaderList();
ok_headers.add(":method","GET"); ok_headers.add(":scheme","http");
ok_headers.add(":path","/");
show_num("validate_ok",h2_validate_headers(ok_headers.clone(),0));
let upper=H2HeaderList();
upper.add(":method","GET"); upper.add(":scheme","http");
upper.add(":path","/"); upper.add("X-Bad","v");
show_num("validate_upper",h2_validate_headers(upper.clone(),0));
let conn_h=H2HeaderList();
conn_h.add(":method","GET"); conn_h.add(":scheme","http");
conn_h.add(":path","/"); conn_h.add("connection","close");
show_num("validate_conn",h2_validate_headers(conn_h.clone(),0));
let te_h=H2HeaderList();
te_h.add(":method","GET"); te_h.add(":scheme","http");
te_h.add(":path","/"); te_h.add("te","gzip");
show_num("validate_te",h2_validate_headers(te_h.clone(),0));
let missing=H2HeaderList();
missing.add(":method","GET");
show_num("validate_missing",h2_validate_headers(missing.clone(),0));
let trailer_pseudo=H2HeaderList();
trailer_pseudo.add(":status","200");
show_num("validate_trailer",
         h2_validate_headers(trailer_pseudo.clone(),2));
// --- Protobuf golden vectors ---
let w=PbWriter();
w.int32_field(1,150);
show("pb_150",hex_of(w.finish()));
let w2=PbWriter();
w2.string_field(2,String.from("testing"));
show("pb_testing",hex_of(w2.finish()));
let w3=PbWriter();
w3.int32_field(1,-1);
show("pb_neg1",hex_of(w3.finish()));
let w4=PbWriter();
w4.sint32_field(1,-1);
w4.sint64_field(2,-2);
w4.uint64_field(3,300);
show("pb_zigzag",hex_of(w4.finish()));
show_num("pb_unzigzag",pb_unzigzag32(4294967295));
let w5=PbWriter();
w5.fixed32_field(1,305419896);
w5.fixed64_field(2,81985529216486895);
w5.float_field(3,1.5);
w5.double_field(4,1.5);
w5.bool_field(5,true);
show("pb_fixed",hex_of(w5.finish()));
let w6=PbWriter();
let packed=Vector<unsigned long long>();
packed.push(1); packed.push(2); packed.push(300);
w6.packed_varints(4,move packed);
show("pb_packed",hex_of(w6.finish()));
let w7=PbWriter();
let inner=PbWriter();
inner.int32_field(1,42);
w7.message_field(3,inner.finish());
show("pb_nested",hex_of(w7.finish()));
// Decode + unknown preservation + group.
let fields_r=pb_decode_all(pb_from_hex(
    "089601120774657374696e67980607"));
let fields=fields_r.take();
show_num("pb_fields",fields.length());
let f0=fields.remove(0);
show_num("pb_f0",f0.as_int64());
let reencoded=pb_encode_fields(move fields);
show("pb_reencode_tail",hex_of(reencoded.clone()));
let group_fields_r=pb_decode_all(pb_from_hex("0b08010c"));
let group_fields=group_fields_r.take();
show_num("pb_group_count",group_fields.length());
show("pb_group_reencode",
     hex_of(pb_encode_fields(move group_fields)));
// Packed decode both forms.
let packed_values_r=PbReader.packed_varints(
    pb_from_hex("0102ac02"));
let packed_values=packed_values_r.take();
show_num("pb_packed_len",packed_values.length());
show_num("pb_packed_last",(long long)packed_values.at(2));
// Errors: truncated varint, overflow, bad wire, field 0,
// length overrun.
let r1=PbReader(pb_from_hex("08"));
let pb_err_trunc_r=r1.tag();
show_bool("pb_err_trunc",pb_err_trunc_r.is_ok());
let r1b=PbReader(pb_from_hex("08"));
let t1_r=r1b.tag();
let t1=t1_r.take();
let pb_err_trunc2_r=r1b.varint();
show_bool("pb_err_trunc2",pb_err_trunc2_r.is_err());
let r2=PbReader(pb_from_hex("ffffffffffffffffffff7f"));
let pb_err_overflow_r=r2.varint();
show_bool("pb_err_overflow",pb_err_overflow_r.is_err());
let r3=PbReader(pb_from_hex("0e"));
let pb_err_wire_r=r3.tag();
show_bool("pb_err_wire",pb_err_wire_r.is_err());
let r4=PbReader(pb_from_hex("00"));
let pb_err_field0_r=r4.tag();
show_bool("pb_err_field0",pb_err_field0_r.is_err());
let r5=PbReader(pb_from_hex("1205746573"));
let t5_r=r5.tag();
let t5=t5_r.take();
let pb_err_len_r=r5.bytes();
show_bool("pb_err_len",pb_err_len_r.is_err());
// --- gRPC helpers ---
let framed=grpc_frame_message(String.from("abc"));
show("grpc_frame",hex_of(framed.clone()));
let parser=GrpcFrameParser(1024);
parser.feed(framed.substring(0,3));
let parser_wait=parser.next();
show_bool("grpc_parser_wait",parser_wait.is_none());
parser.feed(framed.substring(3,framed.length()));
let parsed_msg_r=parser.next();
let parsed_msg=parsed_msg_r.take();
show("grpc_parser_msg",parsed_msg.clone());
let two=GrpcMessages();
two.add(String.from("one"));
two.add(String.from("two"));
let two_parsed_r=grpc_parse_messages(two.framed(),1024);
let two_parsed=two_parsed_r.take();
show_num("grpc_two",two_parsed.length());
show("grpc_two_second",two_parsed.at(1));
let compressed=grpc_parse_messages(pb_from_hex("0100000000"),1024);
show_bool("grpc_compressed_err",compressed.is_err());
show("grpc_percent",
     grpc_percent_encode(String.from("a b%c\nd")));
let percent_back=grpc_percent_decode(
    String.from("a%20b%25c%0Ad"));
show("grpc_percent_back",hex_of(percent_back.clone()));
show("grpc_timeout",grpc_timeout_header(1500));
show("grpc_timeout_s",grpc_timeout_header(5000));
show_num("grpc_timeout_parse",
         grpc_parse_timeout(String.from("5S")));
show_num("grpc_timeout_parse_ms",
         grpc_parse_timeout(String.from("250m")));
show("grpc_b64",grpc_base64_encode(String.from("hello?")));
show("grpc_b64_back",
     grpc_base64_decode(String.from("aGVsbG8/")));
show("grpc_status_name",String.from(grpc_status_name(12)));
show("h2_error_name",String.from(h2_error_name(3)));
'''

EXPECTED_UNIT = [
    ("huff", "f1e3c2e5f23a6ba0ab90f4ff"), ("huff_rt", "true"),
    ("huff", "a8eb10649cbf"), ("huff_rt", "true"),
    ("huff", "25a849e95ba97d7f"), ("huff_rt", "true"),
    ("huff", "25a849e95bb8e8b4bf"), ("huff_rt", "true"),
    ("huff", "6402"), ("huff_rt", "true"),
    ("huff", "aec3771a4b"), ("huff_rt", "true"),
    ("huff", "d07abe941054d444a8200595040b8166e082a62d1bff"),
    ("huff_rt", "true"),
    ("huff", "9d29ad171863c78f0b97c8e9ae82ae43d3"),
    ("huff_rt", "true"),
    ("huff_all", "true"),
    ("huff_bad_pad", "true"), ("huff_eos", "true"),
    ("huff_trunc", "true"), ("huff_a", "a"),
    ("c3_1_count", "4"),
    ("c3_1_authority", "www.example.com"),
    ("c3_1_table_size", "57"),
    ("c3_2_cache", "no-cache"),
    ("c3_2_table_size", "110"),
    ("c3_3_method", "GET"), ("c3_3_path", "/index.html"),
    ("c3_3_custom", "custom-value"),
    ("c3_3_table_size", "164"),
    ("c4_1_authority", "www.example.com"),
    ("c4_2_cache", "no-cache"),
    ("c4_3_custom", "custom-value"),
    ("c5_1_status", "302"), ("c5_1_location", "https://www.example.com"),
    ("c5_1_table_size", "222"),
    ("c5_2_status", "307"), ("c5_2_cache", "private"),
    ("c5_2_table_size", "222"),
    ("c5_3_status", "200"), ("c5_3_encoding", "gzip"),
    ("c5_3_table_size", "222"),
    ("enc1", "828684418cf1e3c2e5f23a6ba0ab90f4ff"),
    ("enc2", "828684be"),
    ("enc_sensitive_first", "1"),
    ("enc_sensitive_table", "57"),
    ("enc_size_update", "3f6188"),
    ("dec_index0", "true"), ("dec_bad_index", "true"),
    ("dec_big_update", "true"), ("dec_late_update", "true"),
    ("c2_path", "/sample/path"),
    ("c2_password", "secret"),
    ("validate_ok", "0"), ("validate_upper", "2005"),
    ("validate_conn", "2005"), ("validate_te", "2005"),
    ("validate_missing", "2005"), ("validate_trailer", "2005"),
    ("pb_150", "089601"),
    ("pb_testing", "120774657374696e67"),
    ("pb_neg1", "08ffffffffffffffffff01"),
    ("pb_zigzag", "0801100318ac02"),
    ("pb_unzigzag", "-2147483648"),
    ("pb_fixed", "0d7856341211efcdab89674523011d0000c03f"
                 "21000000000000f83f2801"),
    ("pb_packed", "22040102ac02"),
    ("pb_nested", "1a02082a"),
    ("pb_fields", "3"), ("pb_f0", "150"),
    ("pb_reencode_tail", "120774657374696e67980607"),
    ("pb_group_count", "1"), ("pb_group_reencode", "0b08010c"),
    ("pb_packed_len", "3"), ("pb_packed_last", "300"),
    ("pb_err_trunc", "true"), ("pb_err_trunc2", "true"),
    ("pb_err_overflow", "true"), ("pb_err_wire", "true"),
    ("pb_err_field0", "true"), ("pb_err_len", "true"),
    ("grpc_frame", "0000000003616263"),
    ("grpc_parser_wait", "true"),
    ("grpc_parser_msg", "abc"),
    ("grpc_two", "2"), ("grpc_two_second", "two"),
    ("grpc_compressed_err", "true"),
    ("grpc_percent", "a b%25c%0Ad"),
    ("grpc_percent_back", "61206225630a64"),
    ("grpc_timeout", "1500m"), ("grpc_timeout_s", "5S"),
    ("grpc_timeout_parse", "5000"),
    ("grpc_timeout_parse_ms", "250"),
    ("grpc_b64", "aGVsbG8/"), ("grpc_b64_back", "hello?"),
    ("grpc_status_name", "UNIMPLEMENTED"),
    ("h2_error_name", "FLOW_CONTROL_ERROR"),
]

H2_SERVER = r'''
import "std:web/http2";
import "std:nx/sys";
class App extends H2Handler {
    public constructor() {super();}
    public override function handle(request:H2Request)
            :H2Response {
        let path=request.path();
        if path.equals_text("/echo") {
            let response=H2Response(200,request.body.clone());
            response.headers.add("content-type",
                                 "application/octet-stream");
            return move response;
        }
        if path.equals_text("/big") {
            let body=String();
            for i in range(0,7000) {body.append("0123456789");}
            let response=H2Response(200,move body);
            response.headers.add("content-type","text/plain");
            return move response;
        }
        if path.equals_text("/trailers") {
            let response=H2Response.text(200,"with trailers");
            response.trailers.add("x-checksum","abc123");
            return move response;
        }
        if path.equals_text("/chunks") {
            let response=H2Response(200,String());
            response.headers.add("content-type","text/plain");
            response.add_chunk(String.from("chunk1-"));
            response.add_chunk(String.from("chunk2-"));
            response.add_chunk(String.from("chunk3"));
            return move response;
        }
        if path.equals_text("/missing") {
            return H2Response.text(404,"nope");
        }
        let ua=request.header("user-agent");
        let body=String.from("hello:");
        body.append_owned(path.clone());
        body.append(":");
        body.append_owned(move ua);
        let response=H2Response(200,move body);
        response.headers.add("content-type","text/plain");
        response.headers.add("x-nix","h2c");
        return move response;
    }
}
let args=sys_argv();
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
let conns_text=args.remove(1);
let conns=h2_parse_uint(move conns_text);
let server=H2Server<App>(App());
print(server.serve("127.0.0.1",port,conns,0));
'''

H2_CLIENT = r'''
import "std:web/http2";
import "std:nx/sys";
function request_headers(path:string):H2HeaderList {
    let headers=H2HeaderList();
    headers.add(":method","GET");
    headers.add(":scheme","http");
    headers.add(":path",path);
    headers.add(":authority","127.0.0.1");
    headers.add("user-agent","nix-client");
    return move headers;
}
let args=sys_argv();
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
let connected=h2_connect("127.0.0.1",port,5000);
print("connect",connected.is_ok());
let conn=connected.take();
// Multiplexing: stream 1 opened but not ended, stream 3
// completes first, then stream 1 is finished.
let first=conn.open_stream(request_headers("/first"),
                           String(),false);
print("first_id",first.unwrap());
let third_r=conn.request(request_headers("/third"),String());
let third=third_r.take();
print("third_status",third.status());
let third_body=third.body.clone();
print("third_body",third_body.to_string());
let queued=conn.queue_data(first.unwrap(),String(),true);
print("queued",queued.is_ok());
let first_done_r=conn.collect(first.unwrap());
let first_done=first_done_r.take();
print("first_status",first_done.status());
let first_body=first_done.body.clone();
print("first_body",first_body.to_string());
// Trailers + chunks + 404 + ping.
let trailers_result=conn.request(request_headers("/trailers"),
                            String());
let trailers_r=trailers_result.take();
print("trailers_status",trailers_r.status());
let checksum=trailers_r.trailers.get("x-checksum");
print("trailers_checksum",checksum.to_string());
let chunks_result=conn.request(request_headers("/chunks"),
                          String());
let chunks_r=chunks_result.take();
let chunks_body=chunks_r.body.clone();
print("chunks_body",chunks_body.to_string());
let missing_result=conn.request(request_headers("/missing"),
                           String());
let missing_r=missing_result.take();
print("missing_status",missing_r.status());
let ping_data=String.from("12345678");
let ping_sent=conn.send_ping(move ping_data);
print("ping_sent",ping_sent.is_ok());
while !conn.ping_acked {
    let pumped=conn.pump_once();
    if pumped.is_err() {break;}
}
print("ping_acked",conn.ping_acked);
let ping_ack=conn.ping_ack_data.clone();
print("ping_ack_data",ping_ack.to_string());
// POST echo with a body larger than one frame.
let echo_headers=H2HeaderList();
echo_headers.add(":method","POST");
echo_headers.add(":scheme","http");
echo_headers.add(":path","/echo");
echo_headers.add(":authority","127.0.0.1");
let echo_body=String();
for i in range(0,4000) {echo_body.append("0123456789");}
let echo_r=conn.request(move echo_headers,echo_body.clone());
let echo_done=echo_r.take();
print("echo_len",echo_done.body.length());
print("echo_match",
      echo_done.body.equals_owned(echo_body.clone()));
let goaway=conn.send_goaway(0,"bye");
print("goaway_sent",goaway.is_ok());
conn.close();
'''

PAIR = r'''
import "std:web/http2";
import "std:nx/sys";
// In-process connection pair over loopback: manual pumping
// proves flow control, CONTINUATION, RST/GOAWAY and raw
// protocol errors without a second process.
let args=sys_argv();
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
let listener_r=h2_listen("127.0.0.1",port);
let listener=listener_r.take();
let client_sock_r=socket_create_connection("127.0.0.1",port,5000);
let client_sock=client_sock_r.take();
let server_sock_r=listener.accept();
let server_sock=server_sock_r.take();
let client=H2Connection(move client_sock,false);
let server=H2Connection(move server_sock,true);
server.local_initial_window=1024;
server.auto_replenish=false;
let _timeout_a=client.set_timeout_ms(5000);
let _timeout_b=server.set_timeout_ms(5000);
// Handshake needs interleaved pumping: client sends preface
// and SETTINGS, then both sides pump until settings seen.
let preface=String.from("PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n");
let _sent_preface=client.send_raw(move preface);
let _sent_settings=client.send_settings();
let server_hs=server.server_handshake();
print("server_hs",server_hs.is_ok());
while !client.settings_received {
    let pumped=client.pump_once();
    if pumped.is_err() {break;}
}
print("client_settings",client.settings_received);
print("peer_window",client.peer_initial_window);
// Flow control: 4096-byte body, stream window 1024.
let headers=H2HeaderList();
headers.add(":method","POST");
headers.add(":scheme","http");
headers.add(":path","/upload");
headers.add(":authority","127.0.0.1");
headers.add("content-length","4096");
let body=String();
for i in range(0,4096) {body.append_byte(120);}
let opened=client.open_stream(move headers,body.clone(),true);
let stream_id=opened.unwrap();
print("pending_after_open",client.stream_pending(stream_id));
print("send_window_after",client.stream_send_window(stream_id));
// Server reads HEADERS + first DATA (1024 bytes).
let _pumped1=server.pump_once();
let _pumped2=server.pump_once();
print("server_completed_early",server.completed_count());
// Client cannot send more until WINDOW_UPDATE.
print("pending_stalled",client.stream_pending(stream_id));
// Server grants stream + connection window; client flushes.
let _grant=server.send_window_update(stream_id,4096);
let _grant_conn=server.send_window_update(0,4096);
let _pumped3=client.pump_once();
let _pumped4=client.pump_once();
print("pending_after_grant",client.stream_pending(stream_id));
// Server receives the rest and completes the stream.
while server.completed_count()==0 {
    let pumped=server.pump_once();
    if pumped.is_err() {break;}
}
let done_r=server.take_any_completed();
let done=done_r.take();
print("uploaded_len",done.body.length());
print("uploaded_match",done.body.equals_owned(body.clone()));
// CONTINUATION: header value larger than one frame.
let big_headers=H2HeaderList();
big_headers.add(":method","GET");
big_headers.add(":scheme","http");
big_headers.add(":path","/big-header");
big_headers.add(":authority","127.0.0.1");
let big_value=String();
for i in range(0,20000) {
    big_value.append_byte((unsigned char)(33+(i*37)%90));
}
big_headers.add_owned(String.from("x-big"),big_value.clone());
let big_opened=client.open_stream(move big_headers,String(),true);
print("big_opened",big_opened.is_ok());
while server.completed_count()==0 {
    let pumped=server.pump_once();
    if pumped.is_err() {break;}
}
let big_done_r=server.take_any_completed();
let big_done=big_done_r.take();
let received_big=big_done.headers.get("x-big");
print("big_header_len",received_big.length());
// Unknown frame type + PRIORITY are ignored; PING acked.
let _unknown=client.send_frame(99,0,0,String.from("zz"));
let priority_payload=String();
for i in range(0,5) {priority_payload.append_byte(0);}
let _priority=client.send_frame(2,0,1,move priority_payload);
let _ping=client.send_ping(String.from("abcdefgh"));
let _pumped_a=server.pump_once();
let _pumped_b=server.pump_once();
let _pumped_c=server.pump_once();
while !client.ping_acked {
    let pumped=client.pump_once();
    if pumped.is_err() {break;}
}
print("ping_acked",client.ping_acked);
// RST_STREAM from client is recorded by server.
let rst_headers=H2HeaderList();
rst_headers.add(":method","GET");
rst_headers.add(":scheme","http");
rst_headers.add(":path","/cancel");
rst_headers.add(":authority","127.0.0.1");
let rst_opened=client.open_stream(move rst_headers,String(),false);
let rst_id=rst_opened.unwrap();
let _pumped_d=server.pump_once();
let _rst_sent=client.send_rst(rst_id,8);
let _pumped_e=server.pump_once();
print("server_rst_code",server.was_reset(rst_id));
// GOAWAY from server; new client streams refused locally.
let _goaway_sent=server.send_goaway(0,"done");
let _pumped_f=client.pump_once();
print("client_goaway",client.goaway_received);
print("goaway_last",client.goaway_last_stream);
client.close();
server.close();
'''

GRPC_PROG = r'''
import "std:web/grpc";
import "std:nx/sys";
class Echo extends GrpcService {
    public constructor() {super();}
    public override function handle(call:GrpcCall):GrpcResult {
        let path=call.path.clone();
        if path.equals_text("/echo.Echo/Say") {
            let result=GrpcResult.ok();
            result.messages.add(call.messages.at(0));
            result.metadata.add("x-echo","yes");
            let who=call.metadata_get("x-who");
            result.initial_metadata.add_owned(
                String.from("x-who-echo"),move who);
            return move result;
        }
        if path.equals_text("/echo.Echo/Stream") {
            let result=GrpcResult.ok();
            for i in range(0,3) {
                let message=String.from("item-");
                message.append_owned(h2_uint_text(i));
                result.messages.add(move message);
            }
            return move result;
        }
        if path.equals_text("/echo.Echo/Collect") {
            let total=String();
            for i in range(0,call.messages.length()) {
                total.append_owned(call.messages.at(i));
            }
            return GrpcResult.single(move total);
        }
        if path.equals_text("/echo.Echo/Chat") {
            let result=GrpcResult.ok();
            for i in range(0,call.messages.length()) {
                let reply=String.from("re:");
                reply.append_owned(call.messages.at(i));
                result.messages.add(move reply);
            }
            return move result;
        }
        if path.equals_text("/echo.Echo/Fail") {
            return GrpcResult.error(3,
                "bad input: 100% wrong\nreally");
        }
        return GrpcResult.error(12,"unknown method");
    }
}
let args=sys_argv();
let mode=args.remove(1);
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
if mode.equals_text("server") {
    let server=GrpcServer<Echo>(Echo());
    print(server.serve("127.0.0.1",port,1,0));
}else {
    let connected=grpc_connect("127.0.0.1",port,5000);
    print("connect",connected.is_ok());
    let client=connected.take();
    let metadata=H2HeaderList();
    metadata.add("x-who","alice");
    metadata.add_owned(String.from("grpc-timeout"),
                       grpc_timeout_header(5000));
    let say=client.unary("/echo.Echo/Say",
                         String.from("hello"),metadata.clone());
    let say_result=say.take();
    print("say_status",say_result.status);
    let say_msg=say_result.messages.at(0);
    print("say_msg",say_msg.to_string());
    let echo_meta=say_result.metadata.get("x-echo");
    print("say_meta",echo_meta.to_string());
    let who_echo=say_result.initial_metadata.get("x-who-echo");
    print("say_initial_meta",who_echo.to_string());
    let stream_r=client.unary("/echo.Echo/Stream",
                            String.from("go"),
                            H2HeaderList());
    let stream=stream_r.take();
    print("stream_status",stream.status);
    print("stream_count",stream.messages.length());
    let last=stream.messages.at(2);
    print("stream_last",last.to_string());
    let collect_messages=GrpcMessages();
    collect_messages.add(String.from("a"));
    collect_messages.add(String.from("b"));
    collect_messages.add(String.from("c"));
    let collected_r=client.call("/echo.Echo/Collect",
                              move collect_messages,
                              H2HeaderList());
    let collected=collected_r.take();
    let collected_msg=collected.messages.at(0);
    print("collect_msg",collected_msg.to_string());
    let chat_messages=GrpcMessages();
    chat_messages.add(String.from("one"));
    chat_messages.add(String.from("two"));
    let chat_r=client.call("/echo.Echo/Chat",move chat_messages,
                         H2HeaderList());
    let chat=chat_r.take();
    print("chat_count",chat.messages.length());
    let chat_first=chat.messages.at(0);
    print("chat_first",chat_first.to_string());
    let fail_r=client.unary("/echo.Echo/Fail",String.from("x"),
                          H2HeaderList());
    let fail=fail_r.take();
    print("fail_status",fail.status);
    let fail_msg=fail.message.clone();
    print("fail_msg_len",fail_msg.length());
    print("fail_msg_ok",
          fail_msg.equals_text("bad input: 100% wrong\nreally"));
    let unknown_r=client.unary("/echo.Echo/Nope",String.from("x"),
                             H2HeaderList());
    let unknown=unknown_r.take();
    print("unknown_status",unknown.status);
    client.close();
}
'''

ECHO_PROTO = """
syntax = "proto3";
package echo;
message SayRequest { string name = 1; int32 count = 2;
                     repeated sint32 samples = 3; }
message SayResponse { string text = 1; repeated int32 values = 2; }
service Echo {
  rpc Say (SayRequest) returns (SayResponse);
  rpc Stream (SayRequest) returns (stream SayResponse);
  rpc Collect (stream SayRequest) returns (SayResponse);
}
"""

GEN_MAIN = r'''
class EchoImpl extends EchoService {
    public constructor() {super();}
    public override function say(request:SayRequest)
            :SayResponse {
        let response=SayResponse();
        response.text.append("hello ");
        response.text.append_owned(request.name.clone());
        response.values.push(request.count);
        for i in range(0,request.samples.length()) {
            response.values.push(request.samples.at(i));
        }
        return move response;
    }
    public override function stream(request:SayRequest)
            :Vector<SayResponse> {
        let out=Vector<SayResponse>();
        for i in range(0,2) {
            let response=SayResponse();
            response.text.append_owned(request.name.clone());
            response.values.push(i);
            out.push(move response);
        }
        return move out;
    }
    public override function collect(
            requests:Vector<SayRequest>):SayResponse {
        let response=SayResponse();
        let total:long long=0;
        while requests.length()>0 {
            let item=requests.remove(0);
            total=total+item.count;
        }
        response.values.push(total);
        return move response;
    }
}
let args=sys_argv();
let mode=args.remove(1);
let port_text=args.remove(1);
let port=h2_parse_uint(move port_text);
if mode.equals_text("server") {
    let server=GrpcServer<EchoImpl>(EchoImpl());
    print(server.serve("127.0.0.1",port,1,0));
}else {
    let connected=grpc_connect("127.0.0.1",port,5000);
    print("connect",connected.is_ok());
    let stub=EchoClient(connected.take());
    let request=SayRequest();
    request.name.append("bob");
    request.count=7;
    request.samples.push(1);
    request.samples.push(-2);
    let response_r=stub.say(request.clone(),H2HeaderList());
    print("say_ok",response_r.is_ok());
    let response=response_r.take();
    print("say_text",response.text.to_string());
    print("say_values",response.values.length());
    print("say_value1",response.values.at(1));
    let streamed_r=stub.stream(request.clone(),H2HeaderList());
    let streamed=streamed_r.take();
    print("stream_count",streamed.length());
    let requests=Vector<SayRequest>();
    let first=SayRequest();
    first.count=10;
    requests.push(move first);
    let second=SayRequest();
    second.count=32;
    requests.push(move second);
    let collected_r=stub.collect(move requests,H2HeaderList());
    let collected=collected_r.take();
    print("collect_total",collected.values.at(0));
    stub.client.close();
}
'''


