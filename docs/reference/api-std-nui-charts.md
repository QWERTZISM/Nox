# `std/nui/charts.nx`

Import: `import "std/nui/charts.nx";` (or the `std:` form where documented in STDLIB.md/NUI.md/WEB.md).

Declarations: 1 top-level, 12 methods.

- `class NuiCharts` — `class NuiCharts extends NuiData {`

## Methods

- `line_chart(title:string,values:string, labels:string,height:double):void`
- `area_chart(title:string,values:string, labels:string,height:double):void`
- `bar_chart(title:string,values:string, labels:string,height:double):void`
- `donut_chart(title:string,values:string, labels:string,height:double):void`
- `pie_chart(title:string,values:string, labels:string,height:double):void`
- `sparkline(values:string,w:double,h:double):void`
- `gauge(label:string,value:double,min_v:double, max_v:double):void`
- `candlestick(title:string,data:string, height:double):void`
- `heatmap(title:string,data:string, row_labels:string,height:double):void`
- `scatter(title:string,points:string, height:double):void`
- `radar(title:string,values:string,labels:string, max_v:double,height:double):void`
- `funnel(title:string,values:string,labels:string, height:double):void`
