<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src __NETWORK__; base-uri 'none'; form-action 'none'">
<title>HybridRSI · 优化历史看板</title>
<style>
:root{--ink:#142e33;--line:#dae3df;--quiet:#516767;--paper:#f5f7f5;--green:#006b57;--amber:#b54e21;--blue:#345eaa;--soft:#e6f3ee}
*{box-sizing:border-box}body{margin:0;font:14px/1.65 "Microsoft YaHei UI","PingFang SC",sans-serif;color:var(--ink);background:var(--paper)}[hidden]{display:none!important}
button,input{font:inherit;color:inherit}button,.open{border-radius:7px;border:1px solid var(--line);background:white;padding:7px 14px;cursor:pointer}button:hover,.open:hover{border-color:var(--green);color:var(--green)}
:focus-visible{outline:3px solid #df8349;outline-offset:3px}.container{width:min(1240px,93vw);margin:auto}header{background:#102f32;color:white}header .container,.flex,.title,.source,.legend,.brand,.tabs{display:flex;align-items:center;justify-content:space-between;gap:12px}header .container{min-height:70px}.brand{font-size:20px;letter-spacing:-.7px}.brand span{font-size:13px;font-weight:400;color:#bbcecb;border-left:1px solid #50736e;padding-left:15px;letter-spacing:.06em}.open{background:#c5f4de;color:#063f38;border:0;font-weight:600;display:inline-flex;align-items:center;gap:9px}.open:hover{background:#e8fff4}.reset{border-color:#466c69;background:none;color:#e4f2ed}.reset:hover{color:white;border-color:#cae8dc}.hero{padding:31px 0 22px}h1,h2,p{margin:0}h1{font-size:31px;letter-spacing:-.04em;line-height:1.32}h2{font-size:17px;line-height:1.45}.sub,.hint,small,footer,.source,.legend{color:var(--quiet);font-size:13px}.sub{margin-top:7px}.right{text-align:right}.badge,.chip{display:inline-block;background:var(--soft);border-radius:5px;color:#065f4c;font-size:12px;padding:3px 8px}.warn{color:#984321;background:#faece1}.chip{margin:0 6px 5px 0;background:#edf1f0;color:#3c5654;overflow-wrap:anywhere}.source{padding-top:5px;justify-content:flex-end}.tabs{justify-content:flex-start;gap:24px;border-bottom:1px solid #d2dcd9;margin-bottom:20px}.tabs button{border:0;border-bottom:3px solid transparent;border-radius:0;padding:6px 0 10px;color:#657875;background:none;font-weight:600;white-space:nowrap}.tabs button[aria-pressed=true]{color:var(--green);border-color:var(--green)}
.grid{display:grid;gap:16px;margin-bottom:16px}.kpi{grid-template-columns:repeat(4,1fr)}.duo{grid-template-columns:minmax(0,1.85fr) minmax(0,1fr)}.panel{background:white;border:1px solid var(--line);border-radius:12px;min-width:0;padding:20px 22px}.kpi .panel{padding:17px 20px}.big{font:600 32px/1.4 "Segoe UI",sans-serif;letter-spacing:-.05em;font-variant-numeric:tabular-nums}.big em{font:14px "Segoe UI";color:var(--quiet);letter-spacing:0}.num,td{font-variant-numeric:tabular-nums}.big .accent{color:var(--amber)}.line{margin:16px 0 10px;height:9px;border-radius:6px;background:#eaf0ee;overflow:hidden;display:flex}.line span{height:100%;display:block}.barrow{margin-top:15px}.barrow .line{height:11px;margin:8px 0}.rowdata{font:600 14px Consolas,monospace}
.legend{flex-wrap:wrap;justify-content:flex-start;gap:6px 16px;margin-top:12px}.legend i{display:inline-block;width:9px;height:9px;border-radius:99px;margin-right:6px}.plot{margin-top:12px;display:flex;flex-direction:column;gap:4px}.summary{padding:11px 0 0;display:grid;gap:9px}.summary .flex{border-top:1px solid #e9eeeb;padding-top:8px}.title{align-items:flex-start}.title small{flex-shrink:0}table{border-collapse:collapse;width:100%;text-align:left}th,td{border-bottom:1px solid #e6ede9;padding:12px 10px}th{font-weight:500;background:#f5f8f6;font-size:12px;color:#526765}td{font-size:13px}tr:last-child td{border-bottom:0}tr.select:hover{background:#f2f8f5;cursor:pointer}.tablewrap{overflow:auto;margin:14px 0 4px}table.data{min-width:660px}.detail{padding:18px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.detail:last-child{border-bottom:0}.detail summary{cursor:pointer;font-weight:600;font-size:15px}.detail p{margin:12px 0 4px;white-space:pre-wrap}.detail b{display:block;color:var(--green);font-size:12px}#index{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px 25px;margin:18px 0}.event{border-top:1px solid #e8eeeb;min-width:0;padding-top:6px}.event .flex{gap:5px;overflow-wrap:anywhere}.event .line{height:4px;margin:6px 0}.event code{color:#687a7d;font-size:12px}.event strong{font:600 15px Consolas,monospace}input[type=search]{padding:6px 10px;max-width:100%;border-radius:6px;border:1px solid var(--line)}footer{padding:20px 0 42px;font-size:12px;display:flex;justify-content:space-between;gap:14px}#alert{margin-top:15px;padding:10px 15px;border-radius:6px}#caption{margin-top:7px}#camp,.right{overflow-wrap:anywhere}.panel+.panel{margin-top:0}#detailRoot .sub{font-size:13px}.fine{font-size:12px}#load{position:absolute;width:1px;height:1px;opacity:0}.open:focus-within{outline:3px solid #ffac65}#all{border:0;padding:0;color:var(--green);font-size:13px}
@media(max-width:940px){.kpi{grid-template-columns:1fr 1fr}.duo{grid-template-columns:1fr}#index{grid-template-columns:1fr 1fr}.hero{align-items:flex-start}.brand span{display:none}}
@media(max-width:630px){.hero,.title{display:block}.right{text-align:left;margin-top:15px}.source{justify-content:flex-start}.hero{padding:21px 0 14px}h1{font-size:25px}.grid{gap:9px;margin-bottom:9px}.panel,.kpi .panel{padding:13px}.kpi small{font-size:11px}.big{font-size:26px}.tabs{margin-bottom:13px}.brand{gap:6px;font-size:17px}.brand svg{width:25px}header .flex{gap:7px}.open,.reset{padding:6px 9px;font-size:12px}.reset{border:0}.open svg{display:none}header .container{min-height:56px}footer{display:block}.legend{font-size:12px}.title small{display:block;margin-top:5px}#index{grid-template-columns:1fr}.hint,.sub{font-size:12px}#filter{margin-top:10px}}
#benefitsMeta .panel,#evoMetrics .panel{display:flex;flex-direction:column;gap:6px}#benefitsMeta .big,#evoMetrics .big{font-size:26px;line-height:1.3}.measure{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:0 0 14px}.measure .panel:first-child{background:#123b38;color:#fff;border-color:#123b38}.measure .panel:first-child small{color:#c0ded5}.measure .panel:nth-child(2) .big,.loss{color:#99471f}.measure .panel:last-child .big{color:#00644e}
.impact{border-top:1px solid var(--line);padding:16px 0 14px;display:grid;gap:14px;grid-template-columns:66px 1.2fr 1.9fr 1fr;align-items:start;line-height:1.65;overflow-wrap:anywhere}.impact:first-child{border-top:0}.impact .rank{font:600 15px Consolas,monospace;color:#46716d;background:#f0f5f2;border-radius:6px;padding:6px;text-align:center}.impact p{margin:2px 0 5px}.impact .tag{text-align:right}.impact strong{font-size:15px;display:block}.impact small{display:block;font-size:12px;margin-top:4px}.impact code{font-family:Consolas,monospace;font-size:13px}.impact .why{grid-column:2/-1;background:var(--paper);padding:11px 16px;font-size:13px;line-height:1.8;border-radius:8px}.impact summary{cursor:pointer;font-weight:600;color:var(--green)}.impact .why b{margin:6px 6px 0 0;display:inline-block}.impact .why p{white-space:pre-wrap}.impact .tag .badge{margin-bottom:4px}.impactTitle{margin-bottom:12px}.impactTitle p{max-width:1000px}.tabs{overflow:auto}.metricsText{font-variant-numeric:tabular-nums}.supNote{margin:0 0 15px;padding:10px 14px;border-left:3px solid #d2a46c;background:#fcf3e8;color:#78512b;font-size:13px}.meter{display:flex;gap:9px;align-items:center;font-size:12px;color:var(--quiet)}.meter i{display:block;height:5px;border-radius:3px;background:#a1bdb4}.meter i:last-child{background:#047460}.metricFoot{margin:14px 0 0}
@media(max-width:820px){.measure{grid-template-columns:1fr}.impact{grid-template-columns:60px 1fr;gap:8px 12px}.impact .tag,.impact .body,.impact .why{grid-column:1/-1;text-align:left}.impact .tag strong{display:inline;margin-left:8px}.tabs{gap:18px}.tabs button{font-size:13px}.impact .why{padding:11px 12px}.measure .panel{padding:14px 16px}#benefitsMeta .big{font-size:23px}}
#liveBar,#requests{border-radius:9px;padding:12px 16px;background:#e7f2ed;margin:0 0 15px;display:flex;align-items:center;flex-wrap:wrap;gap:9px}#liveBar[hidden],#requests[hidden]{display:none}
#requests{background:#fff;border:1px solid var(--line)}#requests .line{height:7px;width:130px;margin:0}#sourceAudit .flex{flex-wrap:wrap}#sourceAudit{margin-top:16px}#fileInfo{overflow-wrap:anywhere}#mode{font-size:13px;color:#bed8cf}
#liveBar button,#toolbar button{font:13px inherit;padding:6px 10px}#toolbar button{color:var(--ink);background:#b6ebd4}button[disabled]{opacity:.45;cursor:default}
#evolution .panel{margin-top:14px}.evoRow{display:grid;grid-template-columns:145px 1fr;gap:12px;padding:12px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.evoRow:last-child{border-bottom:none}.evoRow small{display:block}.evoRow p{margin:3px 0}
#rows pre,details pre{font:13px/1.55 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f7f5;padding:12px;border-radius:6px}
#rows summary{cursor:pointer}#rows details{padding:11px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.pager{margin-top:15px}.evtbtn{padding:0;border:0;background:none;color:var(--green);font-weight:bold}
.mono{font-family:Consolas,monospace;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
#evoMetrics .measure{margin-bottom:8px}.tabs{scrollbar-width:thin}#stamp{overflow-wrap:anywhere}#alert{overflow-wrap:anywhere}
@media(max-width:660px){#mode{display:none}.evoRow{grid-template-columns:1fr;gap:6px}#toolbar button{padding:3px 8px}#liveBar button{font-size:12px}.tabs{gap:16px}.brand{font-size:15px}}
.plot{position:relative;isolation:isolate;margin-top:13px}
.referenceKeys{display:flex;gap:6px 20px;flex-wrap:wrap;align-items:center}
.refKey{display:inline-flex;align-items:center;gap:6px;color:var(--quiet);font-size:12px}
.refKey b{font:600 14px/1.5 Consolas,monospace;color:var(--ref)}
.initial{--ref:#3165a1}.native{--ref:#8054a1}
.refKey i,.refLine{display:block;border-top:2px dashed var(--ref)}
.refKey i{width:21px}
.refKey.initial i,.refLine.initial{border-top-style:solid}
.refLine{position:absolute;width:100%;pointer-events:none;opacity:.85}
.roundChart{--ht:184px;display:grid;grid-template-columns:48px minmax(0,1fr);margin:17px 9px 29px 0}
.roundScale,.roundGrid{height:var(--ht);position:relative}
.roundScale span{position:absolute;right:10px;transform:translateY(-50%);font:12px/1.2 Consolas,monospace;color:#546e6e}
.gridLine{position:absolute;width:100%;border-top:1px dashed #d7e4df}
.gridLine:first-child{border-top:1px solid #b7ccc5}
.roundCol{position:absolute;top:0;height:100%;z-index:1}
.roundCol:hover,.roundCol:focus-within{z-index:2}
.roundTick,.roundPoint,.roundTip{font-size:13px;line-height:1.45;cursor:pointer;border:0;padding:0;background:transparent}
.roundTick,.roundPoint{position:absolute;left:50%;transform:translateX(-50%);width:min(100%,36px)}
.roundTick{top:100%;height:22px}
.roundTick:before{content:"";position:absolute;left:50%;top:0;height:6px;border-left:1px solid #98aca9}
.roundTick.minor:not(:hover):not(:focus-visible):before{visibility:hidden}
.dense .roundPoint:not(:hover):not(:focus-visible):before{border-width:1px;box-shadow:none;width:clamp(4px,70%,9px)}
.dense .roundPoint:hover:before,.dense .roundPoint:focus-visible:before{width:10px}
.roundTick:hover:before,.roundTick:focus-visible:before{height:11px;border-left:2px solid #285b54}
.roundPoint{height:36px;margin-top:-18px}
.roundPoint:before{content:"";display:block;position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:clamp(5px,58%,12px);aspect-ratio:1;border:2px solid white;border-radius:50%;background:var(--outcome);box-shadow:0 0 0 3px color-mix(in srgb,var(--outcome) 15%,transparent);pointer-events:none}
.roundPoint:hover:before,.roundPoint:focus-visible:before{transform:translate(-50%,-50%) scale(1.24)}
.roundTip{display:flex;align-items:center;justify-content:space-between;text-align:left;gap:8px;background:#edf5f2;padding:10px 13px;font-variant-numeric:tabular-nums}
.roundTip>span{display:flex;align-items:baseline;flex-wrap:wrap;gap:3px 16px}
.roundTip>b{white-space:nowrap;color:#006b57}
.roundTip:hover{background:#e0eee8}
.roundHover{position:absolute;z-index:5;pointer-events:none;width:min(100%,238px);background:#112f32;color:#edf9f7;padding:12px 14px;border-radius:10px;box-shadow:0 7px 22px #0d293337;line-height:1.5;font-size:12px}
.hoverHeading,.hoverRow{display:flex;justify-content:space-between;gap:8px;align-items:center}
.hoverHeading b{font-size:14px}
.hoverHeading .chip{margin:0;background:#ffffff1e;color:white}
.hoverFile,.roundHover small{font-size:12px;color:#bccecd;display:block}
.hoverFile{margin:1px 0 8px;overflow-wrap:anywhere;max-height:36px;overflow:hidden}
.hoverRow{padding:2px 0;font-variant-numeric:tabular-nums}
.hoverRow span{color:#d7e6e5}.hoverRow b{font-family:Consolas,monospace;font-size:13px}
.hoverRow .neg{color:#ffc09e}.hoverRow .pos{color:#93e7bd}
.roundHover small{margin-top:7px;border-top:1px solid #ffffff29;padding-top:6px}
.roundChart.empty{--ht:0px}.roundChart.empty .roundGrid{border-top:1px solid var(--line)}
@media(max-width:630px){.roundChart{--ht:156px;grid-template-columns:39px minmax(0,1fr)}.roundTip{font-size:12px}.roundScale span{font-size:11px}.referenceKeys{gap:5px 11px}.refKey{gap:4px}.refKey b{font-size:13px}.refKey i{width:16px}}
.impact .rank{font-size:13px;white-space:nowrap;padding-inline:1px}
.impact.selected{scroll-margin-top:12px;outline:2px solid #16836a;outline-offset:3px;border-radius:6px;background:#f5faf8}
.impact.selected .why{background:#e8f2ee}
.impact .returnChart{margin-left:18px}

</style></head><body>
<header><div class="container"><div class="brand"><svg width="30" height="30" viewBox="0 0 33 30" aria-hidden="true"><path d="M2 27V4l14 14L30 4v23" fill="none" stroke="#86deca" stroke-width="4"/><path d="M10 24l6-6 6 6" stroke="#f0a968" fill="none" stroke-width="4"/></svg><strong>HybridRSI</strong><span>优化历史看板</span></div><div id="toolbar" class="flex"><span id="mode">离线完整报告</span></div></div></header>
<div class="container">
<div id="alert" class="warn" role="alert" hidden></div>
<div class="hero flex"><div><h1 id="camp"></h1><p id="meta" class="sub"></p></div><div class="right"><div class="badge warn" id="kind"></div><div class="source" id="stamp"></div></div></div>
<div id="liveBar" hidden></div><div id="requests" hidden></div><div class="tabs"><button data-ref="overview" aria-pressed="true">实验总览</button><button data-ref="benefits" aria-pressed="false">方案与收益</button><button data-ref="evolution" aria-pressed="false">RSI 自身演进</button><button data-ref="reviews" aria-pressed="false">逐轮复盘</button><button data-ref="sources" aria-pressed="false">事件索引</button><button data-ref="evidence">证据明细</button></div>
<main id="benefits" hidden><div id="benefitsMeta"></div><div id="benefitsList"></div></main><main id="overview">
<div class="grid kpi" id="kpis"></div>
<div class="grid duo">
<section class="panel"><div class="title"><h2>各轮优化后的 TPOT</h2><small id="npoint"></small></div><div class="legend" id="roles"></div><div id="plot" class="plot"></div><div class="hint fine" id="caption">横轴按优化轮次从早到晚排列。悬浮查看收益，点击圆点或刻度查看方案。</div></section>
<section class="panel"><div class="title"><h2>原生与候选基线</h2><small id="targetstate"></small></div><div id="compare"></div></section>
</div>
<div class="grid duo">
<section class="panel"><div class="flex"><h2>优化轮次</h2><button id="all">查看复盘 ↗</button></div><div id="table" class="tablewrap"></div><p class="hint fine">只有通过性能核验的轮次才展示收益。未完成、证据缺失和无收益分别处理。</p></section>
<section class="panel"><div class="title"><h2>设备机时</h2><small>按快照账本</small></div><div id="budget"></div></section></div>
</main>
<main id="evolution" hidden><div id="evoMetrics"></div><div id="evoDetail"></div></main><main class="panel" id="reviews" hidden><h2>逐轮复盘</h2><p class="sub">展开轮次查看假设、变更和已记录的经验。原始证据的敏感字段已隐去。</p><div id="detailRoot"></div></main>
<main class="panel" id="sources" hidden><div class="title"><div><h2>事件索引</h2><p class="sub" id="count"></p></div><input type="search" id="filter" aria-label="筛选事件" placeholder="筛选事件类型"></div><div id="index"></div><p id="fileInfo" class="hint"></p></main>
<main id="evidence" class="panel" hidden>
<div class="title"><h2>事件明细</h2><input id="find" type="search" placeholder="类型、版本、轮次或关键字"></div>
<p class="hint" id="range"></p><div id="rows"></div><div class="flex pager"><button id="prev">上一页</button><button id="next">下一页</button></div></main><footer><span>报告数据按截止序号核对。筛选仅改变当前视图，敏感原文不展示。</span><span>HYBRIDRSI　/　实验记录 · 01</span></footer></div>
<script id="sample" type="application/json">__DATA__</script><script>
'use strict'
const $=id=>document.getElementById(id)
const str=v=>typeof v==="string"?v.slice(0,1700):typeof v==="number"?String(v):'—'
const num=v=>typeof v==='number'&&Number.isFinite(v)
const fmt=(v,k=2)=>num(v)?v.toFixed(k):'—'
const hours=s=>num(s)?(s<60?fmt(s,1)+' 秒':s<3600?fmt(s/60,1)+' 分钟':fmt(s/3600)+' 小时'):'—'
const pct=x=>num(x)?fmt(x*100,1)+'%':'—'
const date=v=>typeof v==='string'&&!Number.isNaN(Date.parse(v))?new Date(v).toLocaleString('zh-CN',{hour12:false}):'—'
function el(tag,t,cls){let x=document.createElement(tag);if(t!=null)x.textContent=str(t);if(cls)x.className=cls;return x}
function add(x,...ys){x.append(...ys);return x}
function row(a,b){return add(el('div',null,'flex'),el('span',a,'hint'),el('b',b,'rowdata'))}
function bar(w,c){let p=el('div',null,'line'),s=el('span');s.style.width=Math.max(0,Math.min(100,w||0))+'%';s.style.background=c;return add(p,s)}
const labels=new Map(Object.entries({deferred:'保留复评',ttft_rejected:'TTFT 未通过',provisional:'待资格',rejected_static:'静态审查拒绝',rejected:'未通过',running:'运行中',queued:'排队',cancelled:'已取消',promoted:'已晋级',paused:'已暂停',measuring:'测量中',blocked:'待核对',done:'已完成',failed:'失败',ready:'就绪',reached:'已达标'}))
const status=k=>labels.get(k)||str(k)
const topics=new Map(Object.entries({checkpoint_asset:'检查点制品',request:'请求',rank_audit:'逐卡审计',code_commit:'代码提交',activation_anomaly:'激活异常',hot_event:'热切换事件',lease_attempt:'租约尝试',reservation:'资源预约',controller_event:'控制器事件',arm:'测量单元',engineering_note:'工程记录',benchmark:'性能测量',reference_case:'精度参考',component_check:'组件核对',trial_group:'实验组',agent_usage:'Agent 用量',snapshot:'快照',strategy_source:'策略源码',recorded_report:'存档报告',activation_diagnostic:'激活诊断',baseline_comparison:'基准对照',checkpoint:'检查点',proposal:'外环提案',implementation:'内环实现',experiment_summary:'轮次总结',policy_check:'策略检查',candidate:'候选版本',board_event:'状态板事件',stage_intent:'准备意图',staged:'已准备',decision:'判决',lesson:'优化经验'}))
let counts={}
function activate(id){for(let b of document.querySelectorAll('[data-ref]')){let on=b.dataset.ref===id;b.setAttribute('aria-pressed',String(on));$(b.dataset.ref).hidden=!on}}
document.querySelectorAll('[data-ref]').forEach(b=>b.onclick=()=>activate(b.dataset.ref))
$('all').onclick=()=>activate('reviews')
function metric(a,v,u,b){let m=el('div',null,'panel');add(m,el('div',a,'hint'),add(el('div',v,'big'),el('em',' '+u)),el('small',b));$('kpis').append(m)}
// Each tick belongs to a proposal, including those without a valid result.
const outcomes={
 accepted:['接受','#00765e'],deferred:['保留复评','#835596'],discarded:['丢弃','#c64e29'],pending:['待判决','#687b92']
}
let selectedRound=null
function openProposal(number){
 const item=$('proposal-'+number)
 if(!item)return
 selectedRound=number
 activate('benefits')
 for(const node of document.querySelectorAll('.impact.selected'))node.classList.remove('selected')
 item.classList.add('selected')
 item.querySelector('details').open=true
 item.focus({preventScroll:true})
 item.scrollIntoView({block:item.offsetHeight>innerHeight?'start':'center'})
}
function pointForRound(row){
 const d=row.data, n=Number(row.round_id)
 const outcome=d.status==='deferred'?'deferred':d.promoted===true||d.status==='promoted'?'accepted':d.promoted===false||d.status==='rejected'?'discarded':'pending'
 const value=d.candidate_ms??d.comparison?.b?.tpot_ms
 const measured=d.performance_verified===true&&num(value)&&value>0
 const phase=d.comparison?.phase==='quick_reject'?'4 条快筛淘汰':d.comparison?.phase==='adaptive'?'分级判决':(d.comparison?.phase||d.phase)==='screen'?'初筛':measured?'正式确认':'未完成测量'
 let reason=d.status==='rejected_static'?'未上板':d.status==='paused'?'已暂停':d.status==='running'?'测量中':'无有效计时'
 if(measured)reason=outcomes[outcome][0]
 return {n,outcome,value:measured?value:null,reason,phase}
}
function draw(rounds,reference){
 const points=rounds.map(pointForRound),measured=points.filter(p=>p.value!==null)
 const initial=reference.mk?.verified===false?null:reference.mk?.tpot_ms
 const native=reference.native?.verified===false?null:reference.native?.tpot_ms
 const refs=[
  {key:'initial',name:'C0 初始',value:initial},
  {key:'native',name:'原生基线',value:native}
 ].filter(r=>num(r.value)&&r.value>0)
 const parent=$('plot'),roles=$('roles')
 const active=parent.querySelector('button:focus')
 const wasPinned=active?.classList.contains('roundPoint')
 const focusRound=active?.dataset.round
 roles.replaceChildren();parent.replaceChildren()
 $('npoint').textContent=measured.length+' / '+points.length+' 轮有实测 · ms/token'
 for(const [key,[name,color]] of Object.entries(outcomes)){
  if(key==='pending'&&!measured.some(p=>p.outcome===key))continue
  const count=measured.filter(p=>p.outcome===key).length
  const dot=el('i');dot.style.background=color
  roles.append(add(el('span'),dot,document.createTextNode(name+' '+count)))
 }
 const keys=el('div',null,'referenceKeys')
 for(const ref of refs){
  keys.append(add(el('span',null,'refKey '+ref.key),el('i'),el('span',ref.name),el('b',fmt(ref.value,3))))
 }
 if(refs.length)parent.append(keys)
 const values=measured.concat(refs).map(p=>p.value)
 if(!values.length&&!points.length){parent.append(el('p','等待首轮优化结果','hint'));return}
 const chart=el('div',null,'roundChart'),scale=el('div',null,'roundScale')
 const grid=el('div',null,'roundGrid')
 grid.setAttribute('role','group')
 grid.setAttribute('aria-label','横轴为优化轮次，纵轴为候选 TPOT，单位为毫秒每 token')
 const hover=el('div',null,'roundHover')
 hover.hidden=true
 hover.setAttribute('role','tooltip')
 const tip=el('button',null,'roundTip')
 let low,high
 if(values.length){
  const min=values.reduce((a,b)=>Math.min(a,b)),max=values.reduce((a,b)=>Math.max(a,b))
  const raw=Math.max(max-min,max*.022)/4,base=10**Math.floor(Math.log10(raw))
  const step=[1,2,2.5,5,10].map(x=>x*base).find(x=>x>=raw)||raw
  low=Math.max(0,Math.floor(min/step-0.25)*step)
  high=Math.ceil(max/step+0.25)*step
  const lines=Math.round((high-low)/step)
  for(let i=0;i<=lines;i++){
   const value=low+i*step,top=(lines-i)*100/lines+'%'
   let line=el('div',null,'gridLine'),label=el('span',fmt(value,Math.max(0,Math.min(5,Math.ceil(-Math.log10(step))+1))))
   line.style.top=label.style.top=top;scale.append(label);grid.append(line)
  }
  for(const ref of refs){
   const line=el('div',null,'refLine '+ref.key)
   line.style.top=(high-ref.value)/(high-low)*100+'%'
   line.setAttribute('aria-label',ref.name+' '+fmt(ref.value,3)+' ms/token')
   grid.append(line)
  }
 }else chart.classList.add('empty')
 if(!measured.length){
  parent.append(el('p',points.length?'暂无有效的候选测量，点击横轴标记可查看对应方案。':'等待首轮优化结果','hint'))
  tip.hidden=true
 }
 function gain(d,p){
  return range(d.comparison?.a?.tpot_ms,p.value)??d.gain
 }
 function show(p){
  const d=p.data
  const summary='第 '+p.n+' 轮 · '+p.reason+(p.value===null?'':'　'+fmt(p.value,3)+' ms/token')
  const info=el('span',summary)
  if(p.value!==null&&num(gain(d,p)))info.append(el('b','本轮收益 '+rate(gain(d,p)),gain(d,p)<0?'loss':''))
  tip.hidden=false
  tip.replaceChildren(info,el('b','查看方案 ↗'))
  tip.onclick=()=>openProposal(p.n)
 }
 function inspect(p,button){
  show(p)
  const d=p.data,compare=d.comparison
  const heading=add(el('div',null,'hoverHeading'),el('b','第 '+p.n+' 轮 · '+p.phase),el('span',p.reason,'chip'))
  hover.replaceChildren(heading)
  if(d.file)hover.append(el('span',str(d.file),'hoverFile'))
  const detail=(key,value,cls)=>hover.append(add(el('div',null,'hoverRow'),el('span',key),el('b',value,cls)))
  if(p.value!==null){
   const x=gain(d,p)
   detail('候选 TPOT',fmt(p.value,3)+' ms/token')
   if(num(compare?.a?.tpot_ms))detail('同组现任',fmt(compare.a.tpot_ms,3)+' ms/token')
   detail('本轮收益',rate(x),num(x)?(x<0?'neg':'pos'):'')
   for(const ref of refs)detail('相对 '+ref.name,rate(range(ref.value,p.value)))
   if(num(compare?.b?.ttft_ms))detail('候选 TTFT',fmt(compare.b.ttft_ms,2)+' ms')
  }
  hover.append(el('small','点击查看该轮方案与判决'))
  hover.hidden=false
  const anchor=button.getBoundingClientRect(),bounds=parent.getBoundingClientRect()
  const x=anchor.left+anchor.width/2-bounds.left,y=anchor.top+anchor.height/2-bounds.top
  const w=hover.offsetWidth,h=hover.offsetHeight,space=bounds.width-x-w-15
  let left=space>=0?x+15:x>=w+15?x-w-15:Math.max(0,Math.min(bounds.width-w,x-w/2))
  let top=Math.min(Math.max(0,y-h/2),bounds.height-h)
  if(x>left-12&&x<left+w+12)top=y<bounds.height/2?y+17:y-h-17
  hover.style.left=left+'px'
  hover.style.top=top+'px'
 }
 function bind(button,p){
  button.dataset.round=p.n
  button.onclick=()=>{hover.hidden=true;openProposal(p.n)}
  button.onmouseenter=button.onfocus=()=>inspect(p,button)
  button.onmouseleave=button.onblur=()=>{hover.hidden=true}
  button.onkeydown=e=>{if(e.key==='Escape')hover.hidden=true}
 }
 // Scale all rounds into the available plot, keeping unmeasured rounds as gaps.
 const step=100/Math.max(1,points.length)
 const tickStride=Math.max(1,Math.ceil(points.length/18))
 grid.classList.toggle('dense',points.length>32)
 for(const [i,p] of points.entries()){
  const col=el('div',null,'roundCol')
  col.style.left=(i*step)+'%';col.style.width=step+'%'
  p.data=rounds[i].data
  const label='第 '+p.n+' 轮，'+p.reason
  const tick=el('button',null,'roundTick')
  if(i%tickStride!==0)tick.classList.add('minor')
  tick.setAttribute('aria-label',label+'，查看优化方案')
  bind(tick,p)
  if(p.value!==null){
   const color=outcomes[p.outcome][1],pin=el('button',null,'roundPoint')
   pin.style.top=(high-p.value)/(high-low)*100+'%'
   pin.style.setProperty('--outcome',color)
   pin.dataset.outcome=p.outcome
   pin.setAttribute('aria-label',label+'，'+p.phase+'，TPOT '+fmt(p.value,3)+' ms/token，本轮收益 '+rate(gain(p.data,p))+'，查看优化方案')
   bind(pin,p)
   tick.tabIndex=-1
   col.append(pin)
  }
  col.append(tick);grid.append(col)
 }
 if(measured.length)show(measured.find(p=>p.n===selectedRound)||measured.at(-1))
 add(chart,scale,grid)
 parent.append(chart,hover,tip)
 if(focusRound){
  const target=grid.querySelector((wasPinned?'.roundPoint':'.roundTick')+'[data-round="'+focusRound+'"]')
  if(target)target.focus({preventScroll:true})
 }
}
function review(rec,i){
 const d=rec.data,det=el('details',null,'detail'),id=str(rec.round_id)
 det.open=i===0
 let header=el('summary','第 '+(Number(id)||id)+' 轮　'+str(d.file)+'　·　'+status(d.status))
 det.append(header)
 det.append(el('p',date(rec.at)+'　｜　尝试 '+str(d.attempt_count)+' 次　｜　机时 '+hours(d.lease_seconds),'sub'))
 if(Array.isArray(d.issue_codes))for(let tag of d.issue_codes)det.append(el('span',tag,'chip'))
 if(num(d.threshold_bp)){
  det.append(row('收益门槛',rate(d.threshold_bp/10000)),row('执行与风险',(scopeLabels.get(d.mode)||'待核对')+' · '+(scopeLabels.get(d.risk)||'风险待核对')))
  if(Array.isArray(d.gains))det.append(row('各对收益',d.gains.map(rate).join(' / ')))
  if(num(d.baseline))det.append(row('原生 TTFT 上限',fmt(d.baseline*1.1,2)+' ms'))
  if(d.direction_warning)det.append(el('p','配对方向不一致，保留全部样本供复核。','hint'))
 }
 for(let [field,label] of [['hypothesis','优化假设'],['actual_change','实施修改'],['decision_reason','判决依据'],['lesson','经验']])if(typeof d[field]==='string'&&d[field])det.append(add(el('p'),el('b',label),document.createTextNode(str(d[field]))))
 if(!d.lesson)det.append(el('p','此快照未记录该轮的最终经验。','hint'))
 $('detailRoot').append(det)
 return det
}
function index(){
 let all=Object.entries(counts).sort((a,b)=>b[1]-a[1]),max=all[0]?.[1]||1,query=$('filter').value.trim().toLowerCase()
 $('index').replaceChildren()
 for(let [key,n] of all){let name=topics.get(key)||key
 if(!(key+name).toLowerCase().includes(query))continue
 let box=el('div',null,'event')
 add(box,add(el('div',null,'flex'),el('span',name),el('strong',String(n))),el('code',key),bar(n/max*100,'#308575'))
 box.tabIndex=0;box.style.cursor='pointer';box.onclick=()=>browse(key);box.onkeydown=e=>{if(e.key==='Enter')browse(key)};$('index').append(box)}
 if(!$('index').children.length)$('index').textContent='未找到匹配的事件'
}
$('filter').oninput=index
for(let [k,v] of Object.entries({resuming:'恢复中',interrupting:'正在中止',pausing:'暂停中',stopping:'停止中',stopped:'已停止',undecided:'未判决',unconfirmed:'待核对'}))labels.set(k,v)
const data=JSON.parse($('sample').textContent)
let page=0,live=false,filterType=''
const select=k=>data.rows.filter(r=>r.type===k)
const latest=k=>select(k).at(-1)?.data||{}
const range=(a,b)=>num(a)&&a>0&&num(b)&&b>0?1-b/a:null
const rate=v=>num(v)?(v>0?'+':'')+fmt(100*v,2)+'%':'—'
const short=v=>typeof v==='string'?v.slice(0,12):'—'
function browse(type){
 filterType=type;page=0;$('find').value=type;activate('evidence');listRows()
}
function listRows(){
 let q=$('find').value.trim().toLowerCase()
 let found=filterType?select(filterType):q?data.rows.filter(r=>JSON.stringify(r).toLowerCase().includes(q)):data.rows
 const n=24
 page=Math.min(page,Math.max(0,Math.ceil(found.length/n)-1))
 $('rows').replaceChildren();$('range').textContent=found.length+' 条记录 · 第 '+(page+1)+' / '+Math.max(1,Math.ceil(found.length/n))+' 页'
 $('prev').disabled=page===0;$('next').disabled=(page+1)*n>=found.length
 for(let r of found.slice(page*n,page*n+n)){
  let box=el('details')
  add(box,el('summary','#'+r.seq+'　'+date(r.at)+'　'+(topics.get(r.type)||r.type)+(r.round_id?' · '+r.round_id:'')+(r.restricted?'　· 已筛除敏感或非展示字段':'')),el('pre',JSON.stringify(r,null,2)))
  $('rows').append(box)
 }
}
$('prev').onclick=()=>{if(page)page--;listRows()}
$('next').onclick=()=>{page++;listRows()}
$('find').oninput=()=>{page=0;filterType='';listRows()}
function block(title,sub){
 return add(el('section',null,'panel'),el('h2',title),el('p',sub,'sub'))
}
function tile(title,number,note){
 return add(el('section',null,'panel'),el('small',title),el('strong',number,'big'),el('small',note))
}
function disclosure(title,obj){
 return add(el('details',null,'detail'),el('summary',title),el('pre',JSON.stringify(obj,null,2)))
}
// Human-authored descriptions are separate events. Never overwrite scores or receipts.
const scopeLabels=new Map(Object.entries({
 target:'主模型',draft:'草稿模型',host:'主机端',prefill:'预填充',sampling:'采样',
 communication:'通信',operator:'设备算子',runtime:'运行时',fusion:'算子融合',
 cold:'冷启动',resident:'常驻',low:'低风险',medium:'中风险',high:'高风险'
}))
function chineseText(v){
 return typeof v==='string'&&/[\u3400-\u9fff]/u.test(v)?v:''
}
function benefitCopy(record,translations){
 const d=record.data
 const match=translations.find(t=>
  (record.digest&&t.source_digest===record.digest)||
  (d.proposal_id&&t.proposal_id===d.proposal_id)||
  (d.commit&&t.commit===d.commit)||
  (d.actual_change&&t.why===d.actual_change&&!d.actual_change.startsWith('ref-')))||{}
 const words=(key)=>chineseText(match[key])||chineseText(d[key])
 const reason={
  rejected_static:'静态审查未通过，未进入实机测试。',
  deferred:'本轮未达到接纳条件，已保留供后续复评。',
  ttft_rejected:'首字延迟超过允许上限，未予接纳。',
  rejected:d.comparison?.phase==='quick_reject'?'短、长两组均出现明显退化，快筛提前结束。':
           num(d.gain)&&d.gain<=0?'同机对照未取得正收益，保留当前版本。':'本轮未通过验收。',
  provisional:'性能对照已通过，等待资格验收。',promoted:'性能和资格验收均通过，已更新当前最佳版本。',
  running:'正在验证，完成判决后更新收益。',paused:'本轮已暂停，未形成最终判决。'
 }
 const file=typeof d.file==='string'&&!d.file.startsWith('ref-')?d.file:''
 const scope=scopeLabels.get(d.scope)||scopeLabels.get(match.scope)||chineseText(d.scope)||
             (file.startsWith('ops/')?'设备算子':file.startsWith('mk/')?'主模型':'推理链路')
 return {...record,data:{...d,file,scope,
  caption:chineseText(match.explanation)||scope+'优化',
  actual_change:words('actual_change')||words('hypothesis')||
                (file?'调整'+scope+'实现，原始变更见关联事件。':'本轮未记录改动详情。'),
  hypothesis:words('hypothesis'),
  decision_reason:words('decision_reason')||reason[d.status]||(d.promoted?reason.promoted:''),
  lesson:words('lesson')}}
}
function benefitGain(value){
 return !num(value)?'暂无有效计时':value===0?'TPOT 持平':
        '每词元耗时（TPOT）'+(value>0?'降低 ':'增加 ')+rate(Math.abs(value)).replace(/^\+/,'')
}
function roundsView(rounds,state){
 const translations=select('proposal_zh').map(row=>row.data).reverse()
 const pending=select('proposal_active').filter(r=>r.round_id&&
    !rounds.some(x=>Number(x.round_id)===Number(r.round_id)))
 const display=new Map([...rounds,...pending].map(r=>[Number(r.round_id),benefitCopy(r,translations)]))
 rounds=[...display.values()].sort((a,b)=>Number(a.round_id)-Number(b.round_id))

 const wins=rounds.filter(r=>r.data.promoted===true&&r.data.performance_verified===true)
 let last=[...rounds].reverse().find(r=>r.data.performance_verified&&num(r.data.gain))
 let cards=add(el('div',null,'measure'),
  tile('正式晋级',wins.length+' 项','以已核验且已提交的判决为准'),
  tile('最近一次有效收益',last?rate(last.data.gain):'暂无对照',last?'第 '+Number(last.round_id)+' 轮 · '+(last.data.comparison?.phase==='screen'?'同机初筛':'同机对照'):'等待有效计时'),
  tile('当前最佳版本',short(state.best_version),'完整版本可在证据明细核对'))
 $('benefitsMeta').replaceChildren(cards)
 let panel=block('每轮改了什么，带来多少收益','收益 = 1 − 候选耗时 / 同组对照耗时。负值表示变慢。不同轮次的百分比不能相加。')
 let list=el('div')
 panel.append(list)
 const table=el('table',null,'data'),head=el('tr'),body=el('tbody')
 for(let title of ['轮次','修改位置','判决状态','尝试','机时','有效收益'])head.append(el('th',title))
 add(table,add(el('thead'),head),body)
 $('detailRoot').replaceChildren()
 rounds.forEach((r,i)=>{
  let d=r.data,entry=review(r,i),tr=el('tr',null,'select'),score=d.performance_verified===true?d.gain:null
  for(let cell of [str(r.round_id),str(d.file),status(d.status),str(d.attempt_count),hours(d.lease_seconds),rate(score)])tr.append(el('td',cell))
  tr.onclick=()=>{activate('reviews');entry.open=true;entry.scrollIntoView({block:'center'})}
  body.append(tr)
  let x=el('div',null,'impact'),who=el('div'),tag=el('div',null,'tag'),mid=el('div',null,'body')
  const n=Number(r.round_id)
  x.id='proposal-'+n;x.tabIndex=-1;x.setAttribute('aria-label','第 '+n+' 轮优化方案')
  if(n===selectedRound)x.classList.add('selected')
  add(who,el('strong',d.caption),el('small',d.scope),el('small',short(d.commit),'mono'))
  if(d.file){
   const basename=d.file.split('/').pop()
   who.append(el('small',basename.length>38?'…'+basename.slice(-32):basename,'mono'))
  }
  add(mid,el('p',d.actual_change||d.hypothesis||'未记录实现描述'),el('small','尝试 '+str(d.attempt_count)+' 次'+(num(d.lease_seconds)?'　·　占机 '+hours(d.lease_seconds):'')))
  add(tag,el('span',d.status==='running'?(live?'验证中':'报告时验证中'):d.status==='paused'?'当时已暂停':status(d.status),'badge '+(d.promoted?'':'warn')),el('strong',d.status==='running'?'等待判决':d.comparison?.phase==='quick_reject'?'快筛淘汰':benefitGain(score),score<0?'loss':''),el('small',d.promoted?'已晋级':d.comparison?.phase==='screen'?'仅初筛':''))
  let det=el('details',null,'why');det.append(el('summary','假设、判决和证据'))
  if(d.hypothesis)det.append(add(el('p'),el('b','优化动机　'),document.createTextNode(d.hypothesis)))
  const files=[...new Set([d.file,...(d.files||[])].filter(name=>typeof name==='string'&&name&&!name.startsWith('ref-')))]
  if(files.length)det.append(el('p','改动文件 · '+files.join('、')))
  if(d.comparison?.a&&d.comparison.b){
   det.append(el('b',d.comparison.phase==='quick_reject'?'4 条快筛 · 未做正式判决对照':d.comparison.phase==='screen'?'同机初筛 · 现任 → 候选':d.comparison.phase==='adaptive'?'同机配对 · 现任均值 → 候选均值':'正式确认 · 现任均值 → 候选均值'))
   for(let k of ['tpot_ms','ttft_ms']){
    let a=d.comparison.a[k],b=d.comparison.b[k]
    det.append(el('p',(k==='tpot_ms'?'每词元耗时（TPOT）':'首字延迟（TTFT）')+'　'+fmt(a,3)+' → '+fmt(b,3)+' 毫秒　收益 '+rate(range(a,b))))
   }
   det.open=true
  }
  if(d.decision_reason)det.append(add(el('p'),el('b','判决依据　'),document.createTextNode(d.decision_reason)))
  if(d.lesson)det.append(add(el('p'),el('b','复盘　'),document.createTextNode(d.lesson)))
  let more=el('button','查看关联事件','evtbtn')
  more.onclick=()=>{filterType='';$('find').value='"round_id":"'+r.round_id+'"';page=0;activate('evidence');listRows()}
  if(n===selectedRound)det.open=true
  let back=el('button','返回轮次图','evtbtn returnChart')
  back.onclick=()=>{
   activate('overview')
   const tick=document.querySelector('.roundTick[data-round="'+n+'"]')
   if(tick){tick.focus({preventScroll:true});tick.scrollIntoView({block:'center',inline:'nearest'})}
  }
  det.append(more,back)
  list.prepend(add(x,el('span','第'+n+'轮','rank'),who,mid,tag,det))
 })
 if(!rounds.length)list.append(el('p','暂无轮次摘要'))
 $('benefitsList').replaceChildren(panel)
 $('table').replaceChildren(rounds.length?table:el('p','暂无轮次摘要'))
 let steps=block('最佳版本变化','只列正式晋级和回退。初筛不进入最佳版本曲线。')
 if(!wins.length)steps.append(el('p','暂无经确认的引擎晋级记录。'))
 for(let w of wins)steps.append(row('第 '+w.round_id+' 轮 · '+short(w.data.commit),rate(w.data.gain)))
 for(let w of select('engine_rollback'))steps.append(row('回退 · '+w.round_id,short(w.data.best_after)))
 $('benefitsList').append(steps)
}
function evolution(){
 let history=data.rows.filter(q=>/^(evolution_|policy_|strategy_|framework_)/.test(q.type))
 let changes=history.filter(q=>q.type==='evolution_evaluated'),latestChange=changes.at(-1)?.data
 const actual=history.filter(r=>r.type==='policy_applied'&&r.data.executed),votes=select('policy_vote')
 const active=history.filter(r=>['evolution_activated','evolution_rolled_back'].includes(r.type)).at(-1)?.data
 const stats=x=>Array.isArray(x)&&x.length&&x.every(v=>num(v)&&v>0)?x.reduce((a,v)=>a+v,0)/x.length:null
 let left=stats(latestChange?.baseline),right=stats(latestChange?.trial)
 const panels=add(el('div',null,'measure'),
   tile('已激活的版本',short(active?.active_version),active?.component==='switch_policy'?'热更新策略':active?.component||'无已核实的激活记录'),
   tile('建议 / 执行回执',votes.length+' / '+actual.length,'只有运行时回执能证明已执行'),
   tile('最近一组耗时收益',rate(range(left,right)),latestChange?.timing_scope==='switch_1k_audit'?'含热切换、1K 试跑和审计':'按对照试验口径统计'))
 $('evoMetrics').replaceChildren(panels)
 let detail=$('evoDetail')
 detail.replaceChildren()
 for(let r of changes.slice().reverse()){
  let d=r.data,a=stats(d.baseline),b=stats(d.trial),key=d.evolution_id
  let decision=history.filter(q=>q.type==='evolution_decided'&&q.data.evolution_id===key).at(-1)?.data
  let panel=block(d.timing_scope==='switch_1k_audit'?'热切换、1K 试跑与审计总耗时':str(d.metric),d.timing_scope==='switch_1k_audit'?'每次取各卡耗时最大值，再对各组求均值。该指标不能用作纯切换耗时或模型 TPOT。':'仅比较相同条件的策略样本。')
  if(a&&b){
   for(let [label,m,samples,tone] of [['对照',a,d.baseline,'#567279'],['候选',b,d.trial,'#007c62']]){
    let unit=d.metric?.endsWith('_seconds')?' 秒':''
    add(panel,row(label+' · '+samples.length+' 次',fmt(m)+unit),bar(m/Math.max(a,b)*100,tone),el('p',samples.map(t=>fmt(t,3)).join('　'),'hint mono'))
   }
   panel.append(row('节省比例',rate(range(a,b))))
  }
  let v=decision?.verdict
  if(v)panel.append(row('判决',v.promote?'策略通过':'策略未通过'))
  if(Array.isArray(v?.interval))panel.append(row('收益区间',v.interval.map(rate).join(' ～ ')))
  if(decision?.engine_changed===false)panel.append(el('p','该判决未改变引擎版本。','badge'))
  detail.append(panel)
 }
 const runs=data.rows.filter(r=>['batch_planned','batch_settled','native_anchor','qualification_proof','search_phase','candidate_withdrawn','phase_review','adaptive_fault'].includes(r.type))
 if(runs.length){
  const box=block('分级验收与保留池','共用开销按预约只计一次。保留项未晋级，重基复评须重新验证。')
  const labels={batch_planned:'批次预算',batch_settled:'实际机时',native_anchor:'原生基线',qualification_proof:'专项证据',search_phase:'搜索阶段',candidate_withdrawn:'迁移归档',phase_review:'阶段复核',adaptive_fault:'异常处置'}
  for(const r of runs.slice().reverse())box.append(disclosure('第 '+(r.round_id||'—')+' 轮 · '+labels[r.type],r.data))
  detail.append(box)
 }
 const analysis=data.rows.filter(r=>['advice_produced','prediction_sealed','proposal_selected','prediction_evaluated','switch_verified','switch_reverted'].includes(r.type))
 if(analysis.length){
  const box=block('整图建议与实测回填','模拟器只提供参考，预测不能替代独立核验。缺少时序时不估算收益。')
  for(const r of analysis)box.append(disclosure('第 '+(r.round_id||'—')+' 轮 · '+r.type,r.data))
  detail.append(box)
 }
 const timings=data.rows.filter(r=>r.type==='validation_timing')
 if(timings.length){
  const box=block('验证阶段用时','每轮按实测请求汇总，机池排队与独立资格验证另计。激活包括冷启动或切换，首次请求包含组图。')
  const mins=x=>num(x)?(x/60).toFixed(2)+' 分':'—'
  for(const event of timings.slice(-12).reverse()){
   const d=event.data
   const summary=['第 '+event.round_id+' 轮',d.mode==='cold'?'冷启动':'常驻',
       '独立精度 '+d.checks+' 次','复用 '+d.reuse_count+' 次',
       '激活 '+mins(d.activation_seconds),'精度 '+mins(d.precision_seconds),
       '准备与预热 '+mins(d.client_setup_seconds+d.warmup_seconds),
       '计时 '+mins(d.measurement_seconds),'收尾 '+mins(d.cleanup_seconds)].join(' · ')
   box.append(disclosure(summary,d))
  }
  detail.append(box)
 }
 let timeline=block('版本与应用记录','区分源码、回放、判决、激活、实际执行和回退。缺少回执的动作不推定为已执行。')
 const types={strategy_source:'策略源码摘要',evolution_proposed:'提出修改',evolution_observed:'调度实测',evolution_scheduled:'调度试行',evolution_repaired:'故障修复',framework_validation:'框架验收',evolution_evaluated:'对照评估',evolution_decided:'策略判决',evolution_activated:'确认激活',evolution_rolled_back:'已回退',policy_check:'兼容检查',policy_vote:'策略建议',policy_applied:'执行回执'}
 if(!history.length)timeline.append(el('p','仅有模型记录，尚未导入框架或策略证据。'))
 for(let r of history){
  const d=r.data,k=r.type
  let left=el('div'),right=el('div'),summary=types[k]||k
  add(left,el('b',summary),el('small',r.round_id?'第 '+r.round_id+' 轮':'事件 #'+r.seq))
  let ver=d.active_version||d.version||d.candidate_version||d.source_sha256||d.vote?.sha
  let name=d.component==='switch_policy'?'热更新策略':d.component==='validation_scheduler'?'验证调度':(d.component||'策略')
  if(d.parent_version&&d.candidate_version) name+='　'+short(d.parent_version)+' → '+short(d.candidate_version)
  else if(ver)name+='　'+short(ver)
  right.append(el('strong',name,'mono'))
  if(d.hypothesis)right.append(el('p',d.hypothesis))
  if(d.component==='validation_scheduler'){
   if(d.why)right.append(el('p',d.why))
   if(d.actual_change)right.append(el('p',d.actual_change))
   if(d.validation)right.append(el('p',d.validation))
   if(k==='evolution_observed'){
    const mins=s=>num(s)?(s/60).toFixed(1)+' 分钟':'待核对'
    right.append(el('p',[d.allocation==='whole'?'整组':'同机分段',d.phase,
      '申报 '+d.requested_minutes+' 分钟','等待 '+mins(d.queue_seconds),
      '占机 '+mins(d.charged_seconds),'总耗时 '+mins(d.wall_seconds)].join(' · ')))
   }
  }
  if(k==='policy_vote'||k==='policy_applied'||k==='policy_check'){
   const rec=d.recommended||d.vote?.actions||[]
   right.append(el('p','建议 '+(Array.isArray(rec)?rec.join('、'):str(rec))+'　实际执行 '+(d.executed||'未证实')))
  }
  if(d.reason)right.append(el('p',d.reason))
  right.append(disclosure('核对记录',r))
  timeline.append(add(el('div',null,'evoRow'),left,right))
 }
 detail.append(timeline)
}
function render(){
 const s=latest('snapshot'),state={...s,...latest('run_state')},a=latest('baseline_comparison'),m=s.measurement||{}
 const ref=state.reference||{}
 const initial=a.mk??ref.initial,native=a.native??ref.native
 const reading=data.rows.filter(r=>r.type==='budget_reading'||r.type==='run_state'&&r.data.budget).at(-1)
 const b=reading?.type==='budget_reading'?reading.data:(state.budget||{}),ck=latest('checkpoint'),header=latest('lifecycle')
 const rounds=new Map()
 for(let r of select('experiment_summary')){
  const n=Number(r.round_id)
  if(!Number.isSafeInteger(n)||n<1)continue
  const prior=rounds.get(n)?.data
  // The latest summary owns the verdict and measurement, never a stale value from an earlier attempt.
  const row={...r.data}
  for(const k of ['file','lesson','hypothesis','actual_change','scope'])if(row[k]==null&&prior?.[k]!=null)row[k]=prior[k]
  rounds.set(n,{...r,data:row})
 }
 for(let [id,r]of rounds)if(!r.data.lease_seconds&&r.data.lease_seconds!==0)r.data.lease_seconds=null
 const sorted=[...rounds.values()].sort((a,b)=>Number(a.round_id)-Number(b.round_id))
 $('camp').textContent=str(s.campaign_id||data.rows[0]?.campaign_id||data.control?.campaign||'等待实验记录')
 $('meta').textContent=[m.model,m.topology,m.mtp?'MTP'+m.mtp:null,m.concurrency?'并发 '+m.concurrency:null,m.tokens?'输出 '+m.tokens+' tokens':null].filter(Boolean).join('　/　')
 const controlStage=data.control?.stage||header.stage
 const stage=controlStage&&controlStage!=='running'?controlStage:state.stage||controlStage
 const times=data.rows.filter(r=>r.at).map(r=>Date.parse(r.at)).filter(Number.isFinite)
 const since=times.reduce((x,y)=>Math.min(x,y),Infinity),until=times.reduce((x,y)=>Math.max(x,y),0)
 const windowLabel=Number.isFinite(since)?date(new Date(since).toISOString())+' — '+date(new Date(until).toISOString()):'未知'
 $('kind').textContent=(live?'本机实时':'报告截止时')+' · '+status(stage)
 $('stamp').textContent='截止序号 '+data.cutoff+'　·　本地时间 '+(until?date(new Date(until).toISOString()):'未知')
 $('kpis').replaceChildren();$('compare').replaceChildren();$('budget').replaceChildren()
 const y=initial?.tpot_ms,n=native?.tpot_ms
 metric('C0 初始 TPOT',fmt(y,3),'ms','原生 '+fmt(n,3)+' ms')
 metric('TPOT 目标上限',fmt(a.target_tpot_ms,3),'ms','基线相对原生收益 '+rate(range(n,y)))
 metric('已判决轮次',str(state.n_decided),'/ '+sorted.length,data.rows.length+' 条事件')
 metric('初始检查点',str(ck.name||state.checkpoint),'',str(ck.asset_count)+' 项制品与证据')
 draw(sorted,{mk:initial,native})
 $('targetstate').textContent=a.goal_reached===true?'该对照达标':a.goal_reached===false?'该对照未达标':'暂无对照'
 for(let [label,k,cap] of [['TPOT','tpot_ms',a.target_tpot_ms],['TTFT','ttft_ms',a.ttft_cap_ms]]){
  let x=native?.[k],y=initial?.[k],box=el('div',null,'barrow'),max=Math.max(num(x)?x:0,num(y)?y:0,1)
  box.append(row(label+' · ms','目标 ≤ '+fmt(cap,3)))
  for(let [name,v,c] of [['原生',x,'#006b57'],['候选',y,'#ca602e']])box.append(row(name,fmt(v,3)),bar(num(v)?100*v/max:0,c))
  $('compare').append(box)
 }
 const used=b.all_device_seconds,limit=b.limit_seconds
 add($('budget'),el('p','正式优化已用 '+hours(used)+' / '+hours(limit),'sub'),bar(limit>0&&num(used)?100*used/limit:0,'#006b57'),
 row('剩余预算',hours(b.remaining_seconds)),row('活动预约',str(b.active_reservations??state.active_reservations)),row('热试记录',str(data.counts.hot_event||0)))
 const validation=latest('validation_budget')
 if(num(validation.limit_seconds)&&validation.limit_seconds>0&&num(validation.all_device_seconds)){
  add($('budget'),el('p','独立验证已用 '+hours(validation.all_device_seconds)+' / '+hours(validation.limit_seconds),'sub'),
      bar(100*validation.all_device_seconds/validation.limit_seconds,'#516e99'),
      row('验证剩余（不转入搜索）',hours(validation.remaining_seconds)))
 }
 const resume=latest('continuation_baseline')
 if(resume.verified===true&&num(resume.native?.tpot_ms)&&num(resume.initial?.tpot_ms)){
  add($('compare'),el('h3','接续基线 · 独立复测'),
      row('原生 / MK · ms',fmt(resume.native.tpot_ms,3)+' / '+fmt(resume.initial.tpot_ms,3)),
      row('本轮目标 · ms','≤ '+fmt(resume.native.tpot_ms*.5,3)),
      el('p','历史 C0 和原有轮次仍使用各自的测量值。','hint'))
 }
 const search=latest('search_phase'),batch=latest('batch_settled')
 if(num(search.threshold_bp))add($('budget'),row('下轮门槛',rate(search.threshold_bp/10000)),
   row('连续有效未晋级',str(search.misses)),row('保留项',str(search.deferred_count)))
 if(num(batch.lease_seconds))add($('budget'),row('上批实际占用',hours(batch.lease_seconds)),
   row('上批未测候选',str(batch.untested)),row('上批共享开销',hours(batch.shared_seconds)))
 counts=data.counts;index()
 $('count').textContent=Object.keys(counts).length+' 类 · '+data.rows.length+' 条记录 · 点击事件类型可查看明细'
 $('fileInfo').textContent='授权事件 '+data.rows.length+' / '+(live?data.rows.length:data.source_count)+' · 截止序号 '+data.cutoff+' · 生成于 '+data.generated+' · '+data.restricted+' 条记录已过滤字段。摘要 '+data.sha256
 $('fileInfo').className='hint mono'
 let facts=$('sourceAudit')
 if(!facts){facts=el('section');facts.id='sourceAudit';$('sources').append(facts)}
 const absent=['snapshot','baseline_comparison','checkpoint','experiment_summary','evolution_decided','policy_applied'].filter(k=>!counts[k])
 facts.replaceChildren(row('覆盖时间',windowLabel),row('唯一事件 ID',String(new Set(data.rows.map(x=>x.event_id)).size)),
 row('仅保留摘要',String(data.rows.filter(r=>Object.keys(r.data).length===0).length)),
 el('p',absent.length?'未提供的证据类型 · '+absent.join('、'):'已包含实验与策略对照类型','hint'))
 if(!counts.policy_applied)facts.append(el('p','没有可核实的策略执行回执，投票仅代表建议。','hint'))
 if(state.progress_unavailable)facts.append(el('p','进度源暂不可用，请以最终核验报告为准。','warn'))
 const resource=latest('resource_state')
 if(resource.status)$('meta').textContent+='　·　资源 '+status(resource.status)
 let last=select('request_completed').at(-1)
 $('requests').hidden=!last
 if(last){
  const q=last.data
  const slots=new Map(select('request_completed').filter(x=>['arm','lease','attempt','submission_id','phase','generation','stage'].every(k=>x.data[k]===q[k])).map(x=>[x.data.slot,x.data.success]))
  const success=[...slots.values()].filter(Boolean).length
  $('requests').replaceChildren(el('b','最近进度 · '+(q.phase==='precision'?'精度验证':q.total===4?'性能快筛':'正式测速')),el('span','第 '+q.arm+' 组 · '+({stream:'流式推理',native:'原生基线',candidate:'候选版本',incumbent:'当前版本',target:'主模型'}[q.role]||'推理服务')),bar(100*success/q.total,'#006b57'),el('b',success+' / '+q.total+' 条'),el('small','失败 '+(slots.size-success)+' · '+date(last.at)))
 }
 roundsView(sorted,state);evolution();listRows()
}
render()
if(location.hash==='#benefits'||new URLSearchParams(location.search).get('view')==='benefits')activate('benefits')
window.addEventListener('hashchange',()=>{if(location.hash==='#benefits')activate('benefits')})

__LIVE__
</script></body></html>
