# SPDX-License-Identifier: MIT
"""Behavioural driver table b for item28d_library_audit (split for the 1,200-line structure cap; data only)."""
DRIVERS_B = [('web_context_data_grpc_hpack_http_protobuf_router',
  'import "std/web/context.nx";\n'
  'import "std/web/data.nx";\n'
  'import "std/web/grpc.nx";\n'
  'import "std/web/hpack.nx";\n'
  'import "std/web/http_parse.nx";\n'
  'import "std/web/protobuf.nx";\n'
  'import "std/web/router.nx";\n'
  'import "std/web/server.nx";\n'
  'import "std/web/supervisor.nx";\n'
  'import "std/web/task.nx";\n'
  'import "std/web/observability.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'let ud=web_url_decode("a+b%20c%zz%2",true); ps(ud.clone());\n'
  'let ud2=web_url_decode("a+b",false); ps(ud2.clone());\n'
  'let ue=web_url_encode("a b/c?d=e&f"); ps(ue.clone());\n'
  'let he=web_html_escape("<script>alert(\\"x\\")</script>"); ps(he.clone());\n'
  'let pairs=web_parse_pairs("a=1&b=two+words&a=2&flag"); print(pairs.length());\n'
  'let pv=web_pairs_get(pairs.clone(),"b"); let pvv=pv.take(); ps(pvv.clone());\n'
  'let pv2=web_pairs_get(pairs.clone(),"missing"); print(pv2.is_none());\n'
  'let sess=web_session_encode("secret-key","user=ada"); ps(sess.clone());\n'
  'let sdec=web_session_decode("secret-key",sess.to_string()); let sdecv=sdec.take(); '
  'ps(sdecv.clone());\n'
  'let sbad=web_session_decode("wrong-key",sess.to_string()); print(sbad.is_none());\n'
  'let args=Vector<string>(); args.push("SET"); args.push("k"); args.push("v v");\n'
  'let re=redis_encode(args.clone()); ps(re.clone());\n'
  'print(db_u32(String.from("abcd"),0)); let db4=db_u32_bytes(16909060); '
  'ps(hex_encode(db4.clone()));\n'
  'let pgraw=String.from("SERROR"); pgraw.append_byte(0); pgraw.append("C42P01"); '
  'pgraw.append_byte(0); pgraw.append("Mrelation missing"); pgraw.append_byte(0); '
  'pgraw.append_byte(0); let pgerr=pg_error_text(pgraw.clone()); ps(pgerr.clone());\n'
  'print(pg_affected(String.from("INSERT 0 3"))); print(pg_affected(String.from("SELECT 7"))); '
  'print(pg_affected(String.from("garbage")));\n'
  'let scram=pg_scram_field(String.from("r=nonce,s=salt,i=4096"),"i="); ps(scram.clone());\n'
  'print(grpc_status_name(grpc_not_found())); print(grpc_status_name(999));\n'
  'let frame=grpc_frame_message(String.from("hello")); print(frame.length()); '
  'ps(hex_encode(frame.clone()));\n'
  'let msgs=grpc_parse_messages(frame.clone(),1024); let msgv=msgs.take(); print(msgv.length());\n'
  'let msgbig=grpc_parse_messages(frame.clone(),2); print(msgbig.is_err());\n'
  'let msgtrunc=grpc_parse_messages(frame.substring(0,3),1024); print(msgtrunc.is_err());\n'
  'let pct=grpc_percent_encode(String.from("a b%c")); ps(pct.clone()); let '
  'pctd=grpc_percent_decode(pct.clone()); ps(pctd.clone());\n'
  'let th=grpc_timeout_header(1500); ps(th.clone()); print(grpc_parse_timeout(th.clone())); '
  'print(grpc_parse_timeout(String.from("garbage")));\n'
  'let gb=grpc_base64_encode(String.from("hi?")); ps(gb.clone()); let '
  'gbd=grpc_base64_decode(gb.clone()); ps(gbd.clone());\n'
  'let huff=h2_huffman_encode(String.from("www.example.com")); ps(hex_encode(huff.clone()));\n'
  'let hdec=h2_huffman_decode(huff.clone()); let hdecv=hdec.take(); ps(hdecv.clone());\n'
  'let hbad=h2_huffman_decode(String.from("")); print(hbad.is_ok());\n'
  'let sn=h2_static_name(2); ps(sn.clone()); let sv=h2_static_value(2); ps(sv.clone()); let '
  'sn0=h2_static_name(0); print(sn0.length());\n'
  'print(web_reason(200)); print(web_reason(418)); print(web_reason(999));\n'
  'let eb=web_error_bytes(404,"nope"); ps(eb.clone());\n'
  'print(web_parse_cl(String.from("123"))); print(web_parse_cl(String.from("12x"))); '
  'print(web_parse_cl(String.from("-5"))); '
  'print(web_parse_cl(String.from("999999999999999999999")));\n'
  'print(web_parse_hex("ff")); print(web_parse_hex("zz")); '
  'print(web_parse_hex("fffffffffffffffff"));\n'
  'let chunked=String.from("5\\r\\nhello\\r\\n0\\r\\n\\r\\n"); '
  'print(web_chunked_consumed(chunked.clone(),0,1024));\n'
  'let dec=web_decode_chunked(chunked.clone(),0,1024); ps(dec.clone());\n'
  'let chunkbad=String.from("zz\\r\\nhello\\r\\n"); let '
  'decbad=web_decode_chunked(chunkbad.clone(),0,1024); print(decbad.length());\n'
  'let chunkbig=String.from("5\\r\\nhello\\r\\n0\\r\\n\\r\\n"); let '
  'decbig=web_decode_chunked(chunkbig.clone(),0,2); print(decbig.length());\n'
  'print(web_content_type("a.html")); print(web_content_type("a.unknownext")); '
  'print(web_content_type("noext"));\n'
  'let '
  'ctx=WebContext(String.from("GET"),String.from("/x"),String.from(""),PyHeaders(),String.from(""),String.from("127.0.0.1"));\n'
  'let req=String.from("GET /users/42?tab=a HTTP/1.1\\r\\nHost: example.com\\r\\nContent-Length: '
  '0\\r\\n\\r\\n");\n'
  'let parsed=web_parse_request(req.clone(),16384,1048576,String.from("127.0.0.1"),move ctx);\n'
  'ps(parsed.method.clone()); ps(parsed.path.clone()); ps(parsed.query_text.clone()); '
  'print(parsed.status);\n'
  'let '
  'ctx2=WebContext(String.from("GET"),String.from("/"),String.from(""),PyHeaders(),String.from(""),String.from(""));\n'
  'let badreq=String.from("GARBAGE\\r\\n\\r\\n");\n'
  'let parsedbad=web_parse_request(badreq.clone(),16384,1024,String.from(""),move ctx2); '
  'print(parsedbad.status);\n'
  'let '
  'ctx3=WebContext(String.from("POST"),String.from("/"),String.from(""),PyHeaders(),String.from(""),String.from(""));\n'
  'let bigreq=String.from("POST / HTTP/1.1\\r\\nHost: x\\r\\nContent-Length: '
  '999999999\\r\\n\\r\\n");\n'
  'let parsedbig=web_parse_request(bigreq.clone(),16384,1024,String.from(""),move ctx3); '
  'print(parsedbig.status);\n'
  'print(pb_zigzag32(-1)); print(pb_unzigzag32(1)); print(pb_zigzag64(-9223372036854775807)); '
  'print(pb_unzigzag64(pb_zigzag64(-123456789)));\n'
  'let segs=web_split_path("/users/42/posts/"); print(segs.length()); print(segs.at(0)); '
  'print(segs.at(2));\n'
  'let ws=web_ws_frame(1,String.from("hi")); ps(hex_encode(ws.clone()));\n'
  'let wsbig=web_ws_frame(2,String.from("x")); print(wsbig.length());\n'
  'print(web_is_worker());\n'
  'let tok=web_context_with_timeout(1000); print(tok.deadline_ms>0);\n'
  'print(web_is_health_path("/healthz")); print(web_is_health_path("/api/health")); '
  'print(web_is_health_path("/"));\n'
  'let x1=pg_xor(String.from("abc"),String.from("xyz")); print(x1.length());\n',
  ['a b c%zz%2',
   'a+b',
   'a%20b%2Fc%3Fd%3De%26f',
   '&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;',
   '8',
   'two words',
   'true',
   'dXNlcj1hZGE=.i6X1AKrxM6yQWtt2OizjdYWnaoWv7aaguSN_cB-ncH0=',
   'user=ada',
   'true',
   '*3',
   '$3',
   'SET',
   '$1',
   'k',
   '$3',
   'v v',
   '',
   '1633837924',
   '01020304',
   '42P01: relation missing',
   '3',
   '7',
   '0',
   '4096',
   'NOT_FOUND',
   'UNKNOWN',
   '10',
   '000000000568656c6c6f',
   '1',
   'true',
   'true',
   'a b%25c',
   'a b%c',
   '1500m',
   '1500',
   '-1',
   'aGk/',
   'hi?',
   'f1e3c2e5f23a6ba0ab90f4ff',
   'www.example.com',
   'true',
   ':method',
   'GET',
   '0',
   'OK',
   "I'm a teapot",
   '',
   'HTTP/1.1 404 Not Found',
   'Content-Type: application/json',
   'Content-Length: 17',
   'RE:Date: .* GMT',
   'Server: Nox-web/0.68',
   'Connection: close',
   '',
   '{"error": "nope"}',
   '123',
   '-1',
   '-1',
   '-1',
   '255',
   '-1',
   '-2',
   '15',
   'hello',
   '0',
   '0',
   'text/html; charset=utf-8',
   'application/octet-stream',
   'application/octet-stream',
   'GET',
   '/users/42',
   'tab=a',
   '70',
   '-400',
   '-413',
   '1',
   '-1',
   '18446744073709551613',
   '-123456789',
   '3',
   'users',
   'posts',
   '81026869',
   '3',
   'false',
   'true',
   'true',
   'false',
   'false',
   '3',
   '']),
 ('nui_pure_osdepth_platform_components',
  'import "std/nui/nui.nx";\n'
  'import "std/nui/osdepth.nx";\n'
  'import "std/nui/platform_mac.nx";\n'
  'import "std/nui/platform_win.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'print(nui_platform_name_mac()); print(nui_platform_name_win());\n'
  'let c=nui_rgb(10,20,30); print(nui_red_of(c)); print(nui_green_of(c)); print(nui_blue_of(c)); '
  'print(nui_alpha_of(c));\n'
  'let c2=nui_with_alpha(c,128); print(nui_alpha_of(c2)); '
  'print(nui_mix(nui_rgb(0,0,0),nui_rgb(255,255,255),0.5)==nui_rgb(127,127,127));\n'
  'print(nui_rgb(300,-5,30)==nui_rgb(255,0,30));\n'
  'print(nui_floor(-1.5)); print(nui_ceil(-1.5)); print(nui_clamp_d(5.0,0.0,1.0)); let '
  'ns=nui_number_string(-42); ps(ns.clone());\n'
  'let px=nui_make_pixels(3,2); print(px.length());\n'
  'let sig=nui_png_signature(); print(sig.length()); print((long long)sig.at(0)); print((long '
  'long)sig.at(1));\n'
  'let ihdr=nui_png_ihdr(2,3); print(ihdr.length());\n'
  'print(nui_is_leap(2024)); print(nui_is_leap(1900)); print(nui_days_in_month(2024,2)); '
  'print(nui_days_in_month(2023,2)); print(nui_days_in_month(2023,13));\n'
  'print(nui_weekday(1970,1,1)); print(nui_weekday(2026,12,29)); print(nui_month_name(1)); '
  'print(nui_month_name(13));\n'
  'print(nui_contains_ci("Hello World","world")); '
  'print(nui_fuzzy_score("hello","hlo")>nui_fuzzy_score("hello","xyz"));\n'
  'let fd=nui_format_double(3.14159,2); ps(fd.clone()); let fd2=nui_format_double(-0.004,2); '
  'ps(fd2.clone());\n'
  'print(nui_parse_double("2.5")); print(nui_parse_double("garbage")); '
  'print(nui_is_number("-1.5e3")); print(nui_is_number("1.2.3"));\n'
  'let sc=nui_split_char("a,b,,c",44); print(sc.length()); print(sc.at(2));\n'
  'print(nui_count_occurrences("aaaa","aa")); let rep=nui_replace_all("aaa","aa","b"); '
  'ps(rep.clone());\n'
  'print(nui_parse_int("-42")); print(nui_parse_int("42x")); print(nui_file_ext("a.tar.gz")); '
  'print(nui_file_ext("noext")); print(nui_is_dir_entry("dir/"));\n'
  'print(nui_key_name(27)); print(nui_key_name(65)); print(nui_key_name(99999));\n'
  'let grad0=nui_gradient_color(0.0); let grad1=nui_gradient_color(1.0); print(grad0!=grad1); '
  'print(nui_gradient_color(-1.0)==grad0); print(nui_gradient_color(2.0)==grad1);\n'
  'let glyphs=nui_font_glyphs(); print(glyphs.length()>0);\n'
  'print(nui_hex_value(65)); print(nui_hex_value(103));\n'
  'print(nui_utf8_len("abc",0,3)); let euro="€"; print(nui_utf8_len(euro,0,3)); '
  'print(nui_utf8_code(euro,0,3));\n'
  'print(nui_glyph_index(65)>=0); print(nui_glyph_index(128512));\n'
  'let codes=nui_ext_codes(); print(codes.length()>0); let emoji=nui_emoji_codes(); '
  'print(emoji.length()>0);\n'
  'print(nui_arabic_dual(1576)); print(nui_arabic_form(1576,0));\n'
  'let dec=nui_utf8_decode("a€b"); print(dec.length()); print(dec.at(1));\n'
  'let enc=nui_utf8_encode(8364); ps(enc.clone()); let encbad=nui_utf8_encode(55296); '
  'print(encbad.length());\n'
  'print(nui_is_rtl(1576)); print(nui_is_rtl(65)); print(nui_has_rtl("abc")); '
  'print(nui_cluster_count("hello"));\n'
  'let tree=nui_a11y_add("",0,"window","Main","",false);\n'
  'let tree2=nui_a11y_add(tree.to_string(),1,"button","OK","",true);\n'
  'let tree3=nui_a11y_add(tree2.to_string(),1,"button","Cancel","",true);\n'
  'print(nui_a11y_count(tree3.to_string())); print(nui_a11y_role(tree3.to_string(),1)); '
  'print(nui_a11y_name(tree3.to_string(),2));\n'
  'print(nui_a11y_focus_next(tree3.to_string(),1)); '
  'print(nui_a11y_focus_prev(tree3.to_string(),2)); '
  'print(nui_a11y_find(tree3.to_string(),"button","Cancel"));\n'
  'let san=nui_a11y_sanitize("a\\tb\\nc"); ps(san.clone());\n'
  'print(nui_ime_is_dead(96)); let ime=nui_ime_encode(233); ps(ime.clone());\n'
  'let uris=nui_uri_list_format("file:///tmp/a.txt"); '
  'print(nui_uri_list_count(uris.to_string()));\n'
  'let fpath=nui_file_uri_path("file:///tmp/a%20b.txt"); ps(fpath.clone());\n'
  'print(nui_target_negotiate("text/plain,text/html","text/html"));\n'
  'let ui=Nui(400,300,1.0); ui.begin_frame(nui_input_idle());\n'
  'ui.column_begin(20.0,10.0); ui.heading("Title",1); ui.text("hello"); ui.label("lab"); '
  'ui.paragraph("some words here to wrap around the frame width nicely");\n'
  'let clicked=ui.button("OK"); print(clicked);\n'
  'ui.column_end(); print(ui.canvas.hash_pixels()!=0);\n'
  'print(nui_is_number("1e")); print(nui_is_number("--1")); print(nui_is_number(".5")); '
  'print(nui_is_number("5.")); print(nui_hex_value(70)); print(nui_days_in_month(2023,0)); '
  'print(nui_month_name(0)=="");\n',
  ['macos (seam: clipboard/IME/drag-drop/a11y declared, not executed)',
   'windows (seam: clipboard/IME/drag-drop/a11y declared, not executed)',
   '10',
   '20',
   '30',
   '255',
   '128',
   'true',
   'true',
   '-2',
   '-1',
   '1',
   '-42',
   '6',
   '8',
   '137',
   '80',
   '13',
   'true',
   'false',
   '29',
   '28',
   '0',
   '3',
   '1',
   'January',
   '',
   'true',
   'true',
   '3.14',
   '-0.00',
   '2.5',
   '0',
   'true',
   'false',
   '4',
   '',
   '2',
   'ba',
   '-42',
   '42',
   'gz',
   '',
   'true',
   'Esc',
   'Key',
   'Key',
   'true',
   'true',
   'true',
   'true',
   '10',
   '0',
   '1',
   '3',
   '8364',
   'true',
   '31',
   'true',
   'true',
   'true',
   '65167',
   '3',
   '8364',
   '€',
   '3',
   'true',
   'false',
   'false',
   '5',
   '3',
   'button',
   'Cancel',
   '2',
   '1',
   '2',
   'a\tb c',
   'true',
   'é',
   '1',
   '/tmp/a b.txt',
   'text/html',
   'false',
   'true',
   'false',
   'false',
   'true',
   'true',
   '15',
   '0',
   'true',
   '']),
 ('terminal_regex_proto_grammar_fuzz_testing_unicode',
  'import "std/terminal_input.nx";\n'
  'import "std/terminal_screen.nx";\n'
  'import "std/regex_unicode.nx";\n'
  'import "std/proto_gen_service.nx";\n'
  'import "std/grammar_core.nx";\n'
  'import "std/fuzz.nx";\n'
  'import "std/testing_bench.nx";\n'
  'import "std/unicode_tables.nx";\n'
  'import "std/unicode_bidi_tables.nx";\n'
  'import "std/unicode_collate_tables.nx";\n'
  'import "std/vt_charset.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'let parser=TermInputParser();\n'
  'let esc=String(); esc.append_byte(27); esc.append("[A"); esc.append("x");\n'
  'let events=parser.feed(esc.clone()); print(events.length());\n'
  'let e0=events.remove(0); print(e0.kind); print(e0.code); print(term_key_up());\n'
  'let e1=events.remove(0); print(e1.kind); print(e1.code);\n'
  'let paste=String(); paste.append_byte(27); paste.append("[200~hello"); paste.append_byte(27); '
  'paste.append("[201~");\n'
  'let pev=parser.feed(paste.clone()); print(pev.length()); let pe=pev.remove(0); print(pe.kind); '
  'ps(pe.text.clone());\n'
  'let lone=String(); lone.append_byte(27);\n'
  'let lev=parser.feed(lone.clone()); print(lev.length()); let flushed=parser.flush(); '
  'print(flushed.length()); let fe=flushed.remove(0); print(fe.kind); print(fe.code); '
  'print(term_key_escape());\n'
  'let scr_r=term_screen_new(10,3); let scr=scr_r.take(); print(scr.width()); '
  'print(scr.height());\n'
  'let wrote=scr.write_text_at(0,0,String.from("hello"),ansi_style_default()); print(wrote);\n'
  'let cello=scr.cell_at(1,0); let cell=cello.take(); print(cell.cp);\n'
  'scr.set_cursor(99,99); print(scr.cursor_x()); print(scr.cursor_y());\n'
  'let scrbad=term_screen_new(0,3); print(scrbad.is_err());\n'
  'let scrbig=term_screen_new(100000,100000); print(scrbig.is_err());\n'
  'print(termi_size_valid(80,24)); print(termi_size_valid(-1,24)); '
  'print(termi_size_valid(100000,100000));\n'
  'let cat=ure_category(65); ps(cat.clone()); let cat2=ure_category(8364); ps(cat2.clone()); let '
  'cat3=ure_category(128512); ps(cat3.clone());\n'
  'let scr_name=ure_script(1576); ps(scr_name.clone()); let scr2=ure_script(65); '
  'ps(scr2.clone());\n'
  'print(ure_simple_fold(75)); print(ure_simple_fold(8490));\n'
  'print(ure_is_digit_cp(1633)); print(ure_is_word_cp(95)); print(ure_is_space_cp(160)); '
  'print(ure_is_scalar(55296)); print(ure_is_scalar(1114111));\n'
  'print(ure_unicode_version());\n'
  'let re_r=ure_compile("^(\\\\w+)@(\\\\w+)\\\\.(\\\\w+)$"); let re=re_r.take();\n'
  'let m_r=re.search(String.from("user@example.com")); print(m_r.is_some()); let mm=m_r.take(); '
  'print(mm.start); print(mm.end);\n'
  'let rebad=ure_compile("(["); print(rebad.is_err());\n'
  'let re2_r=ure_compile("\\\\p{Lu}+"); let re2=re2_r.take(); let '
  'm2=re2.is_match(String.from("abcDEF")); print(m2);\n'
  'print(g_is_ident_start(95)); print(g_is_ident_start(57)); print(g_is_ident_char(57));\n'
  'print(g_parse_int("-42")); print(g_parse_int("42x")); print(g_unquote("\\"hi\\""));\n'
  'print(g_rpc_method_name("GetUser")); print(g_rpc_method_name("get_user")); '
  'print(g_rpc_method_name(""));\n'
  'print(peg_max_input()>0); print(peg_max_depth()>0); print(peg_hex_digit(10)); '
  'print(peg_hex_digit(16));\n'
  'let esc2=peg_escape_text(String.from("a\\nb\\"c")); ps(esc2.clone());\n'
  'let fh=fuzz_hex_encode(String.from("Nox")); ps(fh.clone()); let '
  'fhd=fuzz_hex_decode(fh.clone()); let fhdb=fhd.take(); ps(fhdb.clone());\n'
  'let fhbad=fuzz_hex_decode(String.from("zz")); print(fhbad.is_err()); let '
  'fhodd=fuzz_hex_decode(String.from("abc")); print(fhodd.is_err());\n'
  'print(fuzz_hash(String.from("abc"))==fuzz_hash(String.from("abc"))); '
  'print(fuzz_hash(String.from("abc"))!=fuzz_hash(String.from("abd")));\n'
  'let hn=fuzz_hash_name(String.from("abc")); ps(hn.clone());\n'
  'let bf=bench_format_fixed(3.14159,2); ps(bf.clone()); let bn=bench_format_ns(1500.0); '
  'ps(bn.clone()); let bn2=bench_format_ns(2500000.0); ps(bn2.clone());\n'
  'print(bench_round_up(1)); print(bench_round_up(100)); print(bench_round_up(101)); '
  'print(bench_round_up(0));\n'
  'print(testing_PASS()); print(testing_status_word(testing_FAIL()));\n'
  'let st=testing_seconds_text(1500); ps(st.clone()); let ind=testing_indent(2); '
  'print(ind.length());\n'
  'print(testing_glob_match("Test*", "TestFoo")); print(testing_glob_match("Test?", "TestFoo")); '
  'print(testing_filter_matches("A|B","B"));\n'
  'print(len(uni_table_lower_single())>0); print(len(uni_bidi_class_blob())>0); '
  'print(len(uni_table_collate_runs())>0);\n'
  'print(vti_dec_special(113)); print(vti_dec_special(65)); '
  'print(bench_round_up(9000000000000000000)); \n',
  ['2',
   '2',
   '11',
   '11',
   '1',
   '120',
   '1',
   '4',
   'hello',
   '0',
   '1',
   '2',
   '1',
   '1',
   '10',
   '3',
   '5',
   '101',
   '9',
   '2',
   'true',
   'true',
   'true',
   'false',
   'false',
   'Lu',
   'Sc',
   'So',
   'Arabic',
   'Latin',
   '107',
   '107',
   'true',
   'true',
   'true',
   'false',
   'true',
   '15.0.0',
   'true',
   '0',
   '16',
   'true',
   'true',
   'true',
   'false',
   'true',
   '-42',
   '0',
   'hi',
   'getUser',
   'get_user',
   '',
   'true',
   'true',
   '97',
   '103',
   'a\\nb\\"c',
   '4e6f78',
   'Nox',
   'true',
   'true',
   'true',
   'true',
   '1a47e90b',
   '3.14',
   '1500',
   '2500000',
   '1',
   '100',
   '200',
   '1',
   '0',
   'FAIL',
   '1.50s',
   '8',
   'true',
   'false',
   'false',
   'true',
   'true',
   'true',
   '9472',
   '65',
   '9000000000000000000',
   '']),
 ('priority_crypto_compress_fs_json_sync_coimport',
  'import "std/nx/hashlib.nx";\n'
  'import "std/nx/hmac.nx";\n'
  'import "std/nx/aes.nx";\n'
  'import "std/compress.nx";\n'
  'import "std/atomic_write.nx";\n'
  'import "std/stream.nx";\n'
  'import "std/bit.nx";\n'
  'import "std/fixed_array.nx";\n'
  'import "std/encoding_json.nx";\n'
  'import "std/sync.nx";\n'
  'import "std/barrier.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'function unhex(text:string):String { let r=hex_decode(text); return r.take(); }\n'
  'let sha=hashlib_sha256_hex(String.from("abc")); ps(sha.clone());\n'
  'let sha512=hashlib_sha512_hex(String.from("abc")); ps(sha512.clone());\n'
  'let md5=hashlib_md5_hex(String.from("abc")); ps(md5.clone());\n'
  'let hm=hmac_hexdigest(String.from("key"),String.from("The quick brown fox jumps over the lazy '
  'dog"),"sha256"); let hmv=hm.take(); ps(hmv.clone());\n'
  'let hmbad=hmac_hexdigest(String.from("key"),String.from("msg"),"sha999"); '
  'print(hmbad.is_err());\n'
  'let pb=hashlib_pbkdf2_hmac_sha256(String.from("password"),String.from("salt"),4096,32); let '
  'pbv=pb.take(); ps(hex_encode(pbv.clone()));\n'
  'let pbbad=hashlib_pbkdf2_hmac_sha256(String.from("p"),String.from("s"),0,32); '
  'print(pbbad.is_err());\n'
  'let aes_key=unhex("000102030405060708090a0b0c0d0e0f");\n'
  'let aes_pt=unhex("00112233445566778899aabbccddeeff");\n'
  'let ct_r=aes_encrypt_block(aes_key.clone(),aes_pt.clone()); let ct=ct_r.take(); '
  'ps(hex_encode(ct.clone()));\n'
  'let back_r=aes_decrypt_block(aes_key.clone(),ct.clone()); let back=back_r.take(); '
  'ps(hex_encode(back.clone()));\n'
  'let badkey=aes_encrypt_block(String.from("short"),aes_pt.clone()); print(badkey.is_err());\n'
  'let zero16=String(); for i in range(0,16){zero16.append_byte(0);}\n'
  'let zero12=String(); for i in range(0,12){zero12.append_byte(0);}\n'
  'let gcm_r=aes_gcm_encrypt(zero16.clone(),zero12.clone(),String.from(""),String.from("")); let '
  'gcm=gcm_r.take(); ps(hex_encode(gcm.clone()));\n'
  'let gcm_bad=aes_gcm_decrypt(zero16.clone(),zero12.clone(),gcm.clone(),String.from("aad")); '
  'print(gcm_bad.is_err());\n'
  'let data=String.from("hello hello hello hello hello hello");\n'
  'let comp_r=compress_compress("zlib",data.clone(),-1); let comp=comp_r.take(); '
  'ps(hex_encode(comp.clone()));\n'
  'let decomp_r=compress_decompress("zlib",comp.clone(),1048576); let decomp=decomp_r.take(); '
  'ps(decomp.clone());\n'
  'let compbad=compress_compress("nope",data.clone(),-1); print(compbad.is_err());\n'
  'let bomb=compress_decompress("zlib",comp.clone(),4); print(bomb.is_err());\n'
  'let lz=lz4_frame_compress(data.clone()); let lzd_r=lz4_frame_decompress(lz.clone(),1048576); '
  'let lzd=lzd_r.take(); ps(lzd.clone());\n'
  'let lzbad=lz4_frame_decompress(String.from("not lz4 frame data...."),1048576); '
  'print(lzbad.is_err());\n'
  'print(bitfield_set(0,4,8,200));\n'
  'let bs=bitfield_set_checked(0,8,8,205); print(bs.unwrap());\n'
  'let bsb=bitfield_set_checked(0,0,4,16); print(bsb.is_err());\n'
  'let aw=atomic_write_text("item28d-atomic.txt","payload",420); print(aw.is_ok());\n'
  'let reader_r=stream_open_reader("item28d-atomic.txt"); print(reader_r.is_ok());\n'
  'let awbad=atomic_write_text("/nonexistent-dir-xyz/f.txt","x",420); print(awbad.is_err());\n'
  'let j=json_loads("{\\"a\\":[1,2.5,true,null,\\"x\\"]}"); print(j.is_ok());\n'
  'let jbad=json_loads("{\\"a\\":}"); print(jbad.is_err());\n'
  'let jdup=json_loads("{\\"a\\":1,\\"a\\":2}"); print(jdup.is_ok());\n'
  'let jbig=json_loads("123456789012345678901234567890"); print(jbig.is_ok());\n'
  'let deep=String(); for i in range(0,600){deep.append("[");} for i in '
  'range(0,600){deep.append("]");}\n'
  'let jdeep=json_loads_owned(deep.clone()); print(jdeep.is_err());\n'
  'let counter=atomic_long_new(41); print(counter.load()); print(counter.fetch_add(1)); '
  'print(counter.load());\n'
  'let sem_r=Semaphore.try_new(1); let sem=sem_r.take(); print(sem.permits());\n'
  'let bar_r=Barrier.try_new(0); print(bar_r.is_err());\n',
  ['ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
   'ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f',
   '900150983cd24fb0d6963f7d28e17f72',
   'f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8',
   'true',
   'c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a',
   'true',
   '69c4e0d86a7b0430d8cdb78070b4c55a',
   '00112233445566778899aabbccddeeff',
   'true',
   '58e2fccefa7e3061367f1d57a4e7455a',
   'true',
   '789ccb48cdc9c957c8c0470200eb550d19',
   'hello hello hello hello hello hello',
   'true',
   'true',
   'hello hello hello hello hello hello',
   'true',
   '3200',
   '52480',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   '41',
   '41',
   '42',
   '1',
   'true',
   '']),
 ('web_jobs_http_depth_pprof',
  'import "std/web/jobs.nx";\n'
  'import "std/web/http_depth.nx";\n'
  'import "std/web/pprof.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'let q_r=web_jobs_open("item28d-jobs.db",false); print(q_r.is_ok()); let q=q_r.take();\n'
  'let e1=q.enqueue(String.from("job-one")); print(e1.unwrap());\n'
  'let e2=q.enqueue(String.from("job-two")); print(e2.unwrap());\n'
  'let queued=q.count_status("queued"); print(queued.unwrap());\n'
  'let claimed_r=q.claim_batch(1,1000); let claimed=claimed_r.take(); print(claimed.length());\n'
  'let job=claimed.remove(0); print(job.id); ps(job.payload.clone()); ps(job.status.clone());\n'
  'let done=q.complete(job.id,String.from("result-one")); print(done.is_ok());\n'
  'let done_again=q.complete(job.id,String.from("again")); print(done_again.is_err());\n'
  'let got_r=q.get(job.id); let got_o=got_r.take(); let got=got_o.take(); ps(got.status.clone()); '
  'ps(got.result.clone());\n'
  'let missing_r=q.get(9999); let missing=missing_r.take(); print(missing.is_none());\n'
  'let reclaimed=q.reclaim_expired(100000,1000); print(reclaimed.unwrap());\n'
  'let cfg=q.config_value("wal_autocheckpoint"); print(cfg.unwrap());\n'
  'let cfgbad=q.config_value("evil_pragma"); print(cfgbad.is_err());\n'
  'let cp=q.checkpoint(); print(cp.is_ok());\n'
  'q.close();\n'
  'let after=q.enqueue(String.from("late")); print(after.is_err());\n'
  'let badopen=web_jobs_open("/nonexistent-dir-xyz/jobs.db",false); print(badopen.is_err());\n'
  'let dummy=https_dummy_socket(); print(dummy.fileno());\n'
  'let ctxbad=https_client_context("/nonexistent-ca-xyz.pem"); print(ctxbad.is_err());\n'
  'let ctx_r=https_client_context(""); print(ctx_r.is_ok());\n',
  ['true',
   '1',
   '2',
   '2',
   '1',
   '1',
   'job-one',
   'running',
   'true',
   'true',
   'done',
   'result-one',
   'true',
   '0',
   '0',
   'true',
   'true',
   'true',
   'true',
   '-1',
   'true',
   'true',
   ''])]
