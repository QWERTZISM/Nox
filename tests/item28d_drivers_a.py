# SPDX-License-Identifier: MIT
"""Behavioural driver table a for item28d_library_audit (split for the 1,200-line structure cap; data only)."""
DRIVERS_A = [('encoding_ascii_endian_generic_text',
  'import "std/ansi_utf8.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'import "std/endian.nx";\n'
  'import "std/generic.nx";\n'
  'import "std/strings.nx";\n'
  'import "std/text.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'print(ansi_cp_valid(65)); print(ansi_cp_valid(55296)); print(ansi_cp_valid(1114112)); '
  'print(ansi_cp_valid(-1));\n'
  'ps(ansi_encode_cp(8364)); ps(ansi_encode_cp(128512)); let badcp=ansi_encode_cp(55296); '
  'print(badcp.length());\n'
  'let raw=String.from("Nox"); raw.append_byte(0); raw.append_byte(255); '
  'ps(hex_encode(raw.clone())); ps(hex_dump(raw.clone())); '
  'ps(hex_encode_upper(String.from("ab")));\n'
  'let hd=hex_decode("4e6f78"); ps(hd.take()); let hb=hex_decode("zz"); print(hb.is_err()); let '
  'ho=hex_decode("abc"); print(ho.is_err());\n'
  'ps(base32_encode(String.from("foobar"),false,true)); '
  'ps(base32_encode(String.from("foobar"),true,true));\n'
  'let b32=base32_decode("MZXW6YTBOI======",false,true); ps(b32.take());\n'
  'let b32b=base32_decode("MZXW6YTBOI",false,true); print(b32b.is_err());\n'
  'ps(ascii85_encode(String.from("Man sure"))); let a85=ascii85_decode("9jqo^F*2M7"); '
  'ps(a85.take());\n'
  'let a85b=ascii85_decode("zzzzz"); print(a85b.is_err());\n'
  'let qraw=String.from("a=b c"); qraw.append_byte(195); qraw.append_byte(169); '
  'ps(qp_encode(qraw.clone())); let qp=qp_decode("a=3Db=20c"); ps(qp.take()); let '
  'qpb=qp_decode("a=zz"); print(qpb.is_err());\n'
  'let enc=base64_url_encoding(); let eraw=String(); eraw.append_byte(251); eraw.append_byte(255); '
  'ps(enc.encode(eraw.clone())); print(enc.encoded_len(2)); let dec=enc.decode("-_8="); let '
  'decb=dec.take(); ps(hex_encode(decb.clone()));\n'
  'print(read_be16(0x12,0x34)); print(read_le16(0x12,0x34)); print(read_be32(1,2,3,4)); '
  'print(read_le32(1,2,3,4)); print(swap32(0x01020304));\n'
  'print(larger<long long>(3,7)); print(smaller<double>(2.5,1.5)); print(bounded<long '
  'long>(99,0,10)); print(bounded<long long>(-5,0,10));\n'
  'print(ends_with("hello","llo")); print(ends_with("hi","hello")); '
  'print(find_text("hello","ll")); print(find_text("hello","z")); print(trim_ascii("  hi\\t"));\n'
  'print(starts_with("hello","he")); print(starts_with("hi","hello")); '
  'print(contains_byte("abc",98)); print(contains_byte("abc",122));\n'
  'let ov=ascii85_decode("uu"); print(ov.is_err()); let ov2=ascii85_decode("uuuuu"); '
  'print(ov2.is_err()); let mx=ascii85_decode("s8W-!"); let mxb=mx.take(); '
  'ps(hex_encode(mxb.clone()));\n',
  ['true',
   'false',
   'false',
   'false',
   '€',
   '😀',
   '3',
   '4e6f7800ff',
   '00000000  4e 6f 78 00 ff                                    |Nox..|',
   '',
   '6162',
   'Nox',
   'true',
   'true',
   'MZXW6YTBOI======',
   'CPNMUOJ1E8======',
   'foobar',
   'true',
   '9jqo^F*2M7',
   'Man sure',
   'false',
   'a=3Db c=C3=A9',
   'a=b c',
   'true',
   '-_8=',
   '4',
   'fbff',
   '4660',
   '13330',
   '16909060',
   '67305985',
   '67305985',
   '7',
   '1.5',
   '10',
   '0',
   'true',
   'false',
   '2',
   '-1',
   'hi',
   'true',
   'false',
   'true',
   'false',
   'true',
   'true',
   'ffffffff',
   '']),
 ('gob_multipart_xml_csv',
  'import "std/encoding_gob_decode.nx";\n'
  'import "std/encoding_multipart.nx";\n'
  'import "std/encoding_text.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'let bs=binary_size(">I"); print(bs.unwrap()); let bsb=binary_size(">Z"); print(bsb.is_err());\n'
  'let uv=binary_put_uvarint(300); ps(hex_encode(uv.clone()));\n'
  'let uv2=binary_put_uvarint(18446744073709551615); ps(hex_encode(uv2.clone()));\n'
  'let rd=binary_get_uvarint(uv.clone(),0); let rv=rd.take(); print(rv.uint_value); '
  'print(rv.next_pos);\n'
  'let rdb=binary_get_uvarint(String.from(""),0); print(rdb.is_err());\n'
  'let sv=binary_put_varint(-150); ps(hex_encode(sv.clone())); let '
  'srd=binary_get_varint(sv.clone(),0); let srv=srd.take(); print(srv.int_value);\n'
  'let bo=binary_big_endian(); let enc1=bo.put_u32(16909060); ps(hex_encode(enc1.clone())); let '
  'dec1=bo.get_u32(enc1.clone(),0); print(dec1.unwrap());\n'
  'let lo=binary_little_endian(); let enc2=lo.put_u32(16909060); ps(hex_encode(enc2.clone()));\n'
  'let person=gob_struct("Person"); person.field("Name",gob_string("ada")); '
  'person.field("Age",gob_int(-36)); person.field("Score",gob_float(1.5)); '
  'person.field("Ok",gob_bool(true));\n'
  'let ge=gob_encode(person.clone()); let gd=ge.take(); print(gd.length()); '
  'ps(hex_encode(gd.clone()));\n'
  'let gdec=gob_decode(gd.clone()); let gv=gdec.take(); let gn=gv.get("Name"); let gnv=gn.take(); '
  'ps(gnv.as_string()); let ga=gv.get("Age"); let gav=ga.take(); print(gav.int_value);\n'
  'let trunc=gd.substring(0,gd.length()-1); let gt=gob_decode(trunc.clone()); print(gt.is_err());\n'
  'let garb=gob_decode(String.from("not gob at all..... ")); print(garb.is_err());\n'
  'let sl=gob_slice(); sl.append(gob_int(1)); sl.append(gob_int(300)); let '
  'sle=gob_encode(sl.clone()); let sld=sle.take(); let sdec=gob_decode(sld.clone()); let '
  'svv=sdec.take(); print(svv.length()); let itemo=svv.at(1); let item=itemo.take(); '
  'print(item.int_value);\n'
  'print(multipart_valid_boundary("abc-123")); print(multipart_valid_boundary("")); '
  'print(multipart_valid_boundary("bad boundary!"));\n'
  'let mw=MultipartWriter("BOUNDARY"); let fw=mw.write_field("name","ada"); print(fw.unwrap()); '
  'let ffile=mw.create_form_file("f","a.txt","text/plain",String.from("hello")); '
  'print(ffile.unwrap()); mw.close(); let body=mw.take_output(); ps(body.clone());\n'
  'let mr=MultipartReader("BOUNDARY"); mr.feed(body.clone()); mr.finish();\n'
  'let p1=mr.read_part(); let p1o=p1.take(); let part1=p1o.take(); ps(part1.form_name()); '
  'ps(part1.body_clone());\n'
  'let p2=mr.read_part(); let p2o=p2.take(); let part2=p2o.take(); ps(part2.file_name()); '
  'ps(part2.body_clone());\n'
  'let p3=mr.read_part(); let p3o=p3.take(); print(p3o.is_none());\n'
  'ps(multipart_parse_boundary("multipart/form-data; boundary=XYZ")); '
  'ps(multipart_parse_boundary("text/plain"));\n'
  'let badmr=MultipartReader("B"); '
  'badmr.feed(String.from("--B\\r\\nNoColonHeader\\r\\n\\r\\nx\\r\\n--B--\\r\\n")); '
  'badmr.finish(); let bp=badmr.read_part(); print(bp.is_err()); print(bp.unwrap_err());\n'
  'ps(xml_escape_go_text(String.from("<a> & \\"q\\""))); ps(xml_escape_go_attr(String.from("<a> & '
  '\\"q\\"")));\n'
  'let doc=xml_unmarshal("<person name=\\"ada\\"><age>36</age></person>"); let elem=doc.take(); '
  'ps(xml_marshal(elem.clone()));\n'
  'let xbad=xml_unmarshal("<person><age></person>"); print(xbad.is_err());\n'
  'let xent=xml_unmarshal("<a>&amp;&lt;&#65;&#x42;</a>"); let xe=xent.take(); '
  'ps(xml_marshal(xe.clone()));\n'
  'let csvw=CsvWriter(); let row=Vector<String>(); row.push(String.from("a,b")); '
  'row.push(String.from("q\\"q")); csvw.write(move row); ps(csvw.flush());\n',
  ['4',
   'true',
   'ac02',
   'ffffffffffffffffff01',
   '300',
   '2',
   'true',
   'ab02',
   '-150',
   '01020304',
   '16909060',
   '04030201',
   '71',
   '357f03010106506572736f6e01ff8000010401044e616d65010c000103416765010400010553636f726501080001024f6b010200000010ff800103616461014701fef83f010100',
   'ada',
   '-36',
   'true',
   'true',
   '2',
   '300',
   'true',
   'false',
   'false',
   '3',
   '5',
   '--BOUNDARY',
   'Content-Disposition: form-data; name="name"',
   '',
   'ada',
   '--BOUNDARY',
   'Content-Disposition: form-data; name="f"; filename="a.txt"',
   'Content-Type: text/plain',
   '',
   'hello',
   '--BOUNDARY--',
   '',
   'name',
   'ada',
   'a.txt',
   'hello',
   'true',
   'XYZ',
   '',
   'true',
   '3503',
   '&lt;a&gt; &amp; &#34;q&#34;',
   '&lt;a&gt; &amp; &#34;q&#34;',
   '<person name="ada"><age>36</age></person>',
   'true',
   '<a>&amp;&lt;AB</a>',
   '"a,b","q""q"',
   '',
   '']),
 ('nx_internal_crypto_rng_http_struct',
  'import "std/nx/aes_core.nx";\n'
  'import "std/nx/common2.nx";\n'
  'import "std/nx/crypto_rng.nx";\n'
  'import "std/nx/http_common.nx";\n'
  'import "std/nx/seam.nx";\n'
  'import "std/nx/struct.nx";\n'
  'import "std/encoding_ascii.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'print(pyi3a_sbox_byte(0)); print(pyi3a_sbox_byte(1)); print(pyi3a_sbox_byte(83)); '
  'print(pyi3a_sbox_byte(255));\n'
  'print(pyi3a_gf_mul(87,131)); print(pyi3a_gf_inv(83)); print(pyi3a_xtime(128)); '
  'print(pyi3a_rotl8(129,1));\n'
  'let key=String(); for i in range(0,16){key.append_byte((unsigned char)i);}\n'
  'let sched=pyi3a_schedule(key.clone()); let sc=sched.take(); print(sc.nr);\n'
  'let badkey=pyi3a_schedule(String.from("short")); print(badkey.is_err());\n'
  'let ctr=String(); for i in range(0,15){ctr.append_byte(0);} ctr.append_byte(255);\n'
  'let ctr2=pyi3a_inc_counter(ctr.clone(),false); ps(hex_encode(ctr2.clone()));\n'
  'let ctr3=pyi3a_inc_counter(ctr.clone(),true); ps(hex_encode(ctr3.clone()));\n'
  'print(pyi3a_ct_equal(String.from("abc"),String.from("abc"))); '
  'print(pyi3a_ct_equal(String.from("abc"),String.from("abd"))); '
  'print(pyi3a_ct_equal(String.from("abc"),String.from("abcd")));\n'
  'print(pyi2_crc32(String.from("123456789"))); print(pyi2_adler32(String.from("Wikipedia")));\n'
  'let pi=pyi2_parse_int("-42"); print(pi.unwrap()); let pib=pyi2_parse_int("42x"); '
  'print(pib.is_err()); let pie=pyi2_parse_int(""); print(pie.is_err()); let '
  'pio=pyi2_parse_int("99999999999999999999999"); print(pio.is_err());\n'
  'print(pyi2_parse_uint("9223372036854775807")); print(pyi2_parse_uint("9223372036854775808")); '
  'print(pyi2_parse_uint("99999999999999999999999")); print(pyi2_parse_uint("-1"));\n'
  'let parts=pyi2_split("a,,b",44); print(parts.length()); print(parts.at(1));\n'
  'let lines=pyi2_lines("a\\r\\nb\\nc"); print(lines.length()); print(lines.at(0)); '
  'print(lines.at(2));\n'
  'print(pyi2_get_u32be(String.from("abcd"),0)); print(pyi2_get_u16le(String.from("ab"),0));\n'
  'let u32b=pyi2_u32be_bytes(16909060); ps(hex_encode(u32b.clone())); print(pyi2_strerror(2)); '
  'print(pyi2_strerror(99999));\n'
  'let rnd=crypto_random_bytes(32); let rndb=rnd.take(); print(rndb.length());\n'
  'let rnd0=crypto_random_bytes(0); let rnd0b=rnd0.take(); print(rnd0b.length());\n'
  'let rndn=crypto_random_bytes(-1); print(rndn.is_err()); print(rndn.unwrap_err());\n'
  'let rndbig=crypto_random_bytes(1048577); print(rndbig.is_err());\n'
  'print(pyi2_http_reason(200)); print(pyi2_http_reason(404)); print(pyi2_http_reason(599)); '
  'print(pyi2_http_reason(99));\n'
  'ps(pyi2_http_date(0)); ps(pyi2_http_date(784111777)); ps(pyi2_http_date(-1));\n'
  'let hdrs=PyHeaders(); hdrs.add("Transfer-Encoding","chunked"); '
  'hdrs.add("Connection","keep-alive");\n'
  'print(pyi2_http_is_chunked(hdrs.clone())); '
  'print(pyi2_http_keep_alive("HTTP/1.1",hdrs.clone())); '
  'print(pyi2_http_keep_alive("HTTP/1.0",hdrs.clone()));\n'
  'let hdrs2=PyHeaders(); hdrs2.add("Connection","close"); '
  'print(pyi2_http_keep_alive("HTTP/1.1",hdrs2.clone()));\n'
  'pyi2_stage_text("staged"); ps(pyi2_out_string()); ps(pyi2_err_string());\n'
  'let scs=struct_calcsize(">Ih"); print(scs.unwrap()); let scb=struct_calcsize(">Z"); '
  'print(scb.is_err());\n'
  'let vals=Vector<PyStructValue>(); vals.push(struct_int(-2)); vals.push(struct_double(1.5));\n'
  'let packed=struct_pack(">id",move vals); let pb=packed.take(); ps(hex_encode(pb.clone()));\n'
  'let unp=struct_unpack(">id",pb.clone()); let ul=unp.take(); let u0=ul.remove(0); '
  'print(u0.int_value); let u1=ul.remove(0); print(u1.double_value);\n'
  'let unpb=struct_unpack(">id",String.from("short")); print(unpb.is_err());\n',
  ['99',
   '124',
   '237',
   '22',
   '193',
   '202',
   '27',
   '3',
   '10',
   'true',
   '00000000000000000000000000000100',
   '00000000000000000000000000000100',
   'true',
   'false',
   'false',
   '3421780262',
   '300286872',
   '-42',
   'true',
   'true',
   'true',
   '9223372036854775807',
   '-1',
   '-1',
   '-1',
   '3',
   '',
   '3',
   'a',
   'c',
   '1633837924',
   '25185',
   '01020304',
   'No such file or directory',
   'Unknown error',
   '32',
   '0',
   'true',
   '1',
   'true',
   'OK',
   'Not Found',
   '',
   '',
   'Thu, 01 Jan 1970 00:00:00 GMT',
   'Sun, 06 Nov 1994 08:49:37 GMT',
   'Wed, 31 Dec 1969 23:59:59 GMT',
   'true',
   'true',
   'true',
   'false',
   '',
   '',
   '6',
   'true',
   'fffffffe3ff8000000000000',
   '-2',
   '1.5',
   'true',
   '']),
 ('observability_coverage_health_metrics_slog_trace',
  'import "std/coverage.nx";\n'
  'import "std/health.nx";\n'
  'import "std/metrics.nx";\n'
  'import "std/slog.nx";\n'
  'import "std/trace_otlp.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'ps(cover_percent_text(3,4)); ps(cover_percent_text(0,0)); ps(cover_percent_text(5,4)); '
  'ps(cover_percent_text(-1,4));\n'
  'cover_register_line("a.nx",10); cover_register_line("a.nx",11); '
  'cover_register_branch("a.nx",10,"then");\n'
  'cover_line("a.nx",10); cover_branch("a.nx",10,"then"); cover_line("a.nx",99);\n'
  'print(cover_covered_points()); ps(cover_report()); ps(cover_profile_text());\n'
  'let covbad=cover_write_profile("/nonexistent-dir-xyz/cov.out"); print(covbad.is_err());\n'
  'cover_reset(); print(cover_covered_points());\n'
  'print(health_status_name(health_UP())); print(health_status_name(health_DOWN())); '
  'print(health_status_name(999));\n'
  'health_default_register("db",health_READY(),true);\n'
  'let hs=health_default_set_status("db",health_DOWN(),"conn refused"); print(hs.is_ok());\n'
  'let hbad=health_default_set_status("nope",health_UP(),""); print(hbad.is_err());\n'
  'health_default_set_ready(true); health_default_set_live(true); '
  'health_default_set_started(true);\n'
  'let rep=health_default_evaluate(health_READY()); print(rep.http_code); print(rep.status); '
  'ps(rep.body.clone());\n'
  'let hs2=health_default_set_status("db",health_UP(),"ok"); print(hs2.is_ok());\n'
  'let rep2=health_default_evaluate(health_READY()); print(rep2.http_code); print(rep2.status);\n'
  'health_shutdown_global();\n'
  'print(metrics_valid_metric_name("http_requests_total")); '
  'print(metrics_valid_metric_name("9bad")); print(metrics_valid_metric_name("bad-name")); '
  'print(metrics_valid_label_name("_x1")); print(metrics_valid_label_name(""));\n'
  'let mf=metrics_float_text(1.5); ps(mf.clone()); let mf0=metrics_float_text(0.0); '
  'ps(mf0.clone()); let me=metricsi_escape_label("a\\"b\\nc\\\\d"); ps(me.clone());\n'
  'let ln=Vector<string>(); ln.push("result");\n'
  'let reg=metrics_default_register_counter("orders_total","Orders.",ln.clone()); '
  'print(reg.is_ok());\n'
  'let regdup=metrics_default_register_counter("orders_total","Orders.",ln.clone()); '
  'print(regdup.is_err());\n'
  'let regbad=metrics_default_register_counter("9bad","x",ln.clone()); print(regbad.is_err());\n'
  'let inc=metrics_default_counter_inc("orders_total",metrics_labels1("result","ok")); '
  'print(inc.is_ok());\n'
  'let addneg=metrics_default_counter_add("orders_total",metrics_labels1("result","ok"),-5.0); '
  'print(addneg.is_err());\n'
  'let incunknown=metrics_default_counter_inc("nope_total",metrics_no_labels()); '
  'print(incunknown.is_err());\n'
  'let gln=Vector<string>();\n'
  'let greg=metrics_default_register_gauge("temp_c","Temp.",gln.clone()); print(greg.is_ok());\n'
  'let gset=metrics_default_gauge_set("temp_c",metrics_no_labels(),21.5); print(gset.is_ok());\n'
  'let '
  'hreg=metrics_default_register_histogram("lat_s","Lat.",gln.clone(),metrics_default_buckets()); '
  'print(hreg.is_ok());\n'
  'let hobs=metrics_default_histogram_observe("lat_s",metrics_no_labels(),0.03); '
  'print(hobs.is_ok());\n'
  'let rendered=metrics_default_render(); print(rendered.find("orders_total{result=\\"ok\\"} '
  '1")>=0); print(rendered.find("temp_c 21.5")>=0); print(rendered.find("lat_s_bucket")>=0);\n'
  'metrics_shutdown_global();\n'
  'let ln2=slog_level_name(slog_LEVEL_INFO()); ps(ln2.clone()); let pl=slog_parse_level("warn"); '
  'print(pl.unwrap()); let plb=slog_parse_level("shouty"); print(plb.is_err());\n'
  'ps(slog_json_string("a\\"b\\nc")); ps(slog_text_value("plain")); ps(slog_text_value("has '
  'space")); ps(slog_duration_text(1500000)); ps(slog_time_text(0));\n'
  'let handler=slog_memory_handler(true,slog_LEVEL_INFO());\n'
  'let logger=slog_new(handler.clone());\n'
  'let attrs=Vector<SlogAttr>(); attrs.push(slog_string("user","ali")); '
  'attrs.push(slog_int("n",3)); attrs.push(slog_bool("ok",true));\n'
  'logger.info_attrs("hello",move attrs);\n'
  'logger.debug("hidden");\n'
  'let out=logger.handler.output(); ps(out.clone()); print(out.find("\\"msg\\":\\"hello\\"")>=0); '
  'print(out.find("hidden")<0);\n'
  'slog_shutdown_global();\n'
  'let ctxr=trace_parse_traceparent("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01");\n'
  'let ctx=ctxr.take(); ps(trace_format_traceparent(ctx.clone())); print(ctx.sampled());\n'
  'let ctxbad=trace_parse_traceparent("00-00000000000000000000000000000000-00f067aa0ba902b7-01"); '
  'print(ctxbad.is_err());\n'
  'let ctxbad2=trace_parse_traceparent("garbage"); print(ctxbad2.is_err());\n'
  'print(trace_valid_tracestate("vendor=value")); print(trace_valid_tracestate("BAD KEY=value")); '
  'print(trace_valid_tracestate(""));\n'
  'let bagr=trace_parse_baggage("user=ali,region=eu%20west"); let bag=bagr.take(); let '
  'region=bag.get("region"); let regionv=region.take(); ps(regionv.clone());\n'
  'let carrier=trace_inject(ctx.clone(),bag.clone()); let extr=trace_extract(carrier.clone()); '
  'print(extr.is_ok());\n'
  'let provider=trace_new_provider("svc"); provider.set_id_seed(7);\n'
  'let tracer=provider.tracer("lib","1.0"); let span=tracer.start_kind("op",trace_KIND_SERVER());\n'
  'span.set_attribute(trace_string("k","v")); span.set_attribute(trace_int("n",42));\n'
  'let ended=span.end(); print(ended);\n'
  'let spans=provider.drain_spans(); print(spans.length());\n'
  'let otlp=otlp_encode_json(spans.clone()); print(otlp.find("\\"name\\":\\"op\\"")>=0); '
  'print(otlp.find("resourceSpans")>=0);\n'
  'print(otlpi_rejected_spans(String.from("{\\"partialSuccess\\":{\\"rejectedSpans\\":\\"3\\"}}")));\n'
  'print(otlpi_rejected_spans(String.from("{}")));\n'
  'trace_shutdown_global(); cover_shutdown_global();\n',
  ['75.0%',
   '100.0%',
   '100.0%',
   '0.0%',
   '3',
   'a.nx: lines 66.6% (2/3) branches 100.0% (1/1)',
   'total: lines 66.6% branches 100.0%',
   'uncovered a.nx:11',
   '',
   'mode: count',
   'a.nx:10.1,10.2 1 1',
   'a.nx:11.1,11.2 1 0',
   'a.nx:10.1,10.2 1 1 #branch:then',
   'a.nx:99.1,99.2 1 1',
   '',
   'true',
   '0',
   'up',
   'down',
   'unknown',
   'true',
   'true',
   '503',
   '1',
   'RE:.*"status":"down".*"detail":"conn refused".*',
   'true',
   '200',
   '0',
   'true',
   'false',
   'false',
   'true',
   'false',
   '1.5',
   '0',
   'a\\"b\\nc\\\\d',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'true',
   'INFO',
   '4',
   'true',
   '"a\\"b\\nc"',
   'plain',
   '"has space"',
   '1.5ms',
   '1970-01-01T00:00:00Z',
   'RE:\\{"time":".*","level":"INFO","msg":"hello","user":"ali","n":3,"ok":true\\}',
   '',
   'true',
   'true',
   '00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01',
   'true',
   'true',
   'true',
   'true',
   'false',
   'true',
   'eu west',
   'true',
   'true',
   '1',
   'true',
   'true',
   '3',
   '0',
   '']),
 ('sql_types_conn_migrate_sqlite',
  'import "std/sql.nx";\n'
  'function ps(s:String):void{print(s.to_string());}\n'
  'print(sqli_count_placeholders("SELECT * FROM t WHERE a=? AND b=\'?\' AND c=?"));\n'
  'print(sqli_count_placeholders("SELECT \'it\'\'s ?\' , ?"));\n'
  'ps(sqli_translate_pg("SELECT * FROM t WHERE a=? AND b=\'?\'"));\n'
  'let hx=sqli_hex_encode(String.from("Nox")); ps(hx.clone()); let hd=sqli_hex_decode(hx.clone()); '
  'ps(hd.clone());\n'
  'let hbad=sqli_hex_decode(String.from("zz")); print(hbad.length());\n'
  'let tn=sqli_pg_type_name(23); ps(tn.clone()); let tn2=sqli_pg_type_name(99999); '
  'ps(tn2.clone());\n'
  'print(sqli_pg_type_name_str(25)); print(sqli_my_type_name_str(3));\n'
  'let v1=sqli_text_to_value(String.from("42"),23); print(v1.kind); print(v1.int_value);\n'
  'let v2=sqli_text_to_value(String.from("t"),16); print(v2.kind); print(v2.bool_value);\n'
  'let v3=sqli_my_to_value(String.from("3.5"),4); print(v3.kind); print(v3.double_value);\n'
  'print(sqli_valid_ident("users_1")); print(sqli_valid_ident("1users")); '
  'print(sqli_valid_ident("users;DROP")); print(sqli_valid_ident(""));\n'
  'let drivers=sql_drivers(); print(drivers.length()); print(drivers.at(0));\n'
  'let n1=sql_null(); print(n1.is_null()); let tn3=n1.type_name(); ps(tn3.clone());\n'
  'let iv=sql_int(-7); let iscan=iv.as_int(); print(iscan.unwrap()); let tscan=iv.as_text(); '
  'print(tscan.is_err());\n'
  'let tv=sql_text("42"); let tiscan=tv.as_int(); print(tiscan.is_err());\n'
  'let migs=Vector<SqlMigration>(); migs.push(SqlMigration(1,"a","CREATE TABLE x(i INT)","DROP '
  'TABLE x")); migs.push(SqlMigration(2,"b","ALTER TABLE x ADD c INT",""));\n'
  'print(sqli_migrations_valid(move migs));\n'
  'let migdup=Vector<SqlMigration>(); migdup.push(SqlMigration(1,"a","x","")); '
  'migdup.push(SqlMigration(1,"b","y",""));\n'
  'print(sqli_migrations_valid(move migdup));\n'
  'let migempty=Vector<SqlMigration>(); print(sqli_migrations_valid(move migempty));\n'
  'let mig0=Vector<SqlMigration>(); mig0.push(SqlMigration(0,"a","x","")); '
  'print(sqli_migrations_valid(move mig0));\n'
  'let db_r=sql_open("sqlite",":memory:"); let db=db_r.take();\n'
  'let made=db.exec("CREATE TABLE t(id INTEGER PRIMARY KEY, name TEXT)",sql_args()); '
  'print(made.is_ok());\n'
  'let args=sql_args(); args.push(sql_text("ada\' OR 1=1 --")); let ins=db.exec("INSERT INTO '
  't(name) VALUES(?)",move args); print(ins.is_ok());\n'
  'let rows_r=db.query("SELECT name FROM t",sql_args()); let rows=rows_r.take(); '
  'print(rows.row_count());\n'
  'let badsql=db.exec("INSERT INTO nope VALUES(1)",sql_args()); print(badsql.is_err());\n'
  'let badport=sql_parse_dsn("postgres","postgres://u@127.0.0.1:99999999999999999999/db"); '
  'print(badport.is_err());\n'
  'let badport2=sql_parse_dsn("postgres","postgres://u@127.0.0.1:70000/db"); '
  'print(badport2.is_err());\n'
  'db.close();\n'
  'let v6=sql_parse_dsn("postgres","postgres://u@[::1]:5432/db"); print(v6.is_ok()); let '
  'v6c=v6.take(); ps(v6c.host.clone()); print(v6c.port);\n'
  'let negto=sql_parse_dsn("postgres","postgres://u@127.0.0.1/db?connect_timeout_ms=-5"); let '
  'negc=negto.take(); print(negc.connect_timeout_ms);\n',
  ['2',
   '1',
   "SELECT * FROM t WHERE a=$1 AND b='?'",
   '4e6f78',
   'Nox',
   '2',
   'int4',
   'text',
   'text',
   'LONG',
   '1',
   '42',
   '3',
   'true',
   '2',
   '3.5',
   'true',
   'false',
   'false',
   'false',
   '3',
   'postgres',
   'true',
   'null',
   '-7',
   'false',
   'false',
   'true',
   'false',
   'true',
   'false',
   'true',
   'true',
   '1',
   'true',
   'true',
   'true',
   'true',
   '::1',
   '5432',
   '10000',
   ''])]
