# `std/web/grpc.nx`

Import: `import "std/web/grpc.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 35 top-level, 17 methods.

- `function grpc_ok` — `function grpc_ok():long long {return 0;}`
- `function grpc_cancelled` — `function grpc_cancelled():long long {return 1;}`
- `function grpc_unknown` — `function grpc_unknown():long long {return 2;}`
- `function grpc_invalid_argument` — `function grpc_invalid_argument():long long {return 3;}`
- `function grpc_deadline_exceeded` — `function grpc_deadline_exceeded():long long {return 4;}`
- `function grpc_not_found` — `function grpc_not_found():long long {return 5;}`
- `function grpc_already_exists` — `function grpc_already_exists():long long {return 6;}`
- `function grpc_permission_denied` — `function grpc_permission_denied():long long {return 7;}`
- `function grpc_resource_exhausted` — `function grpc_resource_exhausted():long long {return 8;}`
- `function grpc_failed_precondition` — `function grpc_failed_precondition():long long {return 9;}`
- `function grpc_aborted` — `function grpc_aborted():long long {return 10;}`
- `function grpc_out_of_range` — `function grpc_out_of_range():long long {return 11;}`
- `function grpc_unimplemented` — `function grpc_unimplemented():long long {return 12;}`
- `function grpc_internal` — `function grpc_internal():long long {return 13;}`
- `function grpc_unavailable` — `function grpc_unavailable():long long {return 14;}`
- `function grpc_data_loss` — `function grpc_data_loss():long long {return 15;}`
- `function grpc_unauthenticated` — `function grpc_unauthenticated():long long {return 16;}`
- `function grpc_status_name` — `function grpc_status_name(code:long long):string {`
- `class GrpcMessages` — `class GrpcMessages {`
- `function grpc_frame_message` — `function grpc_frame_message(payload:String):String {`
- `function grpc_parse_messages` — `function grpc_parse_messages(data:String,max_message:long long) :Result<GrpcMessages,int> {`
- `class GrpcFrameParser` — `class GrpcFrameParser {`
- `function grpc_percent_encode` — `function grpc_percent_encode(text:String):String {`
- `function grpc_percent_decode` — `function grpc_percent_decode(text:String):String {`
- `function grpc_timeout_header` — `function grpc_timeout_header(milliseconds:long long):String {`
- `function grpc_parse_timeout` — `function grpc_parse_timeout(text:String):long long {`
- `function grpc_base64_encode` — `function grpc_base64_encode(data:String):String {`
- `function grpc_base64_value` — `function grpc_base64_value(byte:long long):long long {`
- `function grpc_base64_decode` — `function grpc_base64_decode(text:String):String {`
- `class GrpcCall` — `class GrpcCall {`
- `class GrpcResult` — `class GrpcResult {`
- `class GrpcService` — `class GrpcService {`
- `class GrpcServer` — `class GrpcServer<T> {`
- `class GrpcClient` — `class GrpcClient {`
- `function grpc_connect` — `function grpc_connect(host:string,port:long long, timeout_ms:long long) :Result<GrpcClient,int> {`

## Methods

- `length():long long`
- `add(message:String):void`
- `at(i:long long):String`
- `assign(other:GrpcMessages):void`
- `clone():GrpcMessages`
- `framed():String`
- `feed(data:String):void`
- `next():Option<String>`
- `metadata_get(name:string):String`
- `ok():GrpcResult`
- `error(status:long long, message:string):GrpcResult`
- `single(payload:String):GrpcResult`
- `serve(host:string,port:long long, max_connections:long long, max_calls_per_conn:long long) :long long`
- `serve_connection(conn:H2Connection, max_calls:long long) :long long`
- `close():void`
- `call(path:string,messages:GrpcMessages, metadata:H2HeaderList) :Result<GrpcResult,int>`
- `unary(path:string,payload:String, metadata:H2HeaderList) :Result<GrpcResult,int>`
