# SPDX-License-Identifier: MIT
"""Nox unit-program fixtures for tests/item13d_proto.py.
Kept separate to stay under the 1200-line cap. Each
program prints key=value lines; the suite compares
them against a Python spec oracle."""

PROTO_UNIT = r'''
import "std/proto_wkt.nx";
function show_hex(name:string,data:String):void {
    let hex=pb_hex(data.clone());
    print(name,hex.to_string());
}
function show_result(name:string,
        result:Result<String,int>):void {
    if result.is_err() {
        print(name,"err",result.unwrap_err());
        return;
    }
    let data=result.take();
    let hex=pb_hex(data.clone());
    print(name,hex.to_string());
}
function is_ok_ll(result:Result<long long,int>):bool {
    return result.is_ok();
}
function is_err_ll(result:Result<long long,int>):bool {
    return result.is_err();
}
function unwrap_ll(result:Result<long long,int>)
        :long long {
    return result.unwrap();
}
function show_validate(name:string,data:String,
        strict:bool,max_fields:long long):void {
    let result=pd_validate(data.clone(),strict,
                           max_fields);
    if result.is_err() {
        print(name,"err",result.unwrap_err());
        return;
    }
    print(name,"ok",result.unwrap());
}
// varint edges
let values=Vector<unsigned long long>();
values.push(0);values.push(1);values.push(127);
values.push(128);values.push(300);values.push(16383);
values.push(16384);values.push(4294967295);
values.push(9223372036854775807);
values.push(18446744073709551615);
for i in range(0,values.length()) {
    let name=String.from("varint");
    name.append_i64(i);
    show_hex(name.to_string(),
             pb_encode_varint(values.at(i)));
    let len_name=String.from("varintlen");
    len_name.append_i64(i);
    print(len_name.to_string(),
          pd_varint_len(values.at(i)));
}
let noncanon=pd_decode_varint(pb_from_hex("8000"),0,true);
print("varint_noncanon_strict",noncanon.is_err(),
      noncanon.unwrap_err());
let noncanon2=pd_decode_varint(pb_from_hex("8000"),0,
                               false);
let noncanon2_value=noncanon2.take();
print("varint_noncanon_lenient",noncanon2_value.value,
      noncanon2_value.length);
let overflow=pd_decode_varint(
    pb_from_hex("ffffffffffffffffff02"),0,false);
print("varint_overflow",overflow.is_err(),
      overflow.unwrap_err());
let truncated=pd_decode_varint(pb_from_hex("80"),0,
                               false);
print("varint_truncated",truncated.is_err(),
      truncated.unwrap_err());
print("varint_canon_true",
      pd_is_canonical_varint(pb_from_hex("ac02")));
print("varint_canon_false",
      pd_is_canonical_varint(pb_from_hex("ac8200")));
// validate
show_validate("valid_simple",pb_from_hex("089601"),
              true,0);
show_validate("valid_reserved",
              pb_from_hex("c0b30901"),false,0);
show_validate("valid_wire6",pb_from_hex("0e01"),
              false,0);
show_validate("valid_field0",pb_from_hex("0001"),
              false,0);
show_validate("valid_len_overrun",
              pb_from_hex("12056162"),false,0);
show_validate("valid_group_ok",
              pb_from_hex("0b10010c"),true,0);
show_validate("valid_group_mismatch",
              pb_from_hex("0b100114"),false,0);
show_validate("valid_group_nested",
              pb_from_hex("0b130801140c"),true,0);
show_validate("valid_group_unclosed",
              pb_from_hex("0b1001"),false,0);
show_validate("valid_end_group_alone",
              pb_from_hex("0c"),false,0);
show_validate("valid_max_fields",
              pb_from_hex("080110021802"),false,2);
show_validate("valid_noncanon_tag_strict",
              pb_from_hex("880001"),true,0);
show_validate("valid_noncanon_tag_lenient",
              pb_from_hex("880001"),false,0);
show_validate("valid_noncanon_len_strict",
              pb_from_hex("1282006162"),true,0);
show_validate("valid_trunc_fixed",
              pb_from_hex("09010203"),false,0);
// canonicalize
show_result("canon_reorder",
    pd_canonicalize(pb_from_hex("1001089601120161")));
show_result("canon_noncanon",
    pd_canonicalize(pb_from_hex("888000ac8200")));
show_result("canon_group",
    pd_canonicalize(pb_from_hex("10010b180208010c")));
print("is_canon_true",
      pd_is_canonical(pb_from_hex("0896011001")));
print("is_canon_order",
      pd_is_canonical(pb_from_hex("1001089601")));
print("is_canon_noncanon",
      pd_is_canonical(pb_from_hex("88800001")));
// utf8
print("utf8_ascii",pd_utf8_valid(String.from("hello")));
print("utf8_2byte",pd_utf8_valid(pb_from_hex("c3a9")));
print("utf8_3byte",
      pd_utf8_valid(pb_from_hex("e282ac")));
print("utf8_4byte",
      pd_utf8_valid(pb_from_hex("f09f9880")));
print("utf8_overlong",
      pd_utf8_valid(pb_from_hex("c080")));
print("utf8_surrogate",
      pd_utf8_valid(pb_from_hex("eda080")));
print("utf8_too_big",
      pd_utf8_valid(pb_from_hex("f4908080")));
print("utf8_truncated",
      pd_utf8_valid(pb_from_hex("e282")));
print("utf8_lone_cont",
      pd_utf8_valid(pb_from_hex("80")));
let string_fields=Vector<long long>();
string_fields.push(1);
let typed_ok=pd_validate_string_fields(
    pb_from_hex("1203616263"),string_fields.clone());
print("typed_string_wrong_field",typed_ok.is_ok());
let typed_bad=pd_validate_string_fields(
    pb_from_hex("0a02c080"),string_fields.clone());
print("typed_string_bad_utf8",typed_bad.is_err(),
      typed_bad.unwrap_err());
let typed_wire=pd_validate_string_fields(
    pb_from_hex("0801"),string_fields.clone());
print("typed_string_wrong_wire",typed_wire.is_err(),
      typed_wire.unwrap_err());
let message_fields=Vector<long long>();
message_fields.push(2);
let nested=pd_validate_typed(
    pb_from_hex("12050a01611200"),
    string_fields.clone(),message_fields.clone(),3);
print("typed_nested_ok",nested.is_ok(),
      nested.unwrap());
let nested_depth=pd_validate_typed(
    pb_from_hex("1204120212021200"),
    Vector<long long>(),message_fields.clone(),1);
print("typed_nested_depth",nested_depth.is_err(),
      nested_depth.unwrap_err());
// unknown preservation
let known=Vector<long long>();
known.push(1);
show_result("unknown_bytes",pd_unknown_bytes(
    pb_from_hex("08960119000000000000f03f12016123100124"),
    known.clone()));
let decoded_all=pb_decode_all(
    pb_from_hex("0896011002"));
let field_list=decoded_all.take();
print("count_field1",pd_count_field(move field_list,1));
let decoded_all2=pb_decode_all(
    pb_from_hex("080110020803"));
let field_list2=decoded_all2.take();
let last=pd_last_field(move field_list2,1);
let last_field=last.take();
print("last_field",last_field.varint);
// repeated packed+unpacked
let mixed=pb_decode_all(
    pb_from_hex("08010a020304"));
let mixed_fields=mixed.take();
let repeated=pd_repeated_varints(move mixed_fields,1);
let repeated_values=repeated.take();
print("repeated_mixed",repeated_values.length(),
      repeated_values.at(0),repeated_values.at(1),
      repeated_values.at(2));
let fixed_mixed=pb_decode_all(pb_from_hex(
    "2d010000002a080200000003000000"));
let fixed_fields=fixed_mixed.take();
let fixed_values_r=pd_repeated_fixed32(move fixed_fields,5);
let fixed_values=fixed_values_r.take();
print("repeated_fixed32",fixed_values.length(),
      fixed_values.at(0),fixed_values.at(1),
      fixed_values.at(2));
let wrong_wire=pb_decode_all(pb_from_hex("0d01000000"));
let wrong_fields=wrong_wire.take();
let wrong=pd_repeated_varints(move wrong_fields,1);
print("repeated_wrong_wire",wrong.is_err(),
      wrong.unwrap_err());
let to_encode=Vector<unsigned long long>();
to_encode.push(1);to_encode.push(300);
show_hex("encode_packed",
    pd_encode_repeated_varints(2,to_encode.clone(),
                               true));
show_hex("encode_unpacked",
    pd_encode_repeated_varints(2,to_encode.clone(),
                               false));
// oneof
let members=Vector<long long>();
members.push(10);members.push(11);members.push(12);
let oneof_fields_r=pb_decode_all(
    pb_from_hex("5201615801620761626364656667"));
let oneof_fields=oneof_fields_r.take();
print("oneof_last",
      pd_oneof_last(move oneof_fields,members.clone()));
let oneof_fields_r2=pb_decode_all(
    pb_from_hex("5201615801620761626364656667"));
let pruned=pd_oneof_prune(oneof_fields_r2.take(),
                          members.clone());
show_hex("oneof_pruned",pb_encode_fields(move pruned));
let oneof=PdOneof(members.clone());
print("oneof_set_ok",oneof.set_case(11),
      oneof.which(),oneof.is_set());
print("oneof_set_bad",oneof.set_case(99),
      oneof.which());
oneof.clear();
print("oneof_cleared",oneof.which(),oneof.is_set());
// maps
let smap=PdMap(0);
smap.put_s_varint(String.from("b"),2);
smap.put_s_varint(String.from("a"),1);
smap.put_s_varint(String.from("b"),3);
show_hex("map_string_encode",smap.encode(4));
print("map_string_len",smap.length());
let got_b=smap.get_s_varint(String.from("b"));
print("map_string_get_b",got_b.is_some(),
      got_b.unwrap());
let got_missing=smap.get_s_varint(String.from("z"));
print("map_string_get_missing",got_missing.is_none());
let keys=smap.keys_s();
let key0=keys.remove(0);
let key1=keys.remove(0);
print("map_string_keys",key0.to_string(),
      key1.to_string());
print("map_string_remove",smap.remove_s(
    String.from("a")),smap.length());
let imap=PdMap(1);
imap.put_i_len(10,String.from("ten"));
imap.put_i_len(-5,String.from("neg"));
imap.put_i_len(2,String.from("two"));
show_hex("map_int_encode",imap.encode(9));
let ikeys=imap.keys_i();
print("map_int_keys",ikeys.at(0),ikeys.at(1),
      ikeys.at(2));
let umap=PdMap(2);
umap.put_u_varint(18446744073709551615,7);
umap.put_u_varint(0,1);
show_hex("map_uint_encode",umap.encode(1));
let bmap=PdMap(3);
bmap.put_u_varint(1,10);
bmap.put_u_varint(0,20);
show_hex("map_bool_encode",bmap.encode(1));
// absorb duplicate keys: last wins
let absorb_map=PdMap(0);
let absorb_fields_r=pb_decode_all(pb_from_hex(
    "22050a0161100122050a01611002"));
let absorbed=absorb_map.absorb_fields(
    absorb_fields_r.take(),4);
print("map_absorb",absorbed.is_ok(),absorbed.unwrap(),
      absorb_map.length());
let absorbed_get=absorb_map.get_s_varint(
    String.from("a"));
print("map_absorb_last_wins",absorbed_get.unwrap());
// entry with missing value = default; unknown preserved
let entry_map=PdMap(0);
let entry_done=entry_map.set_entry(
    pb_from_hex("0a01611807"));
print("map_entry_unknown",entry_done.is_ok());
let entry_value=entry_map.get_s_varint(
    String.from("a"));
print("map_entry_default_value",entry_value.is_some(),
      entry_value.unwrap());
show_hex("map_entry_reencode",entry_map.encode(4));
let bad_entry=entry_map.set_entry(pb_from_hex("0a05"));
print("map_entry_malformed",bad_entry.is_err(),
      bad_entry.unwrap_err());
// merge
let singular=Vector<long long>();
singular.push(1);
let msg_fields=Vector<long long>();
msg_fields.push(2);
singular.push(2);
show_result("merge_singular",pd_merge(
    pb_from_hex("0896011203616263"),
    pb_from_hex("08ac02"),
    singular.clone(),Vector<long long>()));
show_result("merge_message",pd_merge(
    pb_from_hex("1206089601120161"),
    pb_from_hex("12021802"),
    singular.clone(),msg_fields.clone()));
show_result("merge_repeated",pd_merge(
    pb_from_hex("1a0101"),pb_from_hex("1a0102"),
    singular.clone(),Vector<long long>()));
// timestamp / duration
let ts=PdTimestamp(1700000000,123456789);
show_result("timestamp_encode",ts.encode());
let ts_back=PdTimestamp.decode(
    pb_from_hex("0880e2cfaa0610959aef3a"));
let ts_value=ts_back.take();
print("timestamp_decode",ts_value.seconds,
      ts_value.nanos,ts_value.valid());
let ts_bad_nanos=PdTimestamp(0,1000000000);
print("timestamp_invalid_nanos",ts_bad_nanos.valid());
let ts_bad_range=PdTimestamp(253402300800,0);
print("timestamp_invalid_range",ts_bad_range.valid());
let ts_unix_value=PdTimestamp(1700000000,5);
let ts_unix=ts_unix_value.unix_nanos();
print("timestamp_unix_nanos",ts_unix.unwrap());
let ts_from=PdTimestamp.from_unix_nanos(-1);
print("timestamp_from_negative",ts_from.seconds,
      ts_from.nanos);
let ts_max=PdTimestamp(253402300799,0);
let ts_overflow=ts_max.unix_nanos();
print("timestamp_unix_overflow",ts_overflow.is_err(),
      ts_overflow.unwrap_err());
let dur=PdDuration(-2,-500000000);
show_result("duration_encode",dur.encode());
let dur_bad_sign=PdDuration(2,-1);
print("duration_sign_mismatch",dur_bad_sign.valid());
let dur_bad_range=PdDuration(315576000001,0);
print("duration_range",dur_bad_range.valid());
let dur_from=PdDuration.from_nanos(-1500000000);
print("duration_from_nanos",dur_from.seconds,
      dur_from.nanos);
// any
let any_value=PdAny(
    String.from("type.googleapis.com/demo.Person"),
    pb_from_hex("089601"));
show_result("any_encode",any_value.encode());
let any_type=any_value.type_name();
print("any_type_name",any_type.to_string(),
      any_value.is_type("demo.Person"));
print("any_url_valid",
      pd_any_type_url_valid(String.from(
          "type.googleapis.com/demo.Person")));
print("any_url_no_slash",
      pd_any_type_url_valid(String.from("demo.Person")));
print("any_url_bad_type",
      pd_any_type_url_valid(String.from(
          "type.googleapis.com/9bad")));
print("any_url_empty_type",
      pd_any_type_url_valid(String.from(
          "type.googleapis.com/")));
// wrappers presence
show_hex("wrap_int64_zero",pd_wrap_int64(0));
let unwrap_zero=pd_unwrap_int64(pd_wrap_int64(0));
let unwrap_zero_opt=unwrap_zero.take();
print("unwrap_zero_present",unwrap_zero_opt.is_some(),
      unwrap_zero_opt.unwrap());
let unwrap_absent=pd_unwrap_int64(String());
let unwrap_absent_opt=unwrap_absent.take();
print("unwrap_absent",unwrap_absent_opt.is_none());
show_hex("wrap_string_empty",pd_wrap_string(String()));
let unwrap_string=pd_unwrap_string(
    pd_wrap_string(String.from("hi")));
let unwrap_string_opt=unwrap_string.take();
let unwrap_string_value=unwrap_string_opt.take();
print("unwrap_string",unwrap_string_value.to_string());
let unwrap_bad_utf8=pd_unwrap_string(
    pb_from_hex("0a02c080"));
print("unwrap_string_bad_utf8",
      unwrap_bad_utf8.is_err(),
      unwrap_bad_utf8.unwrap_err());
// field mask
let paths=Vector<string>();
paths.push("user.display_name");
paths.push("photo");
show_result("fieldmask_encode",
            pd_field_mask_encode(paths.clone()));
let mask_json=pd_field_mask_json(paths.clone());
let mask_json_value=mask_json.take();
print("fieldmask_json",mask_json_value.to_string());
let snake=pd_camel_to_snake("displayName");
print("camel_to_snake",snake.to_string());
let camel=pd_snake_to_camel("display_name");
print("snake_to_camel",camel.to_string());
print("fieldmask_bad_path",
      pd_field_mask_path_valid("User.name"));
print("empty_valid",
      is_ok_ll(pd_empty_valid(pb_from_hex("0801"))));
// json mapping
let json_int=pd_json_int64(-42);
print("json_int64",json_int.to_string());
let parsed_int=pd_parse_json_int64(
    String.from("\"-9223372036854775808\""));
print("json_parse_int64_min",parsed_int.unwrap());
let parsed_bad=pd_parse_json_int64(
    String.from("\"01\""));
print("json_parse_leading_zero",parsed_bad.is_err(),
      parsed_bad.unwrap_err());
let parsed_over=pd_parse_json_int64(
    String.from("9223372036854775808"));
print("json_parse_overflow",parsed_over.is_err());
let parsed_uint=pd_parse_json_uint64(
    String.from("\"18446744073709551615\""));
print("json_parse_uint64_max",parsed_uint.is_ok());
let b64_std=pd_bytes_base64(pb_from_hex("fbff00"),
                            false,true);
print("b64_std",b64_std.to_string());
let b64_url=pd_bytes_base64(pb_from_hex("fbff"),
                            true,false);
print("b64_url_unpadded",b64_url.to_string());
let b64_back=pd_base64_bytes(String.from("-_8"));
show_result("b64_decode_url",move b64_back);
let b64_back2=pd_base64_bytes(String.from("+/8="));
show_result("b64_decode_std",move b64_back2);
let b64_bad=pd_base64_bytes(String.from("AB"));
print("b64_trailing_bits",b64_bad.is_err(),
      b64_bad.unwrap_err());
let b64_bad2=pd_base64_bytes(String.from("A"));
print("b64_bad_length",b64_bad2.is_err());
print("err_name_7",pd_err_name(7));
'''

GRPC_UNIT = r'''
import "std/grpc_depth.nx";
function show_hex(name:string,data:String):void {
    let hex=pb_hex(data.clone());
    print(name,hex.to_string());
}
function is_err_ll(result:Result<long long,int>):bool {
    return result.is_err();
}
function unwrap_ll(result:Result<long long,int>)
        :long long {
    return result.unwrap();
}
function is_err_path(result:Result<GdMethodPath,int>)
        :bool {
    return result.is_err();
}
function is_ok_path(result:Result<GdMethodPath,int>)
        :bool {
    return result.is_ok();
}
// metadata
print("meta_key_ok",
      gd_metadata_key_valid(String.from("x-token_1.a")));
print("meta_key_upper",
      gd_metadata_key_valid(String.from("X-Token")));
print("meta_key_empty",
      gd_metadata_key_valid(String()));
print("meta_key_colon",
      gd_metadata_key_valid(String.from(":path")));
print("meta_is_bin",
      gd_metadata_is_bin(String.from("trace-bin")));
print("meta_value_ascii",gd_metadata_value_valid(
    String.from("x-a"),String.from("hello world")));
let bad_value=String.from("bad");
bad_value.append_byte(1);
print("meta_value_control",gd_metadata_value_valid(
    String.from("x-a"),bad_value.clone()));
print("meta_value_bin_any",gd_metadata_value_valid(
    String.from("x-bin"),bad_value.clone()));
let headers=H2HeaderList();
headers.add("x-token","abc");
headers.add("x-token","def");
headers.add("x-other","1");
let valid_meta=gd_validate_metadata(headers.clone(),
                                    false);
print("meta_validate_ok",valid_meta.is_ok(),
      valid_meta.unwrap());
let joined=gd_metadata_joined(headers.clone(),
                              "x-token");
print("meta_joined",joined.to_string());
let reserved_headers=H2HeaderList();
reserved_headers.add("grpc-custom","1");
let reserved_result=gd_validate_metadata(
    reserved_headers.clone(),false);
print("meta_reserved",reserved_result.is_err(),
      reserved_result.unwrap_err());
let reserved_allowed=gd_validate_metadata(
    reserved_headers.clone(),true);
print("meta_reserved_allowed",
      reserved_allowed.is_ok());
let upper_headers=H2HeaderList();
upper_headers.add("X-Upper","1");
let upper_result=gd_validate_metadata(
    upper_headers.clone(),false);
print("meta_upper_rejected",upper_result.is_err(),
      upper_result.unwrap_err());
let bin_encoded=gd_bin_encode(pb_from_hex("00ff10"));
print("bin_encode",bin_encoded.to_string());
let bin_decoded=gd_bin_decode(bin_encoded.clone());
show_hex("bin_roundtrip",bin_decoded.take());
let bin_bad=gd_bin_decode(String.from("AB"));
print("bin_trailing_bits",bin_bad.is_err(),
      bin_bad.unwrap_err());
let bin_ws=gd_bin_decode(String.from("aGVs bG8="));
print("bin_whitespace",bin_ws.is_err());
// percent / status
let pct=gd_percent_decode_strict(
    String.from("bad%20input%25"));
let pct_value=pct.take();
print("percent_ok",pct_value.to_string());
let pct_bad=gd_percent_decode_strict(
    String.from("bad%2"));
print("percent_truncated",pct_bad.is_err(),
      pct_bad.unwrap_err());
let pct_bad2=gd_percent_decode_strict(
    String.from("bad%zz"));
print("percent_bad_hex",pct_bad2.is_err());
print("status_parse_ok",
      unwrap_ll(gd_parse_status_text(String.from("16"))));
print("status_parse_range",
      is_err_ll(gd_parse_status_text(String.from("17"))));
print("status_parse_text",
      is_err_ll(gd_parse_status_text(String.from("OK"))));
let trailers=H2HeaderList();
trailers.add("grpc-status","3");
trailers.add("grpc-message","bad%20input");
let resolved=gd_resolve_status(H2HeaderList(),
                               trailers.clone());
let resolved_value=resolved.take();
print("resolve_trailers",resolved_value.code,
      resolved_value.message.to_string(),
      resolved_value.trailers_only);
let only_headers=H2HeaderList();
only_headers.add(":status","200");
only_headers.add("grpc-status","12");
only_headers.add("grpc-message","nope");
let resolved_only=gd_resolve_status(
    only_headers.clone(),H2HeaderList());
let resolved_only_value=resolved_only.take();
print("resolve_trailers_only",resolved_only_value.code,
      resolved_only_value.trailers_only);
let resolved_missing=gd_resolve_status(
    H2HeaderList(),H2HeaderList());
let resolved_missing_value=resolved_missing.take();
print("resolve_missing",resolved_missing_value.code);
let dup_trailers=H2HeaderList();
dup_trailers.add("grpc-status","0");
dup_trailers.add("grpc-status","3");
let resolved_dup=gd_resolve_status(H2HeaderList(),
                                   dup_trailers.clone());
print("resolve_duplicate",resolved_dup.is_err(),
      resolved_dup.unwrap_err());
print("http_to_grpc_404",gd_status_from_http(404));
print("http_to_grpc_503",gd_status_from_http(503));
print("http_to_grpc_418",gd_status_from_http(418));
print("grpc_to_http_5",gd_http_from_status(5));
print("grpc_to_http_14",gd_http_from_status(14));
// content-type / path
print("ct_plain",gd_content_type_valid(
    String.from("application/grpc")));
print("ct_proto",gd_content_type_valid(
    String.from("application/grpc+proto")));
print("ct_json_params",gd_content_type_valid(
    String.from("application/grpc+json; charset=utf-8")));
print("ct_case",gd_content_type_valid(
    String.from("Application/GRPC")));
print("ct_bad_suffix",gd_content_type_valid(
    String.from("application/grpcx")));
print("ct_text",gd_content_type_valid(
    String.from("text/plain")));
let path=gd_parse_method_path(
    String.from("/demo.v1.People/Get"));
let path_value=path.take();
let full_service=path_value.full_service();
print("path_ok",full_service.to_string(),
      path_value.method.to_string());
print("path_no_package",is_ok_path(gd_parse_method_path(String.from("/People/Get"))));
print("path_missing_method",is_err_path(gd_parse_method_path(String.from("/demo.People"))));
print("path_extra_slash",is_err_path(gd_parse_method_path(String.from("/a.B/C/D"))));
print("path_bad_method",is_err_path(gd_parse_method_path(String.from("/a.B/9Get"))));
print("path_no_leading",is_err_path(gd_parse_method_path(String.from("a.B/Get"))));
// timeout
print("timeout_250m",
      unwrap_ll(gd_parse_timeout_ns(String.from("250m"))));
print("timeout_5S",
      unwrap_ll(gd_parse_timeout_ns(String.from("5S"))));
print("timeout_100n",
      unwrap_ll(gd_parse_timeout_ns(String.from("100n"))));
print("timeout_2H",
      unwrap_ll(gd_parse_timeout_ns(String.from("2H"))));
print("timeout_too_many_digits",is_err_ll(gd_parse_timeout_ns(String.from("123456789S"))));
print("timeout_bad_unit",is_err_ll(gd_parse_timeout_ns(String.from("5x"))));
print("timeout_no_unit",is_err_ll(gd_parse_timeout_ns(String.from("5"))));
let header1=gd_timeout_header_ns(1500000000);
print("timeout_header_1500ms",header1.to_string());
let header2=gd_timeout_header_ns(5000000000);
print("timeout_header_5s",header2.to_string());
let header3=gd_timeout_header_ns(123456789);
print("timeout_header_roundup",header3.to_string());
let header4=gd_timeout_header_ns(0);
print("timeout_header_zero",header4.to_string());
let roundtrip=gd_parse_timeout_ns(header3.clone());
print("timeout_roundtrip_ge",
      roundtrip.unwrap()>=123456789);
// framing
show_hex("frame_encode",
         gd_frame_encode(String.from("abc"),false));
let frames=gd_parse_frames(
    pb_from_hex("00000000036162630100000000"),1024,0);
let frame_list=frames.take();
print("frames_count",frame_list.length());
let second=frame_list.remove(1);
print("frame_compressed_flag",second.compressed);
let bad_flag=gd_parse_frames(
    pb_from_hex("0200000000"),1024,0);
print("frame_bad_flag",bad_flag.is_err(),
      bad_flag.unwrap_err());
let trunc_frame=gd_parse_frames(
    pb_from_hex("00000000036162"),1024,0);
print("frame_truncated",trunc_frame.is_err(),
      trunc_frame.unwrap_err());
let big_frame=gd_parse_frames(
    pb_from_hex("0000000010616263"),4,0);
print("frame_too_large",big_frame.is_err(),
      big_frame.unwrap_err());
let many_frames=gd_parse_frames(
    pb_from_hex("00000000000000000000"),1024,1);
print("frame_too_many",many_frames.is_err(),
      many_frames.unwrap_err());
let identity_frames=gd_parse_frames(
    pb_from_hex("0100000000"),1024,0);
let identity_result=gd_require_identity(
    identity_frames.take(),String.from("identity"));
print("frame_compressed_identity",identity_result.is_err(),
      identity_result.unwrap_err());
print("encoding_gzip_supported",
      gd_encoding_supported(String.from("gzip")));
let parser=GdFrameParser(1024);
let wire=gd_frame_encode(String.from("hello"),false);
let got=String();
for i in range(0,wire.length()) {
    parser.feed(wire.substring(i,i+1));
    let next=parser.next();
    if next.is_some() {
        let frame=next.take();
        got.append_owned(frame.payload.clone());
    }
}
print("parser_byte_by_byte",got.to_string(),
      parser.error);
let parser2=GdFrameParser(1024);
parser2.feed(pb_from_hex("00000000036162"));
let finish_result=parser2.finish();
print("parser_finish_partial",finish_result.is_err(),
      finish_result.unwrap_err());
// deadline / retry
let deadline=GdDeadline.after(1000,500);
print("deadline_remaining",deadline.remaining_ns(1200),
      deadline.expired(1500),deadline.expired(1499));
let earlier=deadline.min_with(GdDeadline(1200));
print("deadline_min",earlier.deadline_ns);
let policy=GdRetryPolicy();
policy.max_attempts=4;
policy.initial_backoff_ms=100;
policy.max_backoff_ms=1000;
policy.multiplier_milli=2000;
policy.retryable.push(14);
policy.retryable.push(4);
print("retry_valid",policy.valid(),
      policy.is_retryable(14),policy.is_retryable(3));
let schedule=policy.schedule_ms(42);
print("retry_schedule",schedule.length(),
      schedule.at(0),schedule.at(1),schedule.at(2));
let schedule2=policy.schedule_ms(42);
print("retry_schedule_deterministic",
      schedule.at(0)==schedule2.at(0)
      && schedule.at(2)==schedule2.at(2));
let bad_policy=GdRetryPolicy();
bad_policy.max_attempts=6;
print("retry_invalid_attempts",bad_policy.valid());
// health
show_hex("health_request",
         gd_health_check_request(String.from("demo")));
show_hex("health_request_empty",
         gd_health_check_request(String()));
let health_service=gd_health_parse_request(
    pb_from_hex("0a0464656d6f"));
let health_service_value=health_service.take();
print("health_parse_request",
      health_service_value.to_string());
show_hex("health_response_serving",
         gd_health_check_response(1));
let health_status=gd_health_parse_response(
    pb_from_hex("0802"));
print("health_parse_response",health_status.unwrap(),
      gd_health_status_name(2));
// status details
let details=GdStatusDetails(3,String.from("bad input"));
details.details.push(PdAny(
    String.from("type.googleapis.com/google.rpc.BadRequest"),
    pb_from_hex("089601")));
let details_encoded=details.encode();
show_hex("details_encode",details_encoded.take());
let trailer=details.trailer_value();
let trailer_value=trailer.take();
print("details_trailer",trailer_value.to_string());
let details_back=GdStatusDetails.from_trailer_value(
    trailer_value.clone());
let details_back_value=details_back.take();
print("details_roundtrip",details_back_value.code,
      details_back_value.message.to_string(),
      details_back_value.details.length());
let bad_details=GdStatusDetails(99,String());
let bad_details_encode=bad_details.encode();
print("details_bad_code",bad_details_encode.is_err());
print("err_name_4109",gd_err_name(4109));
'''

