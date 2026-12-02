"""Verify project memory and public-text discovery using the real browser."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from urllib.parse import urlencode
from discovery import Sections, validate_knowledge, search_index
from navigation import render_homepage
from catalog import PagesError, load_catalog


def sections(source):
    p=Sections()
    p.feed(source)
    return p.finish()


def verify_real_site(repo, output):
    from playwright.sync_api import sync_playwright
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from functools import partial
    from threading import Thread
    from time import perf_counter
    catalog=load_catalog(repo,"public")
    # Measure actual site fixture, with identical output as the acceptance gate.
    cold_stats, warm_stats = {}, {}
    start = perf_counter()
    home = render_homepage(repo/"public",catalog=catalog,index_stats=cold_stats)
    cold_ms = (perf_counter()-start)*1000
    with tempfile.TemporaryDirectory(prefix="to-pages-index-bench-") as temporary:
        cache = Path(temporary)
        assert render_homepage(repo/"public",catalog=catalog,index_cache=cache)==home
        start = perf_counter()
        warm = render_homepage(repo/"public",catalog=catalog,index_cache=cache,index_stats=warm_stats)
        warm_ms = (perf_counter()-start)*1000
        assert warm == home
        assert warm_stats["parsed_documents"] == 0
        assert warm_stats["cache_hits"] == cold_stats["parsed_documents"]
    benchmark = {"cold_ms":round(cold_ms,2),"warm_ms":round(warm_ms,2),
                 "speedup":round(cold_ms/max(warm_ms,0.001),2),
                 "cold":cold_stats,"warm":warm_stats}
    print("ACTUAL_SITE_HOMEPAGE_BENCHMARK "+json.dumps(benchmark))
    output.mkdir(parents=True,exist_ok=True)
    (output/"index.html").write_bytes(home)
    # Serve the generated homepage only; report URLs remain the actual relative paths.
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(output)))
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base=f"http://127.0.0.1:{server.server_port}/"
    queries=["常驻智能体","Building always-on agents","building-always-on-agents","always on agents","常驻 Agent",
             "Durable Inbox","事件循环","Session Queue","SuperAgent 记忆"]
    target="./reports/building-always-on-agents/"
    evidence={"bytes":len(home),"queries":[],"other_queries":[],"views":[],"homepage_benchmark":benchmark}
    other_queries=[
        ("DaVinci 系统分层","./reports/davinci-system-layering/"),
        ("模型迭代端到端 AI-native 建设","./reports/model-engineering-ai-native/"),
        ("AD Caster 接入 Inference","./reports/inference-ad-caster/"),
        ("pstack 技能解读","./reports/pstack-skills/"),
        ("变脸爸爸","./reports/lemon-essay-changing-face-dad-20261129/"),
        ("页面导航交互原型","./reports/navigation-ui-prototype/")
    ]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            try:
                for width in (390,1440):
                    page=browser.new_page(viewport={"width":width,"height":900})
                    for params,name in [({},"home"),({"project":"Rook"},"rook"),
                                        ({"project":"Rook","stream":"superagent"},"superagent"),
                                        ({"knowledge":"agents-harness"},"knowledge")]:
                        page.goto(base+"?"+urlencode(params))
                        page.locator(".layout").wait_for(state="visible")
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),name
                        if name=="home":
                            for title in ("Rook","DaVinci","Magpie","Inference","Lemon Pages","Lemon","pstack","Agent & Harness"):
                                assert page.locator(".content").get_by_text(title,exact=True).first.is_visible(),title
                        if name=="rook":
                            for title in ("SuperAgent · 持续执行","智能体与 Bot","Agent Runtime","UI / UX","Harness 与知识能力","Bug Fix 与工程质量"):
                                assert page.locator(".content").get_by_text(title,exact=True).first.is_visible(),title
                            # Workstreams must precede the evidence list, not be buried between references.
                            rows=page.locator(".memory-section").first.locator(".memory-row")
                            assert rows.count()==6
                            assert rows.last.bounding_box()["y"]<page.locator(".memory-links").first.bounding_box()["y"]
                        if name=="superagent":
                            assert page.locator(".memory-links a[href='"+target+"']").first.is_visible()
                        page.screenshot(path=output/f"{name}-{width}.png",full_page=True)
                        evidence["views"].append({"name":name,"width":width})
                    page.goto(base+"?project=Rook")
                    page.locator(".layout").wait_for(state="visible")
                    for query in queries:
                        start=perf_counter()
                        page.locator("#search").fill(query)
                        page.locator("#search").press("Enter")
                        page.wait_for_function("q => new URL(location.href).searchParams.get('q')===q",arg=query)
                        urls=page.locator(".archive-row .doc-title").evaluate_all("nodes=>nodes.map(n=>n.getAttribute('href'))")
                        rank=urls.index(target)+1 if target in urls else 0
                        evidence["queries"].append({"query":query,"width":width,"rank":rank,
                                                   "elapsed_ms":round((perf_counter()-start)*1000,1)})
                        assert 1<=rank<=3,(query,width,urls)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                    page.locator("#search").fill("Durable Inbox")
                    page.locator("#search").press("Enter")
                    page.screenshot(path=output/f"search-{width}.png",full_page=True)
                    # Explicit all-site scope switch preserves the current search.
                    page.get_by_role("button",name="搜索全部项目").click()
                    assert page.evaluate("new URL(location.href).searchParams.get('q')")== "Durable Inbox"
                    assert page.evaluate("!new URL(location.href).searchParams.has('project')")
                    assert page.locator(".archive-row .doc-title[href='"+target+"']").first.is_visible()
                    for query,expected in other_queries:
                        page.locator("#search").fill(query)
                        page.locator("#search").press("Enter")
                        page.wait_for_function("q => new URL(location.href).searchParams.get('q')===q",arg=query)
                        urls=page.locator(".archive-row .doc-title").evaluate_all("nodes=>nodes.map(n=>n.getAttribute('href'))")
                        rank=urls.index(expected)+1 if expected in urls else 0
                        evidence["other_queries"].append({"query":query,"width":width,"rank":rank})
                        assert 1<=rank<=3,(query,width,urls)
                    # Existing project/collection links and document pagination continue to work.
                    page.goto(base+"?"+urlencode({"project":"Rook","collection":"Bot 交办与持续执行"}))
                    page.locator(".layout").wait_for(state="visible")
                    assert page.locator(".archive-row .doc-title[href='"+target+"']").first.is_visible()
                    # The root tabs are mutually exclusive: projects do not
                    # contain a duplicate document-update feed.
                    page.goto(base)
                    page.locator(".layout").wait_for(state="visible")
                    assert page.locator(".project-index").count()>0
                    assert page.locator(".recent-index,.archive-row").count()==0
                    page.get_by_role("button",name="最新",exact=True).click()
                    assert page.locator(".project-index").count()==0
                    assert page.locator(".recent-index").is_visible()
                    page.screenshot(path=output/f"recent-{width}.png",full_page=True)
                    evidence["views"].append({"name":"recent","width":width})
                    page.goto(base+"?project=Rook&view=recent&limit=10&sort=updated")
                    page.locator(".layout").wait_for(state="visible")
                    # Derive the expected project/topic identity from the actual
                    # catalog. Documents without collections are independent.
                    data=json.loads(page.locator("#archive-data").text_content())
                    groups={}
                    for topic in data:
                        if topic["project"]!="Rook":
                            continue
                        key=("collection",topic["collection"]) if topic["collection"] else ("document",topic["id"])
                        group=groups.setdefault(key,{"title":topic["collection"] or topic["title"],"updated":"","created":""})
                        group["updated"]=max(group["updated"],topic["updated"] or "")
                        dates=[v["date"] for v in topic["versions"] if v["date"]]
                        if dates:
                            group["created"]=min([group["created"]] + dates) if group["created"] else min(dates)
                    assert len(groups)>10,"fixture must exercise pagination"
                    def check_recent(size,sort):
                        rows=page.locator(".recent-index .recent-line:not(.head)")
                        assert rows.count()==size
                        observed=rows.evaluate_all("nodes=>nodes.map(n=>({title:n.children[0].textContent,group:n.children[1].textContent,date:n.children[2].dateTime,height:n.getBoundingClientRect().height,columns:n.children.length}))")
                        assert all(r["columns"]==3 and r["group"]=="Rook" and 32<=r["height"]<=36 for r in observed),observed
                        stamps=[r["date"] for r in observed]
                        assert stamps==sorted(stamps,reverse=True),observed
                        assert len({(r["title"],r["date"]) for r in observed})==size,observed
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                        return observed
                    first=check_recent(10,"updated")
                    expected_dates=sorted((g["updated"] for g in groups.values()),reverse=True)
                    assert [r["date"] for r in first]==expected_dates[:10]
                    page.get_by_role("button",name="下一页").click()
                    assert page.evaluate("new URL(location.href).searchParams.get('page')")== "2"
                    second=check_recent(min(10,len(groups)-10),"updated")
                    assert [r["date"] for r in second]==expected_dates[10:20]
                    assert not ({(r["title"],r["date"]) for r in first} & {(r["title"],r["date"]) for r in second})
                    page.locator("#recent-limit").select_option("20")
                    assert page.evaluate("new URL(location.href).searchParams.get('limit')")=="20"
                    check_recent(min(20,len(groups)),"updated")
                    page.locator("#recent-sort").select_option("created")
                    assert page.evaluate("new URL(location.href).searchParams.get('sort')")=="created"
                    created=check_recent(min(20,len(groups)),"created")
                    assert [r["date"] for r in created]==sorted((g["created"] for g in groups.values()),reverse=True)[:20]
                    # URL-free reload must honor locally saved preferences.
                    page.goto(base+"?project=Rook&view=recent")
                    page.locator(".layout").wait_for(state="visible")
                    assert page.locator("#recent-limit").input_value()=="20"
                    assert page.locator("#recent-sort").input_value()=="created"
                    check_recent(min(20,len(groups)),"created")
                    page.close()
                static=browser.new_page(java_script_enabled=False,viewport={"width":390,"height":900})
                static.goto(base)
                assert static.locator("#static-archive").is_visible()
                assert static.locator("#static-archive a[href='"+target+"']").count()>0
                static.close()
            finally:
                browser.close()
    finally:
        (output/"evidence.json").write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+"\n")
        server.shutdown()
        server.server_close()
        thread.join()
    print(json.dumps(evidence,ensure_ascii=False))


class DiscoveryTests(unittest.TestCase):
    def test_extract_headings_and_existing_anchors(self):
        result=sections("""<!doctype html><head><title>metadata</title><script>private script</script></head>
        <main><section id="inbox"><h2>Session Queue 与 <code>Durable Inbox</code></h2>
        <p>常驻 <b>Agent</b> 的事件循环。</p><div hidden>secret-hidden</div>
        <div style="display:none">secret-style</div><svg><text>secret-svg</text></svg>
        <a id="to-pages-back-link">返回导航</a><h3 id="phase">Phase 3</h3><p>状态恢复</p></section>
        <h2>未锚定章节</h2><p>正文</p></main>""")
        self.assertEqual(result,[["Session Queue 与 Durable Inbox","inbox","常驻 Agent 的事件循环。"],
                                 ["Phase 3","phase","状态恢复"],["未锚定章节","","正文"]])

    def test_latest_only_and_identity_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,text in [("old","旧版本独有"),("new","新版本正文")]:
                d=root/name
                d.mkdir()
                (d/"index.html").write_text("<h1>文档</h1><p>"+text+"</p>",encoding="utf-8")
            topic={"id":"doc","versions":[{"path":"new"},{"path":"old"}]}
            indexed=search_index(root,[topic])
            self.assertIn("新版本正文",str(indexed))
            self.assertNotIn("旧版本独有",str(indexed))
            self.assertEqual(topic["versions"][0]["path"],"new")

    def test_config_references_checked(self):
        rows=[{"id":"doc","project":"Rook","collection":"Session"}]
        stream={"id":"runtime","title":"Runtime","summary":"Session","collections":["Session"],"topics":[],
                "featured":[{"topic":"doc","role":"设计来源"}]}
        config={"projects":[{"name":"Rook","kind":"engineering","summary":"Runtime","streams":[stream]}],
                "knowledge":[{"id":"runtime","title":"Runtime","summary":"执行","topics":["doc"]}],
                "aliases":{"doc":["Session 恢复"]}}
        self.assertIs(validate_knowledge(config,rows),config)
        stream["featured"][0]["topic"]="missing"
        with self.assertRaises(PagesError):
            validate_knowledge(config,rows)

    def test_escaped_public_text_and_deterministic_homepage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            d=root/"reports"/"example"
            d.mkdir(parents=True)
            (d/"index.html").write_text('<title>报告</title><h2 id="x">Durable Inbox</h2><p>&lt;/script&gt; 事件循环</p>')
            a=render_homepage(root)
            b=render_homepage(root)
            self.assertEqual(a,b)
            m=re.search(rb'<script id="search-data" type="application/json">(.*?)</script>',a,re.S)
            data=json.loads(m.group(1))
            self.assertIn("</script>",str(data))
            self.assertNotIn(b"</script>",m.group(1))


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--site":
        verify_real_site(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        unittest.main()
