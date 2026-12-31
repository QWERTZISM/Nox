# `std/metrics.nx`

Import: `import "std/metrics.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 47 top-level, 34 methods.

- `function metrics_CONTENT_TYPE` — `function metrics_CONTENT_TYPE():string {`
- `function metrics_TYPE_COUNTER` — `function metrics_TYPE_COUNTER():long long {return 0;}`
- `function metrics_TYPE_GAUGE` — `function metrics_TYPE_GAUGE():long long {return 1;}`
- `function metrics_TYPE_HISTOGRAM` — `function metrics_TYPE_HISTOGRAM():long long {return 2;}`
- `function metricsi_sep` — `function metricsi_sep():string {return slogi_sep(31);}`
- `function metrics_valid_metric_name` — `function metrics_valid_metric_name(name:string):bool {`
- `function metrics_valid_label_name` — `function metrics_valid_label_name(name:string):bool {`
- `function metrics_float_text` — `function metrics_float_text(value:double):String {`
- `function metricsi_escape_help` — `function metricsi_escape_help(text:string):String {`
- `function metricsi_escape_label` — `function metricsi_escape_label(text:string):String {`
- `function metricsi_split` — `function metricsi_split(encoded:string):Vector<string> {`
- `function metricsi_join` — `function metricsi_join(parts:Vector<string>):string {`
- `class MetricsLabelSet` — `class MetricsLabelSet {`
- `function metrics_no_labels` — `function metrics_no_labels():MetricsLabelSet {`
- `function metrics_labels1` — `function metrics_labels1(k1:string,v1:string):MetricsLabelSet {`
- `function metrics_labels2` — `function metrics_labels2(k1:string,v1:string, k2:string,v2:string):MetricsLabelSet {`
- `function metrics_labels3` — `function metrics_labels3(k1:string,v1:string, k2:string,v2:string, k3:string,v3:string):MetricsLabelSet {`
- `function metrics_default_buckets` — `function metrics_default_buckets():Vector<double> {`
- `class MetricsRegistry` — `class MetricsRegistry {`
- `function metricsi_proc_field` — `function metricsi_proc_field(text:string, field:string):long long {`
- `function metricsi_proc_cpu_ticks` — `function metricsi_proc_cpu_ticks(text:string):long long {`
- `function metrics_timer_start` — `function metrics_timer_start():long long {`
- `class MetricsGlobal` — `class MetricsGlobal {`
- `function metricsi_atomic_add` — `function metricsi_atomic_add(addr:long long, delta:long long):long long {`
- `function metricsi_atomic_store` — `function metricsi_atomic_store(addr:long long,value:long long):void {`
- `function metricsi_slot_addr` — `function metricsi_slot_addr():long long {`
- `function metricsi_lock_addr` — `function metricsi_lock_addr():long long {`
- `function metricsi_slot_load` — `function metricsi_slot_load():long long {`
- `function metricsi_slot_store` — `function metricsi_slot_store(value:long long):void {`
- `function metricsi_lock_id` — `function metricsi_lock_id():long long {`
- `function metricsi_lock_reset` — `function metricsi_lock_reset():void {`
- `function metricsi_lock` — `function metricsi_lock():void {`
- `function metricsi_unlock` — `function metricsi_unlock():void {`
- `function metricsi_box_new` — `function metricsi_box_new(value:MetricsGlobal):long long {`
- `function metricsi_global_take` — `function metricsi_global_take():MetricsGlobal {`
- `function metricsi_global_put` — `function metricsi_global_put(value:MetricsGlobal):void {`
- `function metrics_shutdown_global` — `function metrics_shutdown_global():void {`
- `function metrics_default_render` — `function metrics_default_render():String {`
- `function metrics_default_register_counter` — `function metrics_default_register_counter(name:string, help:string, label_names:Vector<string>):Result<long long,int> {`
- `function metrics_default_register_gauge` — `function metrics_default_register_gauge(name:string, help:string, label_names:Vector<string>):Result<long long,int> {`
- `function metrics_default_register_histogram` — `function metrics_default_register_histogram(name:string, help:string,label_names:Vector<string>, buckets:Vector<double>):Result<long long,int> {`
- `function metrics_default_counter_add` — `function metrics_default_counter_add(name:string, labels:MetricsLabelSet, delta:double):Result<long long,int> {`
- `function metrics_default_counter_inc` — `function metrics_default_counter_inc(name:string, labels:MetricsLabelSet):Result<long long,int> {`
- `function metrics_default_gauge_set` — `function metrics_default_gauge_set(name:string, labels:MetricsLabelSet, value:double):Result<long long,int> {`
- `function metrics_default_histogram_observe` — `function metrics_default_histogram_observe(name:string, labels:MetricsLabelSet, value:double):Result<long long,int> {`
- `function metrics_default_register_process_collector` — `function metrics_default_register_process_collector( ):Result<long long,int> {`
- `function metrics_record_http` — `function metrics_record_http(method:string,status:long long, duration_seconds:double):void {`

## Methods

- `clone():MetricsLabelSet`
- `length():long long`
- `get(name:string):Option<String>`
- `add(name:string, value:string):MetricsLabelSet`
- `family_count():long long`
- `find_family(name:string):long long`
- `register_family(name:string,help:string, kind:long long,label_names:Vector<string>, buckets:Vector<double>):Result<long long,int>`
- `register_counter(name:string,help:string, label_names:Vector<string>):Result<long long,int>`
- `register_gauge(name:string,help:string, label_names:Vector<string>):Result<long long,int>`
- `register_histogram(name:string,help:string, label_names:Vector<string>, buckets:Vector<double>):Result<long long,int>`
- `register_or_get(name:string,help:string, kind:long long,label_names:Vector<string>, buckets:Vector<double>):Result<long long,int>`
- `unregister(name:string):bool`
- `buckets_of( family:long long):Vector<double>`
- `bucket_count(family:long long):long long`
- `series_index(family:long long, labels:MetricsLabelSet):Result<long long,int>`
- `family_series(name:string,kind:long long, labels:MetricsLabelSet):Result<long long,int>`
- `counter_add(name:string, labels:MetricsLabelSet, delta:double):Result<long long,int>`
- `counter_inc(name:string, labels:MetricsLabelSet):Result<long long,int>`
- `gauge_set(name:string, labels:MetricsLabelSet, value:double):Result<long long,int>`
- `gauge_add(name:string, labels:MetricsLabelSet, delta:double):Result<long long,int>`
- `gauge_inc(name:string, labels:MetricsLabelSet):Result<long long,int>`
- `gauge_dec(name:string, labels:MetricsLabelSet):Result<long long,int>`
- `gauge_set_to_current_time(name:string, labels:MetricsLabelSet):Result<long long,int>`
- `histogram_observe(name:string, labels:MetricsLabelSet, value:double):Result<long long,int>`
- `histogram_observe_elapsed(name:string, labels:MetricsLabelSet, start_monotonic_ns:long long):Result<long long,int>`
- `value_of(name:string, labels:MetricsLabelSet):Option<double>`
- `histogram_count_of(name:string, labels:MetricsLabelSet):long long`
- `register_process_collector( ):Result<long long,int>`
- `refresh_process_collector():void`
- `render():String`
- `label_text(family:long long, series:long long,extra_name:string, extra_value:string):String`
- `render_sample(family:long long, series:long long,suffix:string, extra_le:string):String`
- `render_histogram(family:long long, series:long long):String`
- `render_bucket(family:long long, series:long long,le:string, cumulative:long long):String`
