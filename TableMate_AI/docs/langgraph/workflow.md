# LangGraph 워크플로우

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	classify(classify)
	extract_dish(extract_dish)
	reply(reply)
	code(code)
	compare(compare)
	search(search)
	generate(generate)
	finalize(finalize)
	__end__([<p>__end__</p>]):::last
	__start__ --> classify;
	classify -.-> extract_dish;
	classify -.-> reply;
	code -. &nbsp;end&nbsp; .-> __end__;
	code -.-> finalize;
	compare -. &nbsp;end&nbsp; .-> __end__;
	compare -.-> generate;
	compare -.-> reply;
	extract_dish -.-> code;
	extract_dish -.-> compare;
	extract_dish -.-> reply;
	extract_dish -.-> search;
	generate --> finalize;
	search -.-> generate;
	search -.-> reply;
	finalize --> __end__;
	reply --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
