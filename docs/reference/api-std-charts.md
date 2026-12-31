# `std/charts.nx`

Import: `import "std/charts.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 17 top-level, 10 methods.

- `function chartsi_color` — `function chartsi_color(index:long long):string {`
- `function chartsi_escape` — `function chartsi_escape(text:String):String {`
- `function chartsi_num` — `function chartsi_num(value:double):String {`
- `function chartsi_tick` — `function chartsi_tick(value:double):String {`
- `class ChartPlot` — `class ChartPlot {`
- `function chartsi_svg_header` — `function chartsi_svg_header(title:String,width:long long, height:long long):String {`
- `class ChartSvg` — `class ChartSvg {`
- `function chartsi_range` — `function chartsi_range(values:Vector<double>, include_zero:bool):Vector<double> {`
- `function chartsi_no_data` — `function chartsi_no_data(title:String,width:long long, height:long long):String {`
- `function charts_svg_line` — `function charts_svg_line(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_area` — `function charts_svg_area(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_lines` — `function charts_svg_lines(title:String, labels:Vector<string>, series:Vector<Vector<double>>, names:Vector<string>,width:long long, height:long long,filled:bool):String {`
- `function charts_svg_bar` — `function charts_svg_bar(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_scatter` — `function charts_svg_scatter(title:String, xs:Vector<double>,ys:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_pie` — `function charts_svg_pie(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_donut` — `function charts_svg_donut(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long):String {`
- `function charts_svg_pie_inner` — `function charts_svg_pie_inner(title:String, labels:Vector<string>,values:Vector<double>, width:long long,height:long long, inner_fraction:double):String {`

## Methods

- `y(value:double):double`
- `x_at(index:long long, count:long long):double`
- `raw(text:string):void`
- `raw_owned(text:String):void`
- `text_at(x:double,y:double,text:String, anchor:string,size:long long):void`
- `axes(plot:ChartPlot, labels:Vector<string>,count:long long):void`
- `legend(names:Vector<string>, count:long long,width:long long):void`
- `finish():String`
- `chart_width():long long`
- `chart_height():long long`
