//! Page styles and scripts, inlined into every page (no external files).

// ---------------------------------------------------------------- page

pub(crate) const CSS: &str = r#"
:root{--bg:#fbfaf8;--fg:#1f1e1c;--muted:#6b6862;--line:#e4e1da;--card:#fff;--c1:#2f6fbf;--c2:#2e8b6e;--c3:#c2593a;--c4:#8a5cc2;--c5:#b8860b;--c6:#3d8fa6}
:root[data-theme=dark]{--bg:#1b1a19;--fg:#ecebe8;--muted:#a19e97;--line:#34322f;--card:#242321;--c1:#6fa3e6;--c2:#5fc0a0;--c3:#e58a6c;--c4:#b393e0;--c5:#e0b44a;--c6:#6cc0d6;color-scheme:dark}
[hidden]{display:none!important}#liveflag .ld{width:8px;height:8px;border-radius:50%;background:var(--c2);box-shadow:0 0 0 3px color-mix(in srgb,var(--c2) 25%,transparent)}#liveflag.off .ld{background:var(--c3);box-shadow:none}#liveflag .l-off{display:none}#liveflag.off .l-on{display:none}#liveflag.off .l-off{display:inline}#liveflag.flash{border-color:var(--c2)}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"Sukhumvit Set","Thonburi",system-ui,sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:12px 28px;display:flex;gap:18px;align-items:center;z-index:2;flex-wrap:wrap}
header h1{font-size:18px;margin:0;display:flex;align-items:center;gap:10px;letter-spacing:.02em}header .meta{color:var(--muted);font-size:13px}
.hright{margin-left:auto;display:flex;gap:10px;align-items:center}
nav button{background:none;border:0;border-bottom:2px solid transparent;color:var(--muted);font:inherit;padding:6px 2px;margin-right:14px;cursor:pointer}
nav button.on{color:var(--fg);border-color:var(--c1);font-weight:600}
main{max-width:1120px;margin:0 auto;padding:24px 28px 60px}.view{display:none}.view.on{display:block}
.ic{width:17px;height:17px;flex:none}
nav button,.back,#theme>span,.iconbtn,.pill-btn{display:inline-flex;align-items:center;gap:7px}
.pill-btn,#theme{background:var(--card);border:1px solid var(--line);border-radius:99px;padding:4px 12px;font:inherit;font-size:13px;color:var(--fg);cursor:pointer}
#theme>span{display:none}html[data-mode=auto] #theme .m-auto,html[data-mode=light] #theme .m-light,html[data-mode=dark] #theme .m-dark,html:not([data-mode]) #theme .m-auto{display:inline-flex}
#lang{display:inline-flex;border:1px solid var(--line);border-radius:99px;overflow:hidden}
#lang button{background:var(--card);border:0;padding:4px 11px;font:inherit;font-size:13px;color:var(--muted);cursor:pointer}
html[data-lang=en] #lang [data-l=en],html[data-lang=th] #lang [data-l=th]{background:var(--c1);color:#fff;font-weight:600}
html[data-lang=en] .l-th,html[data-lang=th] .l-en,html:not([data-lang]) .l-th{display:none}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin-bottom:8px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.tile .top{display:flex;justify-content:space-between;align-items:flex-start}.tile .num{font-size:30px;font-weight:650;line-height:1.1}
.badge{display:inline-flex;width:34px;height:34px;border-radius:9px;align-items:center;justify-content:center;color:var(--c1);background:color-mix(in srgb,var(--c1) 12%,var(--card))}.badge .ic{width:19px;height:19px}
.tile .lbl{font-weight:600}.tile .note{color:var(--muted);font-size:12.5px}
figcaption,h2{display:flex;align-items:center;gap:8px;flex-wrap:wrap}figcaption .ic,h2 .ic{color:var(--c1)}
h2{font-size:17px;margin:30px 0 10px}table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14px}th{color:var(--muted);font-weight:600;font-size:13px}
tr:last-child td{border-bottom:0}td:first-child{white-space:nowrap}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:14px;margin-top:10px}
.chart{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}.chart.wide{grid-column:1/-1}
figcaption{font-weight:600;margin-bottom:8px}svg{width:100%;height:auto}svg .lbl{font-size:12px;fill:var(--muted)}svg .val{font-size:12px;fill:var(--fg)}
svg .axis{stroke:var(--line)}svg text.l-en,svg text.l-th{}html[data-lang=en] svg text.l-th,html[data-lang=th] svg text.l-en{display:none}
.donutwrap{display:flex;gap:18px;align-items:center}.donut{width:180px;flex:none}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:var(--muted);margin-top:8px}.donutwrap .legend{flex-direction:column;margin:0}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
table.heat td,table.heat th{text-align:center}table.heat td:first-child,table.heat th:first-child{text-align:left}
.pill{background:var(--line);border-radius:99px;padding:1px 9px;font-size:12.5px;white-space:nowrap}
.s-done,.s-merged{background:color-mix(in srgb,var(--c2) 18%,var(--card))}.s-in-progress,.s-in-review,.s-ready{background:color-mix(in srgb,var(--c1) 18%,var(--card))}.s-blocked{background:color-mix(in srgb,var(--c3) 20%,var(--card))}
.muted{color:var(--muted)}.small{font-size:12.5px;margin:6px 0 0}.hint{font-size:13px;font-weight:400}
.pview{display:none}.pview.on{display:block}.ptitle{font-size:20px;margin-top:0}details{margin-top:22px}summary{cursor:pointer;font-weight:600;margin-bottom:10px}
.live{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.livecard{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.lc-top{display:flex;align-items:center;gap:8px}.lc-top b{font-weight:600}.lc-last{margin-top:6px;font-size:14px}.lc-meta{font-size:12.5px;color:var(--muted)}
.dot{width:10px;height:10px;border-radius:50%;background:var(--muted);flex:none}
.st{display:none;margin-left:auto;font-size:12px;border-radius:99px;padding:1px 9px;background:var(--line);white-space:nowrap}
.livecard.working .dot{background:var(--c2);box-shadow:0 0 0 4px color-mix(in srgb,var(--c2) 25%,transparent)}.livecard.working .st-working{display:inline-block;background:color-mix(in srgb,var(--c2) 20%,var(--card))}
.livecard.open .dot{background:var(--c5)}.livecard.open .st-open{display:inline-block;background:color-mix(in srgb,var(--c5) 20%,var(--card))}
.livecard.idle .st-idle{display:inline-block}
.chips{display:flex;flex-wrap:wrap;gap:6px}.chip,.tf{font:inherit;font-size:13px;padding:6px 14px;min-height:36px;border-radius:99px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
.chip.on,.tf.on{background:var(--fg);color:var(--bg);border-color:var(--fg)}
.fblock{display:flex;flex-direction:column;gap:20px;margin-top:16px}.fblock[hidden]{display:none}.hhead h1{margin:0;font-size:26px;font-weight:600}.hhead p{margin:4px 0 0}
.hcols{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start}.hmain{flex:999 1 560px;min-width:0;display:flex;flex-direction:column;gap:20px}.hside{flex:1 1 320px;min-width:0;display:flex;flex-direction:column;gap:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px}.card h2{margin:0 0 8px;font-size:16px;font-weight:600}.card h2 small{font-weight:400;font-size:12px}
.att{display:flex;align-items:center;gap:12px;padding:11px 0;border-top:1px solid var(--line);color:var(--fg);text-decoration:none}.att:hover .att-t{text-decoration:underline}.att-t{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}.att-p{font-size:12px;color:var(--muted)}
.copyrep{margin:10px 0}.copyrep .done{display:none}.copyrep.ok .done{display:inline}.copyrep.ok .todo{display:none}.trouble pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;max-height:260px;overflow:auto}
.tag{font-size:12px;font-weight:600;padding:2px 10px;border-radius:99px;white-space:nowrap}.k-esc{background:color-mix(in srgb,var(--c3) 22%,var(--card))}.k-model{background:color-mix(in srgb,var(--c3) 14%,var(--card))}.k-sub{background:color-mix(in srgb,var(--c5) 20%,var(--card))}.k-ok{background:color-mix(in srgb,var(--c1) 16%,var(--card))}.k-from{background:color-mix(in srgb,var(--c4) 18%,var(--card));margin-left:6px}.pc-links{font-size:13px;color:var(--muted);overflow-wrap:anywhere}
.qrow{display:flex;align-items:center;gap:12px;padding:10px 0;border-top:1px solid var(--line);font-size:14px}.qn{width:24px;font-weight:600;color:var(--muted)}.qt{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}.qt small{display:block;color:var(--muted);font-size:12px}.qs{font-size:12px;padding:2px 10px;border-radius:99px;background:color-mix(in srgb,var(--muted) 14%,var(--card));white-space:nowrap}
.kpis{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.kpi-more{grid-column:1/-1;margin:0;font-size:12px;color:var(--muted);border-top:1px solid var(--line);padding-top:10px}.kpi{display:flex;flex-direction:column;font-size:13px;color:var(--muted)}.kpi b{font-size:24px;font-weight:600;color:var(--fg);line-height:1.2}
.recent{list-style:none;margin:0;padding:0}.recent li{padding:8px 0;border-top:1px solid var(--line);display:flex;flex-direction:column;font-size:14px;overflow-wrap:anywhere}.recent small{color:var(--muted);font-size:12px}
details.trow{margin:0;border-top:1px solid var(--line)}details.trow summary{display:grid;grid-template-columns:48px minmax(0,1fr) auto auto;gap:4px 16px;align-items:center;padding:12px 0;margin:0;font-weight:400;font-size:14px;list-style:none}details.trow summary::-webkit-details-marker{display:none}details.trow summary>b::before{content:'▸ ';color:var(--muted);font-weight:400}details.trow[open] summary>b::before{content:'▾ '}.trow summary>b{white-space:nowrap}.tr-t{min-width:0;overflow-wrap:anywhere}.tr-t small{display:block;color:var(--muted);font-size:12px}.tr-t small.wait{color:var(--fg)}.tr-r{display:flex;flex-direction:column;align-items:flex-start;gap:3px;min-width:92px}.tr-r small{color:var(--muted);font-size:12px}
.tr-b{padding:0 0 14px 18px}.tr-b h3{font-size:13px;margin:10px 0 2px;font-weight:600}.tr-b p{margin:4px 0;font-size:13px;overflow-wrap:anywhere}.cases{list-style:none;margin:0;padding:0}.cases li{display:grid;grid-template-columns:104px minmax(0,1fr);gap:12px;align-items:start;padding:6px 0;font-size:14px}.cases li>span:last-child{overflow-wrap:anywhere}.cases .tag{justify-self:start}.cases small{display:block;color:var(--muted);font-size:12px}
.r-ok{background:color-mix(in srgb,var(--c2) 20%,var(--card))}.r-bad{background:color-mix(in srgb,var(--c3) 26%,var(--card))}.r-warn{background:color-mix(in srgb,var(--c5) 20%,var(--card))}.r-none{background:color-mix(in srgb,var(--muted) 14%,var(--card))}
.tnums{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.tnums .kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px}.n-ok b{color:var(--c2)}.n-bad b{color:var(--c3)}.n-warn b{color:var(--c5)}.tskip{margin:-8px 0 0;font-size:13px}
.shot-live{display:none;font:inherit;font-size:14px;min-height:40px;padding:6px 14px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}.live .shot-live{display:inline-block}.live .shot-file{display:none}.shot-file{color:var(--muted)}
#shotbox{width:min(1320px,94vw);max-width:none;max-height:92vh;padding:0;border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--fg)}#shotbox::backdrop{background:rgba(0,0,0,.55)}#shotbox header{position:sticky;top:0;display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 14px;background:var(--card);border-bottom:1px solid var(--line)}#shotbox header span{flex:1 1 200px;min-width:0;font-size:13px;overflow-wrap:anywhere}#shotbox button{font:inherit;font-size:14px;min-height:40px;padding:6px 14px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}#shotbox img{display:block;max-width:100%;height:auto;margin:0 auto}#shotbox p{padding:14px}
@media (max-width:600px){details.trow summary{grid-template-columns:48px minmax(0,1fr)}.tr-r{flex-direction:row;align-items:center;grid-column:2;min-width:0}.cases li{grid-template-columns:1fr;gap:4px}}
details.more{margin-top:0}details.more summary{cursor:pointer;font-size:13px;color:var(--c1);padding-top:8px}
.pcards{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}.pcard{display:flex;flex-direction:column;gap:10px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;color:var(--fg);text-decoration:none}.pcard:hover{border-color:var(--muted)}.pcard small{color:var(--muted)}.pc-top{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}.pc-top b{font-size:16px;overflow-wrap:anywhere}.pc-last{font-size:13px}
.prog{display:block;height:8px;background:color-mix(in srgb,var(--muted) 16%,var(--card));border-radius:99px;overflow:hidden}.progfill{display:block;height:8px;background:var(--c2)}
.lstat{display:inline-flex;align-items:center;gap:6px;font-size:12px}.lstat .sess{color:var(--muted)}.lstat.working .st-working{display:inline-block;background:color-mix(in srgb,var(--c2) 20%,var(--card))}.lstat.open .st-open{display:inline-block;background:color-mix(in srgb,var(--c5) 20%,var(--card))}.lstat.idle .st-idle{display:inline-block}
.phead{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px 24px;align-items:end;margin:8px 0 12px}.phead .back{grid-column:1/-1;justify-self:start}@media (max-width:700px){.phead{grid-template-columns:1fr}.ph-prog{min-width:0}}.ph-title{display:flex;flex-wrap:wrap;align-items:center;gap:12px}.ph-title h1{margin:0;font-size:28px;font-weight:600;overflow-wrap:anywhere}.ph-main p{margin:4px 0 0}.ph-prog{min-width:240px;display:flex;flex-direction:column;gap:6px}.ph-prog small{color:var(--muted)}
.back{font:inherit;font-size:14px;display:inline-flex;align-items:center;gap:6px;padding:8px 12px;border-radius:8px;border:0;background:color-mix(in srgb,var(--muted) 14%,var(--card));color:var(--fg);cursor:pointer}
.ptabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:16px 0}.ptab{font:inherit;font-size:14px;padding:10px 16px;min-height:44px;border:0;border-bottom:2px solid transparent;background:none;color:var(--muted);cursor:pointer;margin-bottom:-1px}.ptab.on{border-bottom-color:var(--c1);color:var(--fg);font-weight:600}
.tp{display:none}.tp.on{display:flex;flex-direction:column;gap:20px}
.tasks{display:flex;flex-direction:column;gap:12px}.tasks-head{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}.tasks-head h2{margin:0;font-size:16px}
.charts>figure{min-width:0;overflow-x:auto}.tablebox{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:14px}.tablebox table{min-width:680px}

.lc-line{margin-top:6px;font-size:14px}.lc-line .hv{color:var(--muted);font-size:12px}.lc-line .hv.diff{color:var(--fg);background:color-mix(in srgb,#f59e0b 28%,transparent);border-radius:4px;padding:0 4px;margin-left:4px}header .ver{color:var(--muted);font-size:13px;font-weight:400;white-space:nowrap}.lc-line.stale{display:none}.livecard.has-lines .lc-last{display:none}
.feed{list-style:none;margin:0;padding:0;background:var(--card);border:1px solid var(--line);border-radius:10px}
.feed li{display:flex;gap:12px;padding:7px 14px;border-bottom:1px solid var(--line);font-size:14px}.feed li:last-child{border-bottom:0}
.feed .ago{color:var(--muted);width:110px;flex:none}.feed .fp{color:var(--c1);width:170px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.iconbtn{background:none;border:0;color:var(--fg);cursor:pointer;padding:4px;border-radius:8px}
/* settings tab (v0.5.52) */
.shead h1{margin:0;font-size:28px;font-weight:600}.shead p{margin:4px 0 16px;font-size:14px}
.slock{display:flex;flex-wrap:wrap;align-items:center;gap:12px 16px;padding:14px 18px;margin-bottom:20px}.slock-t{flex:1 1 320px;min-width:0;display:flex;align-items:center;gap:8px;font-size:14px}.slock-t .ic{color:var(--muted)}
.slock [data-for]{display:none}.slock[data-state=locked] span[data-for=locked],.slock[data-state=unlocked] span[data-for=unlocked],.slock[data-state=readonly] span[data-for=readonly]{display:inline}
.slock[data-state=locked] button[data-for=locked],.slock[data-state=unlocked] button[data-for=unlocked]{display:inline-flex}
.slock[data-state=unlocked]{background:color-mix(in srgb,var(--c2) 10%,var(--card));border-color:color-mix(in srgb,var(--c2) 40%,var(--line))}.ok{color:var(--c2)}
.sbtn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:0 18px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--fg);font:inherit;font-weight:500;cursor:pointer}
.sbtn.dark{background:var(--fg);color:var(--bg);border-color:var(--fg)}.sbtn.ok{background:var(--c2);color:#fff;border-color:var(--c2)}.sbtn:disabled{opacity:.5;cursor:not-allowed}
.sbtn.ghostd{background:transparent;color:var(--bg);border-color:color-mix(in srgb,var(--bg) 45%,transparent)}.sbtn.light{background:var(--bg);color:var(--fg);border-color:var(--bg);font-weight:600}
.scols{display:flex;flex-wrap:wrap;gap:24px;align-items:flex-start}.smenu{flex:1 1 200px;max-width:240px;display:flex;flex-direction:column;gap:4px}.spanes{flex:999 1 560px;min-width:0;display:flex;flex-direction:column;gap:20px}
.smi{display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-height:52px;padding:8px 14px;border-radius:10px;border:0;background:transparent;color:var(--fg);font:inherit;font-size:14px;text-align:left;cursor:pointer}
.smi small{color:var(--muted);font-size:12px}.smi.on{background:color-mix(in srgb,var(--muted) 16%,var(--card));font-weight:600}
.lai-status{margin:14px 0 8px}#s-team>label.sf{margin-bottom:14px}#settings{padding-bottom:72px}.scard{display:block;padding:20px 22px}.scard-h{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 12px;margin-bottom:12px}.scard-h h2{margin:0}
.scard code,.srow code,.sdlg code,.smsg code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px;background:color-mix(in srgb,var(--muted) 14%,var(--card));padding:1px 6px;border-radius:5px;overflow-wrap:anywhere}
.sgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:16px}.sgrid.wide{grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr))}
.sf{display:flex;flex-direction:column;gap:6px;font-size:13px;min-width:0}.sf-l{font-size:13px;margin-top:18px}
.sf input,.sf select,.sf textarea,.sadd{min-height:44px;padding:0 12px;border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--fg);font:inherit;font-size:14px;width:100%;min-width:0}
.sf textarea{padding:10px 12px;resize:vertical}.sf .mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:13px}
.sf input:disabled,.sf select:disabled,.sf textarea:disabled,.sadd:disabled{background:color-mix(in srgb,var(--muted) 10%,var(--card));color:var(--muted);cursor:not-allowed}
.dirty{outline:2px solid var(--c5);outline-offset:2px;border-radius:10px}.sf.dirty{background:color-mix(in srgb,var(--c5) 10%,var(--card))}
.slv{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}.slv button{flex:1 1 180px;min-height:56px;text-align:left;padding:8px 14px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--fg);font:inherit;cursor:pointer;display:flex;flex-direction:column}
.slv button span{font-size:12px;color:var(--muted)}.slv button[aria-pressed=true]{border:2px solid var(--fg);padding:7px 13px}.slv button:disabled{cursor:not-allowed;opacity:.65}
.shosts{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:6px}.stag{display:inline-flex;align-items:center;min-height:36px;padding:0 4px 0 12px;border-radius:99px;background:color-mix(in srgb,var(--muted) 14%,var(--card));font-size:13px}
.stag code{background:none!important;padding:0!important;font-size:13px!important}.stx,.szx{border:0;background:none;color:var(--muted);cursor:pointer;font-size:16px;min-width:32px;min-height:32px}.stx:disabled,.szx:disabled{display:none}
.stag.add,.szi.add{outline:2px solid var(--c5);outline-offset:1px}.stag.rm,.szi.rm{opacity:.55}.stag.rm code,.szi.rm code{text-decoration:line-through}
.shosts .sadd{border-style:dashed;border-radius:99px;min-height:36px;width:170px}.sadd{border-style:dashed}
.sproj{display:flex;flex-direction:column;gap:20px}.schips{margin-bottom:16px;align-items:center}
.szbox{border:1px solid var(--line);border-radius:10px;padding:12px 14px;min-width:0}.szh{display:flex;justify-content:space-between;gap:8px}.szbox .small{margin:2px 0 8px}
.szl{list-style:none;margin:0 0 8px;padding:0}.szi{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 0;border-top:1px solid var(--line);min-width:0}.szi code{background:none!important;padding:0!important;font-size:13px!important;overflow-wrap:anywhere}.szi.fixed code{color:var(--muted)}
.srow{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:14px 0;border-top:1px solid var(--line)}.srow-l{flex:1 1 260px;min-width:0;font-size:14px}.srow-l .small{display:block;margin:2px 0 0}
.seg{display:flex;flex-wrap:wrap;gap:4px;background:color-mix(in srgb,var(--muted) 12%,var(--card));padding:3px;border-radius:10px}
.seg button{min-height:36px;padding:0 14px;border-radius:8px;border:0;background:transparent;color:var(--muted);font:inherit;font-size:13px;cursor:pointer}.seg button.on{background:var(--card);color:var(--fg);box-shadow:0 1px 2px rgba(0,0,0,.2);font-weight:600}
.hours{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:8px;font-size:13px;color:var(--muted)}.hours label{display:flex;align-items:center;gap:8px}.hours input{width:64px;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:4px 6px;font:inherit}
.sbox{border:1px solid var(--line);border-radius:10px;padding:12px 14px;min-width:0}.sbox b{display:block;font-size:15px;margin-top:2px}
.shist{display:flex;flex-wrap:wrap;gap:4px 14px;padding:10px 0;border-top:1px solid var(--line);font-size:14px}.shist .when{width:140px;flex:none;color:var(--muted)}.shist .what{flex:1 1 260px;min-width:0;overflow-wrap:anywhere}
.sbar{position:fixed;left:0;right:0;bottom:0;z-index:20;background:var(--fg);color:var(--bg);padding:12px 28px;display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center}#s-bart{flex:1 1 260px}
.smsg{border:1px solid var(--line);border-radius:10px;padding:10px 14px;background:var(--card);margin:0 0 16px;font-size:14px}
.sdlg{border:1px solid var(--line);border-radius:16px;background:var(--card);color:var(--fg);padding:24px;width:min(420px,calc(100vw - 24px));box-shadow:0 18px 50px rgba(0,0,0,.25)}.sdlg.wide{width:min(620px,calc(100vw - 24px))}.sdlg::backdrop{background:rgba(31,30,28,.5)}
.sdlg h2{margin:0 0 10px;font-size:18px}.sdlg p{margin:0 0 12px}.sdf{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}#s-cbody{max-height:50vh;overflow:auto}
.scode{font-family:ui-monospace,SFMono-Regular,Menlo,monospace!important;font-size:26px!important;letter-spacing:12px;text-align:center;min-height:56px!important}.scode.rec{font-size:18px!important;letter-spacing:2px}.scode[aria-invalid=true]{border:2px solid var(--c3)!important}
.serr{color:var(--c3);font-size:13px;margin:6px 0 0}.sdlg a{color:var(--c1)}
.scr{border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:6px;margin-bottom:10px}.scr-h{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px}.scr-d{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-size:14px}
.scr-d s{background:color-mix(in srgb,var(--c3) 16%,var(--card));padding:2px 10px;border-radius:6px;overflow-wrap:anywhere}.scr-d .nw{background:color-mix(in srgb,var(--c2) 18%,var(--card));padding:2px 10px;border-radius:6px;overflow-wrap:anywhere}
@media (max-width:700px){.smenu{max-width:none;flex:1 1 100%;flex-direction:row;flex-wrap:wrap}.smi{flex:1 1 40%}.scode{letter-spacing:8px}.sbar{padding:12px 16px}.shist .when{width:100%}}
#manual{max-width:1180px}#manual>.l-en>:not(.man),#manual>.l-th>:not(.man){max-width:860px}.man-h{margin-bottom:16px}.man-h h1{margin:0 0 4px}.man-row{display:flex;flex-wrap:wrap;gap:28px;align-items:flex-start}.man-nav{flex:0 0 240px;display:flex;flex-direction:column;gap:2px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:8px;position:sticky;top:calc(var(--hdr,0px) + 12px);max-height:calc(100vh - var(--hdr,0px) - 24px);overflow:auto;box-sizing:border-box}.man-q{height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font:inherit;background:var(--bg);color:var(--fg);margin-bottom:4px}.man-g{font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.05em;padding:10px 12px 4px}.man-i{border:0;border-radius:8px;background:transparent;color:var(--fg);font:inherit;font-size:15px;padding:9px 12px;min-height:44px;text-align:left;cursor:pointer}.man-i:hover{background:color-mix(in srgb,var(--c1) 8%,transparent)}.man-i[aria-current]{background:color-mix(in srgb,var(--c1) 15%,transparent);color:var(--c1);font-weight:600}.man-i.dim{opacity:.45}.man-nav>*{flex-shrink:0}#manual td:first-child{white-space:normal}.man-sel{display:none;width:100%;min-height:44px;font:inherit;font-size:15px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);padding:0 10px}.man-main{flex:1 1 560px;min-width:0;max-width:860px}.man-p[hidden]{display:none}#manual .man-p>h2{border-top:0;padding-top:0;margin-top:0}.man-p details{border:1px solid var(--line);border-radius:8px;background:var(--card);margin:8px 0}.man-p summary{cursor:pointer;padding:10px 14px;font-weight:600}.man-d{padding:0 14px 12px;overflow-x:auto}#manual blockquote{margin:12px 0;padding:10px 14px;border-radius:8px;border:1px solid var(--line);background:var(--card)}#manual blockquote.warn{border-color:color-mix(in srgb,var(--c3) 45%,transparent);background:color-mix(in srgb,var(--c3) 9%,transparent)}#manual blockquote p{margin:4px 0}.man-go{display:inline-block;margin-top:12px;color:var(--c1)}@media (max-width:720px){.man-nav{display:none}.man-sel{display:block}.man-row{gap:16px}}#manual table{margin:10px 0}#manual pre{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 14px;overflow:auto}
#manual code{font-size:13px}#manual h1{font-size:24px}#manual h2{border-top:1px solid var(--line);padding-top:18px}
main:has(#office.on){max-width:1440px}
.ofc-head{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}.ofc-head h2{margin:0}
.ofc-tools{display:flex;gap:8px}.ofc-tools .pill-btn[aria-pressed=true]{background:var(--c1);color:#fff;border-color:var(--c1)}
.ofc-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:14px 0}
.ofc-stat{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 16px;display:flex;flex-direction:column}
.ofc-stat b.n{font-size:28px;line-height:1.2}.ofc-stat span{color:var(--muted);font-size:13px}
.ofc{display:grid;grid-template-columns:220px minmax(0,1fr) 270px;gap:16px;align-items:start}
.ofc-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}.ofc-card h3{margin:0 0 10px;font-size:15px}
.ofc-roster{display:flex;flex-direction:column;gap:6px}
.ofc-roster button{display:flex;justify-content:space-between;gap:6px;align-items:center;min-height:44px;padding:4px 10px;border-radius:10px;border:1px solid var(--line);background:transparent;color:var(--fg);font:inherit;font-size:13px;cursor:pointer;text-align:left}
.ofc-roster button.sel{border-color:var(--c1);box-shadow:0 0 0 1px var(--c1)}.ofc-roster small{display:block;color:var(--muted);font-size:11px}
.ofc-roster .s{font-size:12px;text-align:right}.ofc-s-w{color:var(--c2)}.ofc-s-a{color:#b7701a}.ofc-s-e{color:var(--c3)}.ofc-s-i{color:var(--muted)}
.ofc-mid{display:flex;flex-direction:column;gap:12px;min-width:0}
.ofc-scene{position:relative;aspect-ratio:1;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:#cfcfd1}
.ofc-stage{position:absolute;left:0;top:0;width:1024px;height:1024px;transform-origin:0 0;transition:transform .8s ease}
.ofc-stage>img,.ofc-stage>div,.ofc-stage>svg{position:absolute}
:root[data-theme=dark] .ofc-stage{filter:brightness(.72) saturate(.9)}
.ofc-man{background-repeat:no-repeat;cursor:default}.ofc-man.away{opacity:0;transition:opacity .4s}
.ofc-tag{z-index:99999;transform:translate(-50%,-100%);display:flex;flex-direction:column;align-items:center;pointer-events:none}
.ofc-bub{background:#fff;color:#111;border-radius:7px;padding:1px 5px;font-size:11px;font-weight:700;white-space:nowrap;border:2px solid #1c1b19;display:flex;gap:3px;align-items:center;box-shadow:0 1px 3px rgba(0,0,0,.35)}
.ofc-bub svg{width:13px;height:13px;stroke:#1c1b19;fill:none;stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round}
.ofc-tail{width:0;height:0;border:4px solid transparent;border-top-color:#1c1b19;margin-top:-1px}
.ofc-tag.alert .ofc-bub{background:#f0b66a}.ofc-tag.err .ofc-bub{background:#f3a59b}.ofc-tag.done .ofc-bub{background:#dff1e8}.ofc-tag.hand .ofc-bub{background:#2d5fb0;color:#fff}.ofc-tag.hand .ofc-bub svg{stroke:#fff}
.ofc-tag.idle .ofc-bub,.ofc-tag.idle .ofc-tail{display:none}
.ofc-nm{display:none;background:#151513;color:#f4f4f2;border-radius:999px;padding:0 6px;font-size:11px;line-height:1.5;margin-top:2px}
.ofc-stage.names .ofc-nm,.ofc-tag.hover .ofc-nm{display:block}
.ofc-fx{left:0;top:0;width:1024px;height:1024px;z-index:99998;pointer-events:none}
.ofc-line{fill:none;stroke:#2d5fb0;stroke-width:4;stroke-dasharray:10 8;stroke-linecap:round;opacity:0;transition:opacity .3s}.ofc-line.on{opacity:.9;animation:ofcdash 1s linear infinite}@keyframes ofcdash{to{stroke-dashoffset:-36}}
.ofc-env{fill:#fff;stroke:#2d5fb0;stroke-width:3;opacity:0}
.ofc-detail{display:flex;flex-wrap:wrap;gap:8px 28px}.ofc-detail div{display:flex;flex-direction:column}.ofc-detail small{color:var(--muted);font-size:12px}
.ofc-side{display:flex;flex-direction:column;gap:16px}
.ofc-tl{font-size:12px;margin:3px 0 2px;display:flex;flex-wrap:wrap;gap:2px 6px;align-items:center}.ofc-ti{width:12px;height:12px;stroke:currentColor;fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round;margin-right:2px;vertical-align:-1px}.ofc-ok{color:var(--c2)}.ofc-run{color:var(--c1)}
.ofc-chips{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 0}.ofc-chip{border:1px solid var(--line);background:var(--card);border-radius:99px;padding:3px 11px;font:inherit;font-size:13px;display:inline-flex;gap:6px;align-items:center;color:var(--fg);cursor:pointer}
.ofc-chip b{background:var(--line);border-radius:99px;padding:0 7px;font-size:11.5px}.ofc-chip.on{background:var(--c1);color:#fff;border-color:var(--c1)}.ofc-chip.on b{background:rgba(255,255,255,.25);color:#fff}
.ofc-chip.err b{background:var(--c3);color:#fff}.ofc-dimnote{align-self:center;font-size:12px;color:var(--muted)}.ofc-chip.quiet:not(.on){opacity:.6}
.ofc-g{margin:0 0 6px}.ofc-g .gh{display:flex;width:100%;justify-content:space-between;gap:8px;background:none;border:0;border-bottom:1px dashed var(--line);color:var(--fg);font:inherit;font-size:13px;font-weight:600;padding:5px 0;cursor:pointer;text-align:left}
.ofc-g .gh .muted{font-weight:400}.ofc-g ul{margin:4px 0 6px;padding-left:18px;font-size:13px}.ofc-g ol{list-style:none;margin:0;padding:0}
.ofc-more{background:none;border:0;color:var(--c1);font:inherit;font-size:12px;cursor:pointer;padding:4px 0}.ofc-quiet{font-size:12px;color:var(--muted);margin:8px 0 0}
.ofc-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--c3)}.ofc-man.dim,.ofc-tag.dim{opacity:.3}
#ofc-must{max-height:420px;overflow:auto}.ofc-n-e b{color:var(--c3)}.ofc-n-a b{color:#b7701a}
.ofc-must{border-color:#d9a55c;background:color-mix(in srgb,#f0b66a 12%,var(--card))}.ofc-must ul{margin:0;padding-left:18px;font-size:13px}.ofc-must li{padding:3px 0}
.ofc-hand{list-style:none;margin:0;padding:0;font-size:13px}.ofc-hand li{padding:7px 0;border-bottom:1px solid var(--line)}.ofc-hand li:last-child{border-bottom:0}.ofc-hand li span{color:var(--muted);font-size:12px}
.ofc-legend{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:12px;color:var(--muted);margin-top:12px}.ofc-legend span{display:flex;gap:4px;align-items:center}.ofc-legend svg{width:14px;height:14px;stroke:currentColor;fill:none;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}
.ofc-stagebar{margin-top:16px}.ofc-stagebar ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}
.ofc-stagebar li{border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:13px;display:flex;flex-direction:column}.ofc-stagebar li small{color:var(--muted);font-size:11px}
.ofc-stagebar li.done{background:color-mix(in srgb,var(--c2) 14%,var(--card))}.ofc-stagebar li.now{border-color:var(--c1);background:color-mix(in srgb,var(--c1) 14%,var(--card))}
@media (max-width:1100px){.ofc{grid-template-columns:1fr}.ofc-stats{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){.ofc-stage,.ofc-line,.ofc-man{transition:none;animation:none}}
@media (max-width:700px){.charts{grid-template-columns:minmax(0,1fr)}.feed .fp{width:110px}.donutwrap{flex-direction:column}}
"#;

/// Runs before paint: settings, theme, language, favicon.
pub(crate) const HEAD_JS: &str = r#"(function(){var d=document.documentElement;
function S(k,def){try{var v=localStorage.getItem('uno-'+k);return v===null?def:v}catch(e){return def}}
window.unoS=S;
function pick(){var m=S('theme','auto'),day=+S('day','6'),night=+S('night','18');
var h=new Date().getHours();var lightNow=day<night?(h>=day&&h<night):(h>=day||h<night);
var th=m==='auto'?(lightNow?'light':'dark'):m;d.dataset.theme=th;d.dataset.mode=m;
var bg=th==='dark'?'%23FFFFFF':'%23111111',fg=th==='dark'?'%23111111':'%23FFFFFF';
var svg="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='"+bg+"'/%3E%3Cpath d='M18.5 18V33.5A11 11 0 0 0 40.5 33.5V20M35 25.5L40.5 20L46 25.5' fill='none' stroke='"+fg+"' stroke-width='5' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E";
var f=document.getElementById('fav');if(!f){f=document.createElement('link');f.id='fav';f.rel='icon';f.type='image/svg+xml';document.head.appendChild(f);}f.href=svg;}
window.unoTheme=pick;pick();setInterval(pick,60000);
var l=S('lang','en');d.dataset.lang=l;d.lang=l;})();"#;

pub(crate) const JS: &str = r#"
var D=document.documentElement,S=window.unoS;
function put(k,v){try{localStorage.setItem('uno-'+k,v)}catch(e){}}
function setLang(l){D.dataset.lang=l;D.lang=l;put('lang',l);
 document.querySelectorAll('option[data-en]').forEach(o=>o.textContent=o.dataset[l]);
 document.title=l==='th'?'UNO — แดชบอร์ดและคู่มือการใช้งาน':'UNO — Dashboard and Manual';ages();}
document.querySelectorAll('#lang button').forEach(b=>b.onclick=()=>{setLang(b.dataset.l);syncForm()});
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('nav button,.view').forEach(e=>e.classList.remove('on'));
 b.classList.add('on');document.getElementById(b.dataset.v).classList.add('on');put('view',b.dataset.v)});
document.getElementById('theme').onclick=()=>{var o=['auto','light','dark'];var m=D.dataset.mode||'auto';
 put('theme',o[(o.indexOf(m)+1)%3]);window.unoTheme();syncForm()};
function showP(id,keep){if(!document.getElementById(id))id='all';
 document.querySelectorAll('.pview').forEach(e=>e.classList.remove('on'));document.getElementById(id).classList.add('on');
 document.getElementById('psel').value=id;
 if(!keep)window.scrollTo(0,0);put('proj',id);document.dispatchEvent(new Event('uno-proj'))}
// v0.5.49: filter chips (overview and Stats share the choice), project page tabs, task filter
var UI={tab:{},tf:{}};
// a chip click saves the choice; falling back to "*" (a project gone) only shows it, so the saved choice survives
function filter(f,save){if(save)put('filter',f);if(![...document.querySelectorAll('.fblock')].some(b=>b.dataset.proj===f))f='*';
 document.querySelectorAll('.fblock').forEach(b=>b.hidden=b.dataset.proj!==f);
 document.querySelectorAll('.chip[data-f]').forEach(c=>{var on=c.dataset.f===f;c.classList.toggle('on',on);c.setAttribute('aria-pressed',on)})}
// the project page's Stats tab shows the charts already rendered once in #stats
function fillStats(pv){if(!pv)return;pv.querySelectorAll('[data-src]').forEach(x=>{
 var b=document.querySelector('#stats .fblock[data-proj="'+x.dataset.src+'"]');x.innerHTML=b?b.innerHTML:''})}
function ptab(pv,t){if(!pv)return;UI.tab[pv.id]=t;
 pv.querySelectorAll('.ptab').forEach(b=>{var on=b.dataset.t===t;b.classList.toggle('on',on);b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1});
 pv.querySelectorAll('.tp').forEach(x=>x.classList.toggle('on',x.dataset.tp===t));if(t==='stats')fillStats(pv)}
function tfilter(pv,f){if(!pv)return;UI.tf[pv.id]=f;
 pv.querySelectorAll('.tf').forEach(b=>{var on=b.dataset.tf===f;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
 pv.querySelectorAll('tr[data-g]').forEach(r=>r.hidden=!(f==='all'||r.dataset.g===f||(f==='open'&&r.dataset.g==='queue')))}
function bindDyn(){
 document.getElementById('psel').onchange=e=>showP(e.target.value);
 document.querySelectorAll('.back').forEach(b=>b.onclick=()=>showP('all'));
 document.querySelectorAll('[data-go]').forEach(r=>r.onclick=e=>{e.preventDefault();showP(r.dataset.go);if(!r.dataset.tab)return;
  ptab(document.getElementById(r.dataset.go),r.dataset.tab);var d=document.querySelector('details[data-k="'+r.dataset.open+'"]');
  if(d){var m=d.parentNode.closest('details');if(m)m.open=true;d.open=true;d.scrollIntoView({block:'center'});d.querySelector('summary').focus()}});
 document.querySelectorAll('.chip[data-f]').forEach(c=>c.onclick=()=>filter(c.dataset.f,true));
 document.querySelectorAll('.ptab').forEach(b=>{b.onclick=()=>ptab(b.closest('.pview'),b.dataset.t);
  b.onkeydown=e=>{if(e.key!=='ArrowRight'&&e.key!=='ArrowLeft')return;var tabs=[...b.parentNode.querySelectorAll('.ptab')],
   n=tabs[(tabs.indexOf(b)+(e.key==='ArrowRight'?1:tabs.length-1))%tabs.length];e.preventDefault();n.click();n.focus()}});
 document.querySelectorAll('.copyrep').forEach(b=>b.onclick=()=>{var x=b.parentNode.querySelector('pre'),pick=()=>{var g=getSelection();g.removeAllRanges();var r=document.createRange();r.selectNodeContents(x);g.addRange(r)};
  if(!navigator.clipboard)return pick();navigator.clipboard.writeText(x.textContent).then(()=>{b.classList.add('ok');setTimeout(()=>b.classList.remove('ok'),1500)},pick)});
 document.querySelectorAll('.tf').forEach(b=>b.onclick=()=>tfilter(b.closest('.pview'),b.dataset.tf));
 filter(S('filter','*'));
 Object.keys(UI.tab).forEach(id=>ptab(document.getElementById(id),UI.tab[id]));
 Object.keys(UI.tf).forEach(id=>tfilter(document.getElementById(id),UI.tf[id]))}
bindDyn();
// relative times + live status
function ago(iso){var t=Date.parse(iso);if(isNaN(t))return '';var m=Math.round((Date.now()-t)/60000),th=D.dataset.lang==='th';
 if(m<1)return th?'เมื่อสักครู่':'just now';if(m<60)return th?m+' นาทีที่แล้ว':m+' min ago';
 var h=Math.round(m/60);if(h<48)return th?h+' ชั่วโมงที่แล้ว':h+' h ago';var dd=Math.round(h/24);return th?dd+' วันที่แล้ว':dd+' days ago'}
function dur(iso){var t=Date.parse(iso);if(isNaN(t))return '';var s=Math.max(0,Math.floor((Date.now()-t)/1000)),th=D.dataset.lang==='th';
 if(s<60)return s+(th?' วินาที':' s');if(s<3600)return Math.floor(s/60)+(th?' นาที':' min');return Math.floor(s/3600)+(th?' ชั่วโมง':' h')}
// a session quiet for 30 minutes counts as closed, as in the session count
function tick1(){document.querySelectorAll('.since').forEach(e=>e.textContent=dur(e.dataset.since));
 document.querySelectorAll('.livecard,.pcard').forEach(c=>{var n=0;c.querySelectorAll('.lc-line').forEach(l=>{
  var old=!(Date.now()-Date.parse(l.dataset.time)<=1800000);l.classList.toggle('stale',old);if(!old)n++});c.classList.toggle('has-lines',n>0)})}
setInterval(tick1,1000);
function ages(){tick1();var win=+S('window','15');
 document.querySelectorAll('.ago').forEach(e=>e.textContent=ago(e.dataset.time));
 document.querySelectorAll('.livecard,.lstat').forEach(c=>{var t=Date.parse(c.dataset.last),s=c.dataset.sessions,
  recent=!isNaN(t)&&(Date.now()-t)<win*60000,open=s!=='?'&&+s>0;
  c.classList.remove('working','open','idle');c.classList.add(recent&&s!=='0'?'working':(open?'open':'idle'))})}
setInterval(ages,30000);
// settings: display choices stay in this browser; the part that edits UNO's files is SETTINGS_JS
var SK={lang:'en',theme:'auto',reload:'0',window:'15',start:'last',live:'3',srv:'on'};
function syncForm(){document.querySelectorAll('#settings .seg[data-key]').forEach(g=>{var k=g.dataset.key,v=S(k,SK[k]);
 g.querySelectorAll('button').forEach(b=>{var on=b.dataset.val===v;b.setAttribute('aria-pressed',on);b.classList.toggle('on',on)})});
 document.getElementById('s-day').value=S('day','6');document.getElementById('s-night').value=S('night','18')}
function applyDisplay(){setLang(S('lang','en'));window.unoTheme();ages();armReload();if(window.unoLiveArm)window.unoLiveArm();if(window.unoOfficeRead)window.unoOfficeRead();syncForm()}
document.querySelectorAll('#settings .seg[data-key] button').forEach(b=>b.onclick=()=>{put(b.parentNode.dataset.key,b.dataset.val);applyDisplay()});
['s-day','s-night'].forEach(id=>document.getElementById(id).onchange=e=>{put(id==='s-day'?'day':'night',Math.max(0,Math.min(23,+e.target.value||0)));applyDisplay()});
document.getElementById('s-reset').onclick=()=>{['lang','theme','reload','window','start','day','night','proj','view','live','srv','ofc-open','filter','manual'].forEach(k=>{try{localStorage.removeItem('uno-'+k)}catch(e){}});
 setLang('en');window.unoTheme();syncForm();ages();armReload()};
syncForm();
var rt=null;function armReload(){if(rt)clearTimeout(rt);var m=+S('reload','0');var b=document.getElementById('reloadflag');
 b.hidden=!m;if(m){b.querySelectorAll('.n').forEach(x=>x.textContent=m);rt=setTimeout(()=>location.reload(),m*60000)}}
setLang(S('lang','en'));ages();armReload();
if(S('start','last')==='last'){try{var p=localStorage.getItem('uno-proj');if(p)showP(p)}catch(e){}
 try{var v=localStorage.getItem('uno-view');if(v)document.querySelector('nav button[data-v="'+v+'"]').click()}catch(e){}}
// Office tab: people in a pixel office, from #ofc-data (live pane). Desk/chair art and seats come
// from window.UNO_OFFICE; routes and lounge spots below must match assets/office/floor.webp.
(function(){var st=document.getElementById('ofc-st'),O=window.UNO_OFFICE;if(!st||!O)return;
var L=O.layout,PH=L.ph,PW=Math.round(56*PH/100),FRESH=1800000;
var ICON={bash:'<path d="M4 6l5 5-5 5M11 17h9"/>',edit:'<path d="M14 4l6 6L9 21H3v-6z"/>',read:'<circle cx="10" cy="10" r="6"/><path d="M15 15l5 5"/>',
 agent:'<path d="M4 12h14M13 6l6 6-6 6"/>',wait:'<path d="M9 9a3 3 0 1 1 4 2.8c-.7.3-1 .8-1 1.5V15"/><path d="M12 19h0"/>',err:'<path d="M12 5v9M12 19h0"/>',
 done:'<path d="M5 12l5 5 9-10"/>',think:'<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"/>'};
var TXT={bash:['running a command','รันคำสั่ง'],edit:['editing files','แก้ไฟล์'],read:['reading code','อ่าน / ค้นโค้ด'],agent:['handing off work','ส่งงานต่อ'],
 think:['working','กำลังทำงาน'],wait:['waiting for you','รอคุณตอบ'],err:['stopped by an error','หยุดเพราะ error'],done:['turn finished','ตอบรอบนั้นเสร็จ']};
var PLACE={WC:['restroom','ห้องน้ำ'],SRV:['server room','ห้อง Server'],BAR:['coffee bar','เคาน์เตอร์กาแฟ'],KIT:['kitchen','ห้องครัว'],DIN1:['dining table','โต๊ะกินข้าว'],
 DIN2:['dining table','โต๊ะกินข้าว'],ARC:['arcade','ตู้เกม'],BEAN:['bean bag','บีนแบ็ก'],SOFA:['sofa','โซฟา'],MAS:['massage chair','เก้าอี้นวด'],FOOS:['foosball','โต๊ะฟุตบอล'],DOOR:["Uno's door",'หน้าห้อง Uno'],
 BAR2:['coffee bar','เคาน์เตอร์กาแฟ'],DIN3:['dining table','โต๊ะกินข้าว'],SOFA2:['sofa','โซฟา'],BEAN2:['bean bag','บีนแบ็ก']};
function th(){return D.dataset.lang==='th'}
function tx(p){return th()?p[1]:p[0]}
function svg(k){return '<svg viewBox="0 0 24 24" aria-hidden="true">'+ICON[k]+'</svg>'}
function esc(s){return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function iconFor(m){var s=m.state,t=m.tool||'';if(s==='waiting')return 'wait';if(s==='error')return 'err';if(s==='done')return 'done';
 if(s==='running'){if(/^(Bash|BashOutput|KillShell)$/.test(t))return 'bash';if(/^(Edit|Write|MultiEdit|NotebookEdit)$/.test(t))return 'edit';
  if(/^(Read|Grep|Glob|LS|WebFetch|WebSearch)$/.test(t))return 'read';if(/^(Agent|Task)$/.test(t))return 'agent'}return 'think'}
function el(tag,cls,z){var e=document.createElement(tag);if(cls)e.setAttribute('class',cls);if(z!=null)e.style.zIndex=z;st.appendChild(e);return e}
function img(src,x,y,z){var e=el('img',null,z);e.src=src;e.alt='';e.style.left=x+'px';e.style.top=y+'px';return e}
img(O.floor,0,0,0).style.width='1024px';
L.desks.forEach(function(d,i){img(O.chairs[i],d.x,d.y,d.z-2);img(O.desks[i],d.x,d.y,d.z)});
img(O.ceo,L.ceo.x,L.ceo.y,L.ceo.z);
/* furniture painted into the floor: a clipped copy of the floor drawn at the furniture's depth hides people behind it */
(L.occluders||[]).forEach(function(k){var p=L.blocked[k];if(!p)return;var z=Math.round(Math.max.apply(null,p.map(function(q){return q[1]})));var e=img(O.floor,0,0,z);e.style.width='1024px';e.style.clipPath='polygon('+p.map(function(q){return q[0]+'px '+q[1]+'px'}).join(',')+')';e.style.pointerEvents='none'});
var fx=document.createElementNS('http://www.w3.org/2000/svg','svg');fx.setAttribute('class','ofc-fx');fx.setAttribute('viewBox','0 0 1024 1024');
fx.innerHTML='<path class="ofc-line" d=""/><circle class="ofc-env" r="7"/>';st.appendChild(fx);var line=fx.firstChild,env=fx.lastChild;
var ROLES={};document.querySelectorAll('.ofc-roles i').forEach(function(r){ROLES[r.dataset.who]=[r.dataset.en,r.dataset.th]});
var N=Object.keys(ROLES);
/* walk graph from layout.json (screen px on the 1024 floor): nodes, edges, wander spots; seats come from the desks */
var W=L.walk,NODE={},EDGE=[];for(var k in W.nodes)NODE[k]=W.nodes[k];NODE.U0=L.uno;L.desks.forEach(function(d,i){NODE['s'+(i+1)]=d.seat});
W.edges.forEach(function(e){EDGE.push([e[0],e[1]])});
var SPOT=W.spots.map(function(s){return [s[0],NODE[s[0]],'',s[1]]});
var ADJ={};EDGE.forEach(function(e){(ADJ[e[0]]=ADJ[e[0]]||[]).push(e[1]);(ADJ[e[1]]=ADJ[e[1]]||[]).push(e[0])});
function dd(a,b){return Math.hypot(NODE[a][0]-NODE[b][0],NODE[a][1]-NODE[b][1])}
function route(a,b){var dist={},prev={},done={};dist[a]=0;for(;;){var u=null;for(var k in dist)if(!done[k]&&(u===null||dist[k]<dist[u]))u=k;if(u===null||u===b)break;done[u]=1;
  (ADJ[u]||[]).forEach(function(v){var nd=dist[u]+dd(u,v);if(dist[v]==null||nd<dist[v]){dist[v]=nd;prev[v]=u}})}
 var out=[];for(var x=b;x!=null;x=prev[x])out.unshift(x);return out[0]===a?out:[a,b]}
/* people */
var C=N.map(function(n,i){var m=el('div','ofc-man');m.style.width=PW+'px';m.style.height=PH+'px';m.style.backgroundImage='url('+O.people+')';m.style.backgroundSize=(PW*7)+'px '+(PH*N.length)+'px';
 var tag=el('div','ofc-tag idle');tag.innerHTML='<span class="ofc-bub"></span><i class="ofc-tail"></i><b class="ofc-nm"></b>';tag.lastChild.textContent=n;
 var c={i:i,n:n,m:m,tag:tag,bub:tag.firstChild,x:0,y:0,path:[],at:null,goal:null,until:0,t:0,info:null,seen:false};
 if(i===0){c.uno=true;c.seat='U0';c.dz=L.ceo.z}else{c.seat='s'+i;c.dz=L.desks[i-1].z}
 m.onmouseenter=function(){tag.classList.add('hover')};m.onmouseleave=function(){tag.classList.remove('hover')};m.onclick=function(){SEL=n;panels()};return c});
function taken(k){return C.some(function(c){return c.goal===k||c.at===k})}
function pick(){var f=SPOT.map(function(s){return s[0]}).filter(function(k){return k!=='DOOR'&&k!=='SRV'&&!taken(k)});return f.length?f[Math.floor(Math.random()*f.length)]:null}
/* wander to a free place; when every place is taken, stay and try again in 2 s (nobody piles up at the bar) */
function wander(c){var g=pick();if(g)go(c,g);else c.until=Date.now()+2000;return g}
function spotOf(k){for(var i=0;i<SPOT.length;i++)if(SPOT[i][0]===k)return SPOT[i];return null}
function go(c,g){c.m.classList.remove('away');var p=route(c.at||c.last||c.seat,g);c.path=p.slice(1).map(function(k){return NODE[k]});c.at=null;c.goal=g;c.last=g;
 if(matchMedia('(prefers-reduced-motion: reduce)').matches){var e=c.path[c.path.length-1];c.x=e[0];c.y=e[1];c.path=[];arrive(c)}}
function jump(c,g){c.x=NODE[g][0];c.y=NODE[g][1];c.path=[];c.goal=g;c.last=g;arrive(c)}
function arrive(c){c.at=c.goal;c.goal=null;c.t=0;if(c.at===c.seat){if(c.uno)c.errand=null;return}
 if(c.uno&&c.errand&&c.at===c.errand.node){c.face='front';c.until=Date.now()+4000;deliver(c.errand);return}
 var sp=spotOf(c.at);c.face=sp?sp[3]:'front';
 if(c.at==='DOOR'){c.until=Date.now()+3500;return}
 /* offline: short stops so people keep walking around */c.until=Date.now()+(sp&&sp[3]==='door'?4000+Math.random()*4000:3000+Math.random()*5000);if(sp&&sp[3]==='door'){c.m.classList.add('away');read()}}
/* data */
var SEL='Uno',handSeen=null,QUEUE=[],BUSY=0,REPLAY=600000,LAST={};
setInterval(function(){if(QUEUE.length&&Date.now()>BUSY&&!C[0].errand){BUSY=Date.now()+1500;handOff(QUEUE.shift())}},500);
function data(){var out={m:{},h:[],t:{},w:[],n:[],p:[],x:[],open:0};document.querySelectorAll('#ofc-data .x').forEach(function(e){out.x.push(e.dataset)});document.querySelectorAll('#ofc-data .s').forEach(function(e){out.open+=+e.dataset.open||0});document.querySelectorAll('#ofc-data .p').forEach(function(e){out.p.push(e.dataset)});document.querySelectorAll('#ofc-data .m').forEach(function(e){var d=e.dataset,f=d.time&&Date.now()-Date.parse(d.time)<=FRESH;out.m[d.who]=f?d:null});
 document.querySelectorAll('#ofc-data .h').forEach(function(e){out.h.push(e.dataset)});document.querySelectorAll('#ofc-data .w').forEach(function(e){out.w.push(e.dataset)});document.querySelectorAll('#ofc-data .n').forEach(function(e){out.n.push(e.dataset)});document.querySelectorAll('#ofc-data .t').forEach(function(e){out.t[e.dataset.project+'/'+e.dataset.id]=e.dataset});return out}
var DATA=data(),ONLINE=false;
/* online: a Claude Code session is open (or any fresh line); then everyone sits, else everyone goes to the lounge */
/* who sits: Uno while a session is open; a member only while working (a fresh line) or receiving a hand-off */
function wants(c){return c.uno?ONLINE:!!(c.info||c.handoff)}
/* a failed server check (uno-report --serve, shown unless hidden in Settings): Iota goes to the server room */
function srvDown(){return S('srv','on')!=='off'&&DATA.x.length>0}
function goalOf(c){if(wants(c))return c.seat;if(c.n==='Iota'&&srvDown())return 'SRV';return null}
function online(){if(DATA.open>0)return true;for(var k in DATA.m)if(DATA.m[k])return true;return false}
function read(){DATA=data();ONLINE=online();DATA.h.slice().reverse().forEach(function(h){LAST[h.who]=h});
 C.forEach(function(c){var m=DATA.m[c.n];c.info=m;
  if(c.handoff){c.bub.innerHTML=svg('agent')+esc(tx(['new task','รับงาน']));c.tag.className='ofc-tag hand'}
  else if(m){var k=iconFor(m);c.bub.innerHTML=svg(k)+esc(m.task||'');c.tag.className='ofc-tag'+(k==='wait'?' alert':k==='err'?' err':k==='done'?' done':'')}
  else if(c.n==='Iota'&&srvDown()){c.bub.innerHTML=svg('err')+esc(tx(['server','Server']));c.tag.className='ofc-tag err'}
  else if(c.m.classList.contains('away')&&PLACE[c.at]){c.bub.innerHTML=esc(tx(['in the ','อยู่ใน'])+tx(PLACE[c.at]));c.tag.className='ofc-tag'}
  else{c.bub.innerHTML='';c.tag.className='ofc-tag idle'}
  var g=goalOf(c);
  if(!c.seen){c.seen=true;jump(c,g||pick()||c.seat);return}
  if(c.errand)return;
  if(g){if(c.goal!==g&&c.at!==g)go(c,g)}
  else if(c.at===c.seat||c.goal===c.seat||c.at==='SRV'||c.goal==='SRV')wander(c)});
 var keys=DATA.h.map(function(h){return h.time+'|'+h.who});
 if(handSeen===null){handSeen=keys;DATA.h.filter(function(h){return Date.now()-Date.parse(h.time)<=REPLAY}).slice(0,3).reverse().forEach(function(h){QUEUE.push(h)})}
 else{keys.forEach(function(k,i){if(handSeen.indexOf(k)<0)QUEUE.push(DATA.h[i])});handSeen=keys}
 panels()}
function handOff(h){var b=C.find(function(c){return c.n===h.who});if(!b||b.uno)return;LAST[b.n]=h;var a=C[0];
 b.handoff=true;if(b.at!==b.seat&&b.goal!==b.seat)go(b,b.seat);
 a.errand={h:h,b:b,node:'a'+b.i};if(!ONLINE||!NODE[a.errand.node]){a.errand=null;deliver({h:h,b:b});return}go(a,a.errand.node)}
function deliver(e){var b=e.b,a=C[0];
 var A0=[a.x,a.y-PH*.8],B0=[b.x,b.y-PH];line.setAttribute('d','M'+A0[0]+' '+A0[1]+' Q'+((A0[0]+B0[0])/2)+' '+(Math.min(A0[1],B0[1])-80)+' '+B0[0]+' '+B0[1]);line.classList.add('on');
 var len=line.getTotalLength(),t0=null;env.style.opacity=1;
 (function fly(ts){t0=t0||ts;var u=Math.min(1,(ts-t0)/1800),p=line.getPointAtLength(u*len);env.setAttribute('cx',p.x);env.setAttribute('cy',p.y);
  if(u<1)requestAnimationFrame(fly);else{env.style.opacity=0;setTimeout(function(){line.classList.remove('on')},5000);b.handoff=true;read();setTimeout(function(){b.handoff=false;read()},6000)}})(performance.now())}
/* hand-off timeline */
function hm(x){var d=new Date(x);return isNaN(d)?'':d.toLocaleTimeString(th()?'th-TH':'en-GB',{hour:'2-digit',minute:'2-digit'})}
var KIND={read:/^(Read|Grep|Glob|LS|WebFetch|WebSearch)$/,bash:/^(Bash|BashOutput|KillShell)$/,edit:/^(Edit|Write|MultiEdit|NotebookEdit)$/};
function handCard(h){var parts=[],n={read:0,bash:0,edit:0,other:0};
 (h.tools||'').split(',').forEach(function(x){if(!x)return;var p=x.split(':'),c=+p[1]||0,k='other';for(var q in KIND)if(KIND[q].test(p[0]))k=q;n[k]+=c});
 var line;
 if(h.start){parts.push(esc(tx(['started','เริ่ม']))+' '+esc(hm(h.start)));
  [['read',['read','อ่าน/ค้น']],['bash',['commands','รันคำสั่ง']],['edit',['edits','แก้ไฟล์']],['other',['other tools','อื่นๆ']]].forEach(function(k){if(n[k[0]])parts.push(svgSmall(k[0])+esc(tx(k[1])+' '+n[k[0]]))});
  if(h.end){var m=Math.max(0,Math.round((Date.parse(h.end)-Date.parse(h.start))/60000));parts.push('<b class="ofc-ok">'+esc(tx(['done','เสร็จ']))+' '+esc(hm(h.end))+' ('+m+' '+esc(tx(['min','นาที']))+')</b>')}
  else if(!h.closed&&Date.now()-Date.parse(h.last||h.start)<=FRESH)parts.push('<b class="ofc-run">'+esc(tx(['working','กำลังทำ']))+'</b>');
  else parts.push('<span class="muted">'+esc(tx(['outcome unknown','ไม่ทราบผล']))+'</span>');
  line=parts.join(' · ')}
 else line='<span class="muted">'+esc(Date.now()-Date.parse(h.time)<=FRESH&&!h.closed?tx(['not started yet','ยังไม่เริ่ม']):tx(['no work record','ไม่มีบันทึกการทำงาน']))+'</span>';
 return '<li><b>Uno → '+esc(h.who)+'</b> '+esc(h.desc)+'<div class="ofc-tl">'+line+'</div><span class="muted">'+esc(ago(h.time))+'</span></li>'}
function svgSmall(k){return ICON[k==='other'?'think':k]?'<svg class="ofc-ti" viewBox="0 0 24 24" aria-hidden="true">'+ICON[k==='other'?'think':k]+'</svg>':''}
/* panels */
function stateOf(c){if(!c.info)return ['i',!ONLINE?tx(['offline','ออฟไลน์']):c.uno?tx(['free, in his office','ว่าง (อยู่ในห้อง)']):tx(['free, taking a break','ว่าง (พักอยู่)'])];var k=iconFor(c.info);return [k==='wait'?'a':k==='err'?'e':'w',(c.info.task?c.info.task+' · ':'')+tx(TXT[k])]}
/* projects: chips filter the panels (shared with the Dashboard picker); panels group by project */
function proj(){var v=(document.getElementById('psel')||{}).value||'all';if(v==='all')return 'all';for(var i=0;i<DATA.p.length;i++)if(DATA.p[i].id===v)return DATA.p[i].name;return 'all'}
var OPEN={},MORE=false;try{OPEN=JSON.parse(S('ofc-open','{}'))||{}}catch(e){}
function isOpen(k,def){return Object.prototype.hasOwnProperty.call(OPEN,k)?OPEN[k]:def}
var RANK={escalated:3,'in-review':4,proposed:5},TS={escalated:['needs your decision','ต้องให้คุณตัดสินใจ'],'in-review':['waiting for your review or merge','รอคุณรีวิว / merge'],proposed:['waiting for your approval','รอคุณอนุมัติ']};
function head(k,name,n,open,err){return '<button type="button" class="gh" data-k="'+esc(k)+'" aria-expanded="'+open+'"><span>'+(open?'▾ ':'▸ ')+esc(name||'?')+(err?' <i class="ofc-dot"></i>':'')+'</span><span class="muted">'+n+'</span></button>'}
function chip(id,label,n,err,on){return '<button type="button" class="ofc-chip'+(on?' on':'')+(err?' err':'')+(n?'':' quiet')+'" data-p="'+esc(id)+'">'+esc(label)+(n?' <b>'+n+'</b>':'')+'</button>'}
function panels(){var P=proj(),inP=function(x){return P==='all'||x===P},w=0,a=0,ro=document.getElementById('ofc-roster'),items=[];ro.innerHTML='';
 C.forEach(function(c){var s=stateOf(c),pj=c.info&&c.info.project,dim=P!=='all'&&!!pj&&pj!==P;c.m.classList.toggle('dim',dim);c.tag.classList.toggle('dim',dim);
  if(s[0]==='i')a++;else if(s[0]==='w'){if(inP(pj))w++}else items.push({p:pj||'',r:s[0]==='e'?0:1,h:'<li class="ofc-n-'+s[0]+'"><b>'+esc(c.n)+'</b> · '+esc(s[1])+'</li>'});
  var bt=document.createElement('button');bt.type='button';if(c.n===SEL)bt.className='sel';
  bt.innerHTML='<span><b>'+esc(c.n)+'</b><small>'+esc(tx(ROLES[c.n]))+'</small></span><span class="s ofc-s-'+s[0]+'">'+esc(s[1])+'</span>';bt.onclick=function(){SEL=c.n;panels()};ro.appendChild(bt)});
 DATA.w.filter(function(x){return Date.now()-Date.parse(x.time)<=FRESH}).forEach(function(x){items.push({p:x.project,r:2,h:'<li class="ofc-n-a"><b>Uno</b> · '+esc(tx(['finished a turn, waiting for your reply','ตอบเสร็จ รอคำตอบจากคุณ']))+' <span class="muted">· '+(x.task?esc(x.task)+' · ':'')+esc(ago(x.time))+'</span></li>'})});
 if(S('srv','on')!=='off')DATA.x.forEach(function(x){items.push({p:x.project,r:0,h:'<li class="ofc-n-e"><b>'+esc(tx(['Server','Server']))+'</b> · '+esc(x.target)+' · '+esc(tx(['no answer since ','ไม่ตอบตั้งแต่ ']))+esc(hm(x.since))+' <span class="muted">('+esc(tx(['could be the network or VPN','อาจเป็นที่เครือข่ายหรือ VPN']))+')</span></li>'})});
 DATA.n.forEach(function(x){items.push({p:x.project,r:RANK[x.status]||5,h:'<li class="ofc-n-t"><b>'+esc(x.id)+'</b> '+esc(x.title)+'<br><span class="muted">'+esc(tx(TS[x.status]||['','']))+'</span></li>'})});
 var cnt={},errp={},groups={},order=[];items.forEach(function(i){cnt[i.p]=(cnt[i.p]||0)+1;if(i.r===0)errp[i.p]=1;if(inP(i.p)){if(!groups[i.p]){groups[i.p]=[];order.push(i.p)}groups[i.p].push(i)}});
 var top=function(p){return Math.min.apply(null,groups[p].map(function(i){return i.r}))};order.sort(function(x,y){return top(x)-top(y)||x.localeCompare(y)});
 var html=order.map(function(pj,gi){var g=groups[pj].sort(function(x,y){return x.r-y.r}),k='n:'+pj,op=P!=='all'||isOpen(k,gi<2);
  return '<div class="ofc-g">'+head(k,pj,g.length,op,errp[pj])+(op?'<ul>'+g.map(function(i){return i.h}).join('')+'</ul>':'')+'</div>'}).join('');
 if(P==='all'){var quiet=DATA.p.filter(function(p){return !cnt[p.name]}).map(function(p){return p.name});
  if(quiet.length)html+='<p class="ofc-quiet">'+esc(tx([quiet.length+' with nothing for you: ','ไม่มีเรื่องให้ดู '+quiet.length+' โปรเจกต์: ']))+esc(quiet.join(', '))+'</p>'}
 document.getElementById('ofc-must').innerHTML=html||'<p class="muted">'+esc(tx(['Nothing','ไม่มี']))+'</p>';
 var hg={},horder=[];DATA.h.forEach(function(h){if(!inP(h.project))return;if(!hg[h.project]){hg[h.project]=[];horder.push(h.project)}hg[h.project].push(h)});
 document.getElementById('ofc-hand').innerHTML=horder.map(function(pj,gi){var k='h:'+pj,op=P!=='all'||isOpen(k,gi<1),full=isOpen('hm:'+pj,false),list=hg[pj],show=full?list:list.slice(0,3);
  return '<div class="ofc-g">'+head(k,pj,list.length,op,false)+(op?'<ol>'+show.map(handCard).join('')+'</ol>'+(list.length>3?'<button type="button" class="ofc-more" data-k="hm:'+esc(pj)+'" aria-expanded="'+full+'">'+esc(full?tx(['Show fewer','ย่อ']):tx(['+'+(list.length-3)+' more','+ อีก '+(list.length-3)+' รายการ']))+'</button>':''):'')+'</div>'}).join('')||'<p class="muted">'+esc(tx(['No hand-offs yet','ยังไม่มีการส่งงาน']))+'</p>';
 var ps=DATA.p,many=ps.length>10,vis=ps.filter(function(p){return !many||MORE||cnt[p.name]||p.name===P||Date.now()-Date.parse(p.last)<=86400000}),hid=ps.length-vis.length;
 document.getElementById('ofc-chips').innerHTML=chip('all',tx(['All projects','ทุกโปรเจกต์']),items.length,0,P==='all')+vis.map(function(p){return chip(p.id,p.name,cnt[p.name]||0,errp[p.name],p.name===P)}).join('')+
  (hid?'<button type="button" class="ofc-chip quiet" data-more="1">'+esc(tx(['Others','อื่นๆ']))+' <b>'+hid+'</b></button>':'')+(many&&MORE?'<button type="button" class="ofc-chip quiet" data-more="0">'+esc(tx(['Fewer','ย่อ']))+'</button>':'');
 if(P!=='all'&&C.some(function(c){return c.m.classList.contains('dim')}))document.getElementById('ofc-chips').insertAdjacentHTML('beforeend','<span class="ofc-dimnote">'+esc(tx(['Faded: working for another project','จาง = ทำงานให้โปรเจกต์อื่น']))+'</span>');
 document.getElementById('ofc-stats').innerHTML=[[w,['Working','กำลังทำงาน'],['Including Uno','รวม Uno']],[items.filter(function(i){return inP(i.p)}).length,['Needs you','ต้องดู'],['Replies, approvals, reviews, errors','รอคุณตอบ อนุมัติ รีวิว หรือ error']],
  ONLINE?[a,['Free','ว่าง'],['No task now, taking a break','ยังไม่มีงาน กำลังพัก']]:[a,['Offline','ออฟไลน์'],['No Claude Code session open','ไม่มี session ของ Claude Code เปิดอยู่']]].map(function(x){return '<div class="ofc-stat"><b class="n">'+x[0]+'</b><b>'+esc(tx(x[1]))+'</b><span>'+esc(tx(x[2]))+'</span></div>'}).join('');
 var c=C.find(function(x){return x.n===SEL}),s=stateOf(c),where=c.at===c.seat?(c.uno?tx(["Uno's office",'ห้อง Uno']):tx(['at the desk','ที่โต๊ะ'])):c.errand&&c.at===c.errand.node?tx(["at "+c.errand.b.n+"'s desk",'ที่โต๊ะ '+c.errand.b.n]):c.at&&PLACE[c.at]?tx(PLACE[c.at]):tx(['walking','กำลังเดิน']);
 document.getElementById('ofc-detail').innerHTML='<div><b style="font-size:17px">'+esc(c.n)+'</b><small>'+esc(tx(ROLES[c.n]))+'</small></div><div><small>'+esc(tx(['Now','ตอนนี้']))+'</small>'+esc(s[1])+
  (c.info&&c.info.project?' <span class="muted">· '+esc(c.info.project)+'</span>':'')+'</div><div><small>'+esc(tx(['Where','อยู่ที่']))+'</small>'+esc(where)+'</div>'+(LAST[c.n]?'<div><small>'+esc(tx(['Last task from Uno','งานล่าสุดจาก Uno']))+'</small>'+esc(LAST[c.n].desc)+' <span class="muted">· '+esc(ago(LAST[c.n].time))+'</span></div>':'');
 var bar=document.getElementById('ofc-stagebar'),pick2=(c.info&&c.info.task)?c:C.find(function(x){return x.info&&x.info.task}),task=pick2&&DATA.t[pick2.info.project+'/'+pick2.info.task];
 if(!task){bar.hidden=true}else{bar.hidden=false;var ST=['proposed','ready','in-progress','in-review','done'],SN=[['Proposed','เสนอ'],['Ready','พร้อมทำ'],['In progress','กำลังทำ'],['In review','รอรีวิว'],['Done','เสร็จ']],at=ST.indexOf(task.status);
  bar.innerHTML='<h3>'+esc(task.id)+' · '+esc(task.title)+' <span class="muted" style="font-weight:400;font-size:12px">tasks.md · '+esc(task.status)+'</span></h3><ol>'+ST.map(function(x,i){return '<li class="'+(at<0?'':i<at?'done':i===at?'now':'')+'"><small>'+(i+1)+'</small><b>'+esc(tx(SN[i]))+'</b></li>'}).join('')+'</ol>'}}
document.getElementById('ofc-chips').onclick=function(e){var b=e.target.closest('button');if(!b)return;if(b.dataset.more){MORE=b.dataset.more==='1';panels();return}
 if(b.dataset.p)showP(b.dataset.p,true)};
document.querySelectorAll('#ofc-must,#ofc-hand').forEach(function(box){box.onclick=function(e){var b=e.target.closest('button[data-k]');if(!b)return;
 OPEN[b.dataset.k]=b.getAttribute('aria-expanded')!=='true';put('ofc-open',JSON.stringify(OPEN));panels()}});
document.addEventListener('uno-proj',panels);window.unoOfficeRead=function(){read()};
document.getElementById('ofc-legend').innerHTML=['bash','edit','read','agent','think','wait','err','done'].map(function(k){return '<span>'+svg(k)+esc(tx(TXT[k]))+'</span>'}).join('');
/* motion */
var last=performance.now();
function step(now){var dt=Math.min(.1,(now-last)/1000),ms=Date.now();last=now;
 C.forEach(function(c){var f=0,h=PH,top,z;c.t+=dt;
  var ox=0,oy=0;
  if(c.path.length){var p=c.path[0],ex=p[0]-c.x,ey=p[1]-c.y,d=Math.hypot(ex,ey),mv=80*dt;
   /* someone just ahead or beside: wait up to 1.5 s, then go on so nobody gets stuck. Between two walkers
      only the later member waits, so two people never wait for each other. */
   var ahead=d>0&&C.some(function(o){if(o===c||o.at===o.seat||o.m.classList.contains('away'))return false;
     if(o.path.length&&!o.wait&&o.i>c.i)return false;var qx=o.x-c.x,qy=o.y-c.y;return Math.hypot(qx,qy)<16&&(qx*ex+qy*ey)>=0});
   if(ahead&&!(c.pass>ms)&&(c.wait||0)<1.5){c.wait=(c.wait||0)+dt;f=(ey>0.01?1:3)}
   else{if((c.wait||0)>=1.5)c.pass=ms+1500;c.wait=0;if(d<=mv){c.x=p[0];c.y=p[1];c.path.shift();if(!c.path.length)arrive(c)}else{c.x+=ex/d*mv;c.y+=ey/d*mv}
    f=(ey>0.01?1:3)+Math.floor(c.t*6)%2}
   /* each person keeps 4 px to one side of the line, so two on one edge do not cover each other */
   if(d>0){var sd=c.i%2?4:-4;ox=-ey/d*sd;oy=ex/d*sd}
   top=c.y+oy-PH;z=Math.round(c.y)}
  else if(c.at===c.seat){h=Math.round(PH*(c.uno?.72:.75));top=c.y-h;z=c.uno?L.ceo.z-10:c.dz-1}
  else{f=c.face==='back'?3:0;top=c.y-PH;z=Math.round(c.y);
   if(c.uno&&c.errand&&c.at===c.errand.node){if(ms>c.until){var back=ONLINE?c.seat:pick();c.errand.node=null;if(back){go(c,back);if(back!==c.seat)c.errand=null}else{c.errand=null;c.until=ms+2000}}}
   else if(ms>c.until&&!goalOf(c))wander(c)}
  c.m.style.backgroundPosition=(-f*PW)+'px '+(-c.i*PH)+'px';c.m.style.height=h+'px';c.m.style.left=(c.x+ox-PW/2)+'px';c.m.style.top=top+'px';c.m.style.zIndex=z;
  c.tag.style.left=(c.x+ox)+'px';c.tag.style.top=(top-2)+'px'});
 requestAnimationFrame(step)}
var sc=document.getElementById('ofc-sc'),zoom=false;
function fit(){var w=sc.clientWidth;if(!w)return;var s=w/1024;if(!zoom){st.style.transform='scale('+s+')';return}var z=s*2.6;st.style.transform='translate('+(w/2-820*z)+'px,'+(w/2-400*z)+'px) scale('+z+')'}
if(window.ResizeObserver)new ResizeObserver(fit).observe(sc);fit();
document.getElementById('ofc-zoom').onclick=function(){zoom=!zoom;this.setAttribute('aria-pressed',zoom);fit()};
document.getElementById('ofc-names').onclick=function(){this.setAttribute('aria-pressed',st.classList.toggle('names'))};
document.querySelectorAll('#lang button').forEach(function(b){b.addEventListener('click',function(){read();document.getElementById('ofc-legend').innerHTML=['bash','edit','read','agent','think','wait','err','done'].map(function(k){return '<span>'+svg(k)+esc(tx(TXT[k]))+'</span>'}).join('')})});
read();setInterval(read,1000);requestAnimationFrame(step)})();
"#;


/// The Settings tab's editing half (v0.5.52): menu, project chips, then, on a live page with a
/// token, unlock, change tracking, review and save over `/api`.
pub(crate) const SETTINGS_JS: &str = r#"
(function(){var root=document.getElementById('settings');if(!root)return;
function $(id){return document.getElementById(id)}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function B(en,th){return '<span class="l-en">'+esc(en)+'</span><span class="l-th">'+esc(th)+'</span>'}
function sec(id){root.querySelectorAll('.smi').forEach(b=>{var on=b.dataset.sec===id;b.classList.toggle('on',on);b.setAttribute('aria-current',on)});
 root.querySelectorAll('[data-pane]').forEach(p=>p.hidden=p.dataset.pane!==id)}
root.querySelectorAll('.smi').forEach(b=>b.onclick=()=>sec(b.dataset.sec));
function proj(n){root.querySelectorAll('.schips .chip').forEach(c=>{var on=c.dataset.sp===n;c.classList.toggle('on',on);c.setAttribute('aria-pressed',on)});
 root.querySelectorAll('.sproj').forEach(p=>p.hidden=p.dataset.proj!==n)}
root.querySelectorAll('.schips .chip').forEach(c=>c.onclick=()=>proj(c.dataset.sp));
var TOKEN=((document.querySelector('meta[name="uno-token"]')||{}).content)||'';
if(!(window.UNO_LIVE&&TOKEN))return;
var st={unlocked:false,until:0,revs:{},snap:null,pending:[],tm:null,mt:null};
var FILES={registry:'projects.yaml',preview:'project-profile.md',zones:'zones',team:'team-models.json',auto:'settings.json'};
async function api(m,u,b){var o={method:m,credentials:'same-origin',headers:{}};
 if(m==='POST'){o.headers['Content-Type']='application/json';o.headers['X-UNO-Token']=TOKEN;o.body=JSON.stringify(b||{})}
 var r=await fetch(u,o),j=null;try{j=await r.json()}catch(e){}return {s:r.status,j:j}}
function fmt(s){return Math.floor(s/60)+':'+('0'+(s%60)).slice(-2)}
function msg(html){var m=$('s-msg');m.innerHTML=html;m.hidden=false;if(st.mt)clearTimeout(st.mt);st.mt=setTimeout(()=>m.hidden=true,9000)}
// ---- what is on the page
function hostEntries(v){var d=0,c='';for(var i=0;i<v.length;i++){var ch=v[i];if(ch==='('||ch==='<')d++;else if(ch===')'||ch==='>')d=Math.max(0,d-1);else if(d===0)c+=ch}
 return c.split(/[, ]/).map(x=>x.trim().replace(/^`+|`+$/g,'')).filter(x=>x&&x.toLowerCase()!=='none')}
var PROT=['.uno/zones','.uno/audit.log'];
function btn(cls){return '<button type="button" class="'+cls+'" aria-label="Remove"'+(st.unlocked?'':' disabled')+'>×</button>'}
function tag(h,add){return '<span class="stag'+(add?' add':'')+'" data-h="'+esc(h)+'"><code>'+esc(h)+'</code>'+btn('stx')+'</span>'}
function zitem(p,fixed,add){return '<li class="szi'+(fixed?' fixed':'')+(add?' add':'')+'" data-path="'+esc(p)+'"><code>'+esc(p)+'</code>'+(fixed?'':btn('szx'))+'</li>'}
function levelRule(){root.querySelectorAll('.sproj').forEach(p=>{var t=p.querySelector('select[data-field=tier]'),l3=p.querySelector('.slv button[data-v=L3]');
 if(t&&l3)l3.disabled=!st.unlocked||t.value==='sensitive'})}
function enable(on){root.querySelectorAll('[data-file],[data-auto]').forEach(el=>{
 if(el.hasAttribute('data-locked')){el.disabled=true;return}
 if(/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName))el.disabled=!on;else el.querySelectorAll('button').forEach(b=>b.disabled=!on)});levelRule()}
function clearErrs(){root.querySelectorAll('.fe').forEach(x=>x.remove())}
function fill(snap){st.snap=snap;var reg={};snap.registry.forEach(e=>reg[e.name]=e);clearErrs();
 root.querySelectorAll('[data-file]').forEach(el=>{var f=el.dataset.file,p=el.dataset.project,fd=el.dataset.field,v;
  if(el.classList.contains('sadd'))return;
  if(f==='zones'){var z=snap.zones[p];if(!z)return;var list=fd==='forbidden'?z.forbidden:z.review;
   el.innerHTML=list.map(x=>zitem(x,fd==='forbidden'&&PROT.indexOf(x)>=0)).join('');
   var n=el.parentNode.querySelector('.szn');if(n)n.textContent=list.length+' path';return}
  if(f==='team'){v=fd==='local_fallback'?(snap.team_fallback||'sonnet'):(snap.team[fd]||'auto')}
  else if(f==='registry'){var e=reg[p];if(!e)return;v=e[fd]}else{var m=snap.preview[p];if(!m)return;v=m[fd]}
  if(v===undefined)return;
  if(el.classList.contains('shosts')){el.dataset.old=v;el.querySelectorAll('.stag').forEach(x=>x.remove());
   var inp=el.querySelector('.sadd');hostEntries(v).forEach(h=>inp.insertAdjacentHTML('beforebegin',tag(h)));return}
  if(el.classList.contains('slv')){el.dataset.old=v;el.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===v));return}
  if(el.tagName==='SELECT'&&![].some.call(el.options,o=>o.value===v))el.add(new Option(v,v));
  el.value=v;el.dataset.old=v});
 enable(st.unlocked);dirty()}
// The live page swaps #s-team whole: carry unsaved picks over and re-enable the new selects.
function teamKeep(){var d={};root.querySelectorAll('select[data-file=team]').forEach(el=>{if(el.value!==el.dataset.old)d[el.dataset.field]=el.value});return d}
function teamRestore(d){root.querySelectorAll('select[data-file=team]').forEach(el=>{if(d[el.dataset.field]!==undefined)el.value=d[el.dataset.field]});enable(st.unlocked);dirty()}
window.unoTeam={keep:teamKeep,restore:teamRestore};
function revert(){if(st.snap)fill(st.snap);else dirty()}
// ---- changes
function pressed(el){var b=el.querySelector('button[aria-pressed=true]');return b?b.dataset.v:''}
function collect(){var out=[];
 root.querySelectorAll('[data-file]').forEach(el=>{var f=el.dataset.file,p=el.dataset.project,fd=el.dataset.field;
  if(el.classList.contains('sadd'))return;
  if(el.classList.contains('szl')){el.querySelectorAll('li.add,li.rm').forEach(li=>{var path=li.dataset.path,rm=li.classList.contains('rm');
   out.push({file:f,project:p,field:fd,old:rm?path:'',new:rm?'':path,el:li,need:rm&&fd==='forbidden'?path:''})});return}
  if(el.classList.contains('shosts')){if(el.querySelector('.stag.add,.stag.rm')){
   var keep=[].filter.call(el.querySelectorAll('.stag'),t=>!t.classList.contains('rm')).map(t=>t.dataset.h);
   out.push({file:f,project:p,field:fd,old:el.dataset.old,new:keep.join(', ')||'none',el:el,need:''})}return}
  var cur=el.classList.contains('slv')?pressed(el):el.value;
  if(cur!==el.dataset.old)out.push({file:f,project:p,field:fd,old:el.dataset.old,new:cur,el:el,need:(f==='preview'&&fd==='Data'&&cur==='fake')?p:''})});
 var a=$('s-auto');if(a&&a.value!==a.dataset.old)out.push({auto:true,file:'auto',project:'',field:'auto-lock',old:a.dataset.old,new:a.value,el:a,need:''});
 return out}
function plural(n){return n+' change'+(n>1?'s':'')}
function dirty(){var ch=collect();clearErrs();
 root.querySelectorAll('.dirty').forEach(x=>x.classList.remove('dirty'));
 ch.forEach(c=>(c.el.closest('label.sf')||c.el).classList.add('dirty'));
 var ps=[];ch.forEach(c=>{if(c.project&&ps.indexOf(c.project)<0)ps.push(c.project)});var n=ch.length;
 $('s-bar').hidden=!n;
 if(n)$('s-bart').innerHTML=ps.length===1?B(plural(n)+' in '+ps[0]+' · not saved yet','เปลี่ยน '+n+' ค่าใน '+ps[0]+' · ยังไม่ได้บันทึก')
  :B(plural(n)+' · not saved yet','เปลี่ยน '+n+' ค่า · ยังไม่ได้บันทึก')}
function addItem(inp){var v=inp.value.trim();if(!v)return;var box=inp.parentNode;
 if(inp.dataset.file==='zones'){var ul=box.querySelector('.szl');
  if(![].some.call(ul.querySelectorAll('li:not(.rm)'),li=>li.dataset.path===v))ul.insertAdjacentHTML('beforeend',zitem(v,false,true))}
 else if(![].some.call(box.querySelectorAll('.stag:not(.rm)'),t=>t.dataset.h===v))inp.insertAdjacentHTML('beforebegin',tag(v,true));
 inp.value='';dirty()}
root.addEventListener('click',function(e){var b=e.target.closest('button');if(!b||b.disabled)return;
 if(b.closest('.slv')){b.parentNode.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));levelRule();dirty();return}
 if(b.classList.contains('szx')||b.classList.contains('stx')){var it=b.closest('.szi,.stag');if(it.classList.contains('add'))it.remove();else it.classList.toggle('rm');dirty()}});
function onEdit(e){var t=e.target;if(t.classList.contains('sadd')){if(e.type==='change')addItem(t);return}
 if(t.matches('[data-file],[data-auto]')){levelRule();dirty()}}
root.addEventListener('input',onEdit);root.addEventListener('change',onEdit);
root.addEventListener('keydown',function(e){if(e.key==='Enter'&&e.target.classList.contains('sadd')){e.preventDefault();addItem(e.target)}});
// ---- lock
function tickLock(){if(!st.unlocked)return;var s=Math.ceil((st.until-Date.now())/1000);if(s<=0){setLock(0,true);return}$('s-left').textContent=fmt(s)}
function setLock(secs,expired){var was=st.unlocked,had=was&&collect().length>0;st.unlocked=secs>0;st.until=Date.now()+secs*1000;
 $('s-lock').dataset.state=st.unlocked?'unlocked':'locked';
 if(st.tm){clearInterval(st.tm);st.tm=null}
 if(st.unlocked){tickLock();st.tm=setInterval(tickLock,1000)}
 enable(st.unlocked);
 if(was&&!st.unlocked){revert();if(had)msg(B(expired?'Time ran out, locked again. Unsaved changes were dropped.':'Locked. Unsaved changes were dropped.',expired?'หมดเวลา ล็อกอีกครั้งแล้ว ค่าที่ยังไม่บันทึกถูกยกเลิก':'ล็อกแล้ว ค่าที่ยังไม่บันทึกถูกยกเลิก'))}}
async function lockNow(){try{await api('POST','/api/lock',{})}catch(e){}setLock(0)}
// ---- security pane
function fileOf(l){return !l?'':l==='registry'?'projects.yaml':l.indexOf('profile:')===0?'project-profile.md':l.indexOf('zones:')===0?'zones':l==='team'?'team-models.json':''}
function histText(h){if(h.kind==='change'){var a=h.old===''?'+ '+h.new:h.new===''?'− '+h.old:h.old+' → '+h.new;return esc((h.project?h.project+' · ':'')+h.field+' '+a)}
 if(h.kind==='unlock-ok')return B('Unlocked','ปลดล็อกสำเร็จ');if(h.kind==='unlock-fail')return B('Wrong code','ใส่รหัสผิด');
 if(h.kind==='rollback')return B('A save was rolled back','ย้อนการบันทึก');if(h.kind==='rollback-failed')return B('Rollback failed, check the file','ย้อนกลับไม่สำเร็จ ตรวจไฟล์');return esc(h.kind||'')}
function paintSec(d){$('s-paired').innerHTML=d.setup?B('Paired','ผูกแล้ว'):B('Not paired yet','ยังไม่ได้ผูก');
 $('s-recov-left').innerHTML=d.setup?B(d.codes_left+' left',(d.codes_left)+' รหัสที่เหลือ'):'—';
 var a=$('s-auto');a.value=String(d.auto_lock);a.dataset.old=String(d.auto_lock);
 var h=(d.history||[]).slice(0,20).map(x=>'<div class="shist"><span class="when">'+esc(x.time||'')+'</span><span class="what">'+histText(x)+'</span>'+(fileOf(x.file)?'<code>'+fileOf(x.file)+'</code>':'')+'</div>').join('');
 $('s-hist').innerHTML=h||'<p class="muted">'+B('No changes yet','ยังไม่มีประวัติ')+'</p>'}
async function load(){var r;try{r=await api('GET','/api/settings')}catch(e){return}
 if(r.s!==200||!r.j)return;var d=r.j;st.revs=d.revs||{};paintSec(d);fill(d.snapshot);setLock(d.unlocked?d.remaining:0)}
// ---- unlock dialog
var rec=false;
function uerr(html){var e=$('s-uerr');e.hidden=!html;e.innerHTML=html||'';$('s-code').setAttribute('aria-invalid',html?'true':'false')}
function umode(){var c=$('s-code');c.maxLength=rec?24:6;c.setAttribute('inputmode',rec?'text':'numeric');c.classList.toggle('rec',rec);
 $('s-ulab').innerHTML=rec?B('Recovery code','รหัสสำรอง'):B('6-digit code','รหัส 6 หลัก');$('s-recov').innerHTML=rec?B('the 6-digit code','รหัส 6 หลัก'):B('recovery code','รหัสสำรอง')}
$('s-unlock').onclick=function(){rec=false;umode();$('s-code').value='';uerr('');$('s-udlg').showModal();$('s-code').focus()};
$('s-ucancel').onclick=()=>$('s-udlg').close();
$('s-recov').onclick=function(e){e.preventDefault();rec=!rec;umode();$('s-code').value='';uerr('');$('s-code').focus()};
$('s-code').oninput=function(){if(!rec)this.value=this.value.replace(/\D/g,'').slice(0,6)};
$('s-uform').onsubmit=async function(e){e.preventDefault();var code=$('s-code').value.trim();if(!code)return;var go=$('s-ugo');go.disabled=true;var r;
 try{r=await api('POST','/api/unlock',{code:code})}catch(x){go.disabled=false;uerr(B('Cannot reach the server.','เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'));return}
 go.disabled=false;var j=r.j||{};
 if(r.s===200){$('s-udlg').close();await load();return}
 $('s-code').value='';$('s-code').focus();
 if(r.s===401)uerr(j.left>0?B('Wrong or expired code · '+j.left+' more '+(j.left>1?'tries':'try')+' before a pause (5 min the first time, doubling each time up to 24 h)','รหัสไม่ถูกต้องหรือหมดเวลาแล้ว · ลองได้อีก '+j.left+' ครั้ง ก่อนพัก (ครั้งแรก 5 นาที แล้วเพิ่มเป็นสองเท่าทุกครั้ง สูงสุด 24 ชั่วโมง)')
  :B('Wrong or expired code · unlocking is paused · a recovery code still works','รหัสไม่ถูกต้องหรือหมดเวลาแล้ว · พักการปลดล็อก · รหัสสำรองยังใช้ได้'));
 else if(r.s===429)uerr(B('Too many wrong codes · try again in '+fmt(j.secs||0)+' · a recovery code still works now','ใส่รหัสผิดหลายครั้ง · ลองใหม่ได้ใน '+fmt(j.secs||0)+' · ตอนนี้ใช้รหัสสำรองได้'));
 else if(r.s===403&&j.error==='not-default-folders')uerr(B('Editing works only when --data and --uno are the default folders (~/UNO/data, ~/UNO/uno).','แก้ค่าได้เฉพาะเมื่อ --data และ --uno เป็นโฟลเดอร์ปกติ (~/UNO/data, ~/UNO/uno)'));
 else if(r.s===409)uerr(B('Not paired yet. Run uno-report --setup-auth in a Terminal.','ยังไม่ได้ผูกแอป · รัน uno-report --setup-auth ใน Terminal'));
 else if(r.s===403)uerr(B('This page is out of date. Reload it and try again.','หน้านี้เก่าไปแล้ว · โหลดหน้าใหม่แล้วลองอีกครั้ง'));
 else uerr(B('Cannot unlock now (HTTP '+r.s+').','ปลดล็อกไม่ได้ในตอนนี้ (HTTP '+r.s+')'))};
$('s-lockbtn').onclick=lockNow;
// ---- review and save
var EFX={autonomy:{L1:['Uno only proposes; you apply the changes','Uno เสนออย่างเดียว คุณเป็นคนลงมือ'],L2:['Uno can open PRs; you still review every PR','Uno เปิด PR ได้เอง คุณยังรีวิวทุก PR'],L3:['Uno merges low-risk changes itself','Uno merge เองเมื่อเสี่ยงต่ำ']}};
function effect(c){var f=c.field,p=c.project,n=c.new;
 if(c.auto)return B('The next unlock lasts '+n+' min.','ครั้งหน้าที่ปลดล็อกจะแก้ได้ '+n+' นาที');
 if(c.file==='team')return B('Takes effect the next time you start uno','มีผลเมื่อเปิด uno ครั้งถัดไป');
 if(c.file==='registry'){
  if(f==='autonomy'){var x=EFX.autonomy[n]||['',''];return B(x[0]+' · applies from the next session of '+p,x[1]+' · มีผลกับ session ถัดไปของ '+p)}
  if(f==='tier')return B('Changes which UNO rules apply to '+p+' (a sensitive tier caps autonomy at L2).','เปลี่ยนกฎที่ UNO ใช้กับ '+p+' (tier sensitive จำกัดที่ L2)');
  return B('Recorded in the registry; it does not change what members may do.','บันทึกในทะเบียน ไม่เปลี่ยนสิ่งที่สมาชิกทำได้')}
 if(c.file==='preview'){
  if(f==='Allowed hosts')return B('doc_capture and Delta may open these hosts.','doc_capture และ Delta เปิด host เหล่านี้ได้');
  if(f==='Health')return B('The server check tries this address every minute.','ระบบเช็ก Server ลองที่อยู่นี้ทุกนาที');
  if(f==='Data')return n==='fake'?B('Tells UNO every record in the preview is fake, so tests may use it. Your name and the date are recorded.','บอก UNO ว่าทุกรายการใน preview เป็นข้อมูลปลอม จึงใช้ทดสอบได้ · บันทึกชื่อและวันที่ของคุณ'):B('UNO treats the preview data as real again.','UNO ถือว่าข้อมูลใน preview เป็นข้อมูลจริงอีกครั้ง');
  return B('Used when members start and open the preview app.','ใช้ตอนสมาชิกเปิดแอปจำลอง')}
 var add=c.old==='';
 if(f==='forbidden')return add?B('Members cannot edit this path at all.','สมาชิกแก้ path นี้ไม่ได้เลย'):B('Members can edit this path again.','สมาชิกแก้ path นี้ได้อีกครั้ง');
 return add?B('Edits here need Epsilon to check them.','การแก้ที่นี่ต้องให้ Epsilon ตรวจ'):B('Edits here no longer need Epsilon.','การแก้ที่นี่ไม่ต้องให้ Epsilon ตรวจแล้ว')}
function row(c,i){var tr=c.file==='team'&&c.el.closest('tr'),lab=c.auto?B('Auto-lock after unlock','ล็อกเองหลังปลดล็อก'):tr?'<b>'+esc(tr.dataset.member)+' · '+esc(c.field)+'</b>':c.file==='team'?'<b>'+esc(c.field)+'</b>':'<b>'+esc(c.project)+' · '+esc(c.field)+'</b>';
 var sfx=c.auto?' min':'';var d='';
 if(c.old!=='')d+='<s>'+esc(c.old+sfx)+'</s>';if(c.old!==''&&c.new!=='')d+='<span aria-hidden="true">→</span>';
 d+=c.new!==''?'<span class="nw">'+esc(c.new+sfx)+'</span>':'<span class="muted">'+B('removed','ลบออก')+'</span>';
 var conf='';if(c.need){var lab2=c.file==='zones'?B('Type the path to confirm removing it from forbidden','พิมพ์ path เพื่อยืนยันการลบออกจาก forbidden'):B('Type the project name to confirm every record is fake','พิมพ์ชื่อโครงการเพื่อยืนยันว่าทุกรายการเป็นข้อมูลปลอม');
  conf='<label class="sf"><span>'+lab2+'</span><input type="text" class="sconf" data-need="'+esc(c.need)+'" placeholder="'+esc(c.need)+'" autocomplete="off"></label>'}
 return '<div class="scr" data-i="'+i+'"><div class="scr-h"><span>'+lab+'</span><code>'+FILES[c.file]+'</code></div><div class="scr-d">'+d+'</div><span class="muted small">'+effect(c)+'</span>'+conf+'<p class="serr" hidden></p></div>'}
function checkConf(){$('s-csave').disabled=![].every.call($('s-cbody').querySelectorAll('.sconf'),i=>i.value===i.dataset.need)}
function cerr(html){var e=$('s-cerr');e.hidden=!html;e.innerHTML=html||''}
function review(){var ch=collect();if(!ch.length)return;st.pending=ch;var n=ch.length;
 $('s-ctitle').innerHTML=B('Save '+plural(n)+'?','บันทึก '+n+' การเปลี่ยนแปลง?');
 $('s-cbody').innerHTML=ch.map(row).join('');cerr('');checkConf();$('s-cdlg').showModal()}
function fieldErr(c,html){var host=c.el.closest('.szbox')||c.el.closest('.shosts')||c.el.closest('label.sf')||c.el,p=document.createElement('p');
 p.className='serr fe';p.setAttribute('role','alert');p.innerHTML=html;if(host.classList.contains('szbox'))host.appendChild(p);else host.insertAdjacentElement('afterend',p)}
async function save(){var ch=st.pending;if(!ch.length)return;var go=$('s-csave');go.disabled=true;cerr('');
 var conf={};[].forEach.call($('s-cbody').querySelectorAll('.sconf'),i=>conf[i.closest('.scr').dataset.i]=i.value);
 var body={changes:[],revs:st.revs},map=[],hasAuto=false;
 ch.forEach((c,i)=>{if(c.auto){body.auto_lock=+c.new;hasAuto=true;return}
  var o={file:c.file,project:c.project,field:c.field,old:c.old,new:c.new};if(c.need)o.confirm=conf[i];map.push(i);body.changes.push(o)});
 var r;try{r=await api('POST','/api/settings',body)}catch(e){cerr(B('Cannot reach the server. Nothing was saved.','เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ยังไม่ได้บันทึกอะไร'));checkConf();return}
 var j=r.j||{};
 if(r.s===200){$('s-cdlg').close();var n=(j.saved||0)+(hasAuto?1:0);await load();msg(B('Saved '+plural(n)+'.','บันทึกแล้ว '+n+' ค่า'));return}
 if(r.s===422){if(j.errors){j.errors.forEach(er=>{var c=ch[map[er.index]];if(!c)return;var h=B(er.en,er.th);fieldErr(c,h);
   var p=$('s-cbody').querySelector('.scr[data-i="'+map[er.index]+'"] .serr');if(p){p.innerHTML=h;p.hidden=false}});
   cerr(B('Some values were refused. Go back, fix them and review again.','มีบางค่าไม่ผ่าน กลับไปแก้แล้วตรวจอีกครั้ง'))}
  else cerr(esc(j.error||'Refused'));checkConf();return}
 if(r.s===409){$('s-cdlg').close();await load();msg(B('"'+(FILES[(j.stale||'').split(':')[0]]||j.stale)+'" changed on disk while you were editing. The page shows the new values; your changes were not saved.','ไฟล์ "'+(FILES[(j.stale||'').split(':')[0]]||j.stale)+'" ถูกแก้ระหว่างที่คุณแก้ หน้านี้โหลดค่าใหม่แล้ว การเปลี่ยนของคุณยังไม่ได้บันทึก'));return}
 if(r.s===403){$('s-cdlg').close();st.unlocked=false;setLock(0);msg(B('The unlock ended or this page is out of date. Unlock again.','หมดเวลาปลดล็อก หรือหน้านี้เก่าไป · ปลดล็อกใหม่'));return}
 if(j.partial){cerr(B('Save failed (HTTP '+r.s+'). Some files may have changed: reload the page and check them.','บันทึกไม่สำเร็จ (HTTP '+r.s+') บางไฟล์อาจถูกแก้ไปแล้ว · โหลดหน้าใหม่แล้วตรวจอีกครั้ง')+(j.error?' '+esc(j.error):''));checkConf();return}
 cerr(B('Save failed (HTTP '+r.s+'). Nothing was written.','บันทึกไม่สำเร็จ (HTTP '+r.s+') ยังไม่ได้เขียนอะไร')+(j.error?' '+esc(j.error):''));checkConf()}
$('s-review').onclick=review;$('s-discard').onclick=revert;$('s-cback').onclick=()=>$('s-cdlg').close();$('s-csave').onclick=save;
$('s-cbody').addEventListener('input',checkConf);
var nav=document.querySelector('nav button[data-v="settings"]');if(nav)nav.addEventListener('click',()=>{if(!collect().length)load()});
load()})();
"#;

/// The manual tab: one panel at a time, a search that dims menu items, the choice kept in `uno-manual`.
pub(crate) const MANUAL_JS: &str = r##"
(function(){var M=document.getElementById('manual');if(!M)return;M._src=M.innerHTML;var cur=null,q='';
function hdr(){var h=document.querySelector('header');document.documentElement.style.setProperty('--hdr',(h?h.offsetHeight:0)+'px');return h?h.offsetHeight:0}
hdr();window.addEventListener('resize',hdr);
function toTop(){var y=M.getBoundingClientRect().top+window.scrollY-hdr()-8;if(window.scrollY>y)window.scrollTo(0,Math.max(0,y))}
function roots(){return M.querySelectorAll(':scope>.l-en,:scope>.l-th')}
function ids(){return [...new Set([...M.querySelectorAll('.man-p')].map(p=>p.dataset.panel))]}
function show(id,save){var all=ids();if(!all.includes(id))id=all[0];if(!id)return;cur=id;
 M.querySelectorAll('.man-p').forEach(p=>{p.hidden=p.dataset.panel!==id});
 M.querySelectorAll('.man-i').forEach(b=>{if(b.dataset.target===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 M.querySelectorAll('.man-sel').forEach(s=>{s.value=id});
 if(save!==false)put('manual',id)}
function filter(v){q=v||'';var t=q.trim().toLowerCase();
 M.querySelectorAll('.man-q').forEach(i=>{if(i.value!==q)i.value=q});
 roots().forEach(r=>r.querySelectorAll('.man-i').forEach(b=>{var p=r.querySelector('.man-p[data-panel="'+CSS.escape(b.dataset.target)+'"]');
  b.classList.toggle('dim',!!t&&!(b.textContent+' '+(p?p.textContent:'')).toLowerCase().includes(t))}))}
M.addEventListener('click',e=>{var b=e.target.closest('.man-i');if(b){show(b.dataset.target);toTop();return}
 var a=e.target.closest('a[href^="#"]');if(!a)return;var id=decodeURIComponent(a.getAttribute('href').slice(1));
 if(ids().includes(id)){e.preventDefault();show(id);toTop()}});
M.addEventListener('change',e=>{if(e.target.classList.contains('man-sel')){show(e.target.value);toTop()}});
M.addEventListener('input',e=>{if(e.target.classList.contains('man-q'))filter(e.target.value)});
window.unoManual={show:show,keep:()=>({id:cur,q:q}),restore:k=>{show(k&&k.id?k.id:S('manual',''),false);filter(k?k.q:'')}};
show(S('manual',''),false)})();
"##;

/// Live page only (`uno-report --serve`): pane updates over `/ws`; polling `/version` while the
/// socket is down, reconnecting after 1, 2, 4 … 30 s. Runs after `JS` and uses its functions.
pub(crate) const LIVE_JS: &str = r#"
(function(){var lf=document.getElementById('liveflag');lf.hidden=false;D.classList.add('live');
// test pictures: one dialog outside the panes, so a live update does not close it
var box=document.createElement('dialog');box.id='shotbox';box.setAttribute('aria-labelledby','shotname');
box.innerHTML='<header><span id="shotname"></span><button data-d="-1"><span class="l-en">Previous</span><span class="l-th">ก่อนหน้า</span></button><button data-d="1"><span class="l-en">Next</span><span class="l-th">ถัดไป</span></button><button data-d="0"><span class="l-en">Close</span><span class="l-th">ปิด</span></button></header><img alt=""><p hidden><span class="l-en">This picture cannot be opened. It may have been replaced by a newer test run.</span><span class="l-th">เปิดภาพนี้ไม่ได้ อาจถูกแทนที่ด้วยผลเทสรอบใหม่</span></p>';
document.body.appendChild(box);var shots={at:'',n:[],i:0,key:''},pic=box.querySelector('img'),lost=box.querySelector('p');
pic.onerror=()=>{pic.hidden=true;lost.hidden=false};pic.onload=()=>{pic.hidden=false;lost.hidden=true};
function showShot(d){shots.i=(shots.i+d+shots.n.length)%shots.n.length;var n=shots.n[shots.i];pic.alt=n;box.scrollTop=0;
 document.getElementById('shotname').textContent=(shots.i+1)+'/'+shots.n.length+' · '+shots.at+' · '+n;
 pic.src='/shot/'+shots.at.split('/').map(encodeURIComponent).join('/')+'/'+encodeURIComponent(n)}
document.addEventListener('click',e=>{var b=e.target.closest('.shot-live');if(!b)return;
 shots={at:b.dataset.shots,n:b.dataset.names.split(','),i:0};box.querySelectorAll('[data-d="-1"],[data-d="1"]').forEach(x=>x.hidden=shots.n.length<2);showShot(0);box.showModal()});
box.addEventListener('click',e=>{if(e.target===box){box.close();return}var b=e.target.closest('button');if(b)+b.dataset.d?showShot(+b.dataset.d):box.close()});
box.addEventListener('keydown',e=>{if(e.key==='ArrowRight')showShot(1);if(e.key==='ArrowLeft')showShot(-1)});
// the button may be a new node after an update: find it again by its task
box.addEventListener('close',()=>{pic.removeAttribute('src');var b=document.querySelector('.shot-live[data-shots="'+CSS.escape(shots.at)+'"]');if(b)b.focus()});
var st=document.createElement('style');st.textContent='#liveflag .l-poll{display:none}#liveflag.poll .l-on{display:none}#liveflag.poll .l-poll{display:inline}#liveflag.poll .ld{background:var(--c4);box-shadow:none}';document.head.appendChild(st);
var lp=document.createElement('span');lp.className='l-poll';lp.innerHTML='<span class="l-en">Polling</span><span class="l-th">ตรวจเป็นระยะ</span>';lf.appendChild(lp);
function setState(s){lf.classList.toggle('poll',s==='poll');lf.classList.toggle('off',s==='off');lf.dataset.state=s}
function put(el,h){var tm=el.id==='s-team'&&window.unoTeam,k=tm&&tm.keep(),mn=el.id==='manual'&&window.unoManual,mk=mn&&mn.keep();if(el.id==='manual'){if(el._src===h)return;el._src=h}el.innerHTML=h;if(tm)tm.restore(k);if(mn)mn.restore(mk)}
function flash(){lf.classList.add('flash');setTimeout(()=>lf.classList.remove('flash'),900)}
// open <details> are remembered by key, so a list that grew or shrank reopens the right ones
function keep(){return {cur:document.getElementById('psel').value,opened:[...document.querySelectorAll('details[data-k]')].filter(d=>d.open).map(d=>d.dataset.k)}}
function restore(k){bindDyn();setLang(D.dataset.lang);showP(k.cur,true);
 document.querySelectorAll('details[data-k]').forEach(d=>{if(k.opened.includes(d.dataset.k))d.open=true});ages()}
async function refresh(){var k=keep();
 var h=await (await fetch('/',{cache:'no-store'})).text();var doc=new DOMParser().parseFromString(h,'text/html');
 ['dash','stats','ofc-data','manual','s-team'].forEach(id=>{var n=doc.getElementById(id);if(n)put(document.getElementById(id),n.innerHTML)});
 var m=doc.querySelector('header .meta');if(m)document.querySelector('header .meta').innerHTML=m.innerHTML;
 restore(k);flash()}
var first=true;
// A socket's first message carries every pane. If the page holds a different set (projects
// changed while the socket was down, or between loading the page and connecting), rebuild it.
function sameSet(ids){var want=ids.filter(id=>id==='all'||/^p\d+$/.test(id)).sort().join();
 return want===[...document.querySelectorAll('.pview')].map(x=>x.id).sort().join()}
var fresh=false;
function apply(m){var full=fresh;fresh=false;if(m.reload){refresh();return}
 var ids=Object.keys(m.panes||{});
 if(ids.some(id=>!document.getElementById(id))||(full&&!sameSet(ids))){refresh();return}
 if(!ids.length)return;var k=keep();
 ids.forEach(id=>{var el=document.getElementById(id);if(el)put(el,m.panes[id])});
 if(m.meta!=null)document.querySelector('header .meta').innerHTML=m.meta;
 restore(k);if(!first)flash();window.unoSwaps=(window.unoSwaps||0)+1}
var sig=null,ws=null,backoff=1,poll=null,busy=false;
async function tick(){if(busy)return;busy=true;
 try{var v=await (await fetch('/version',{cache:'no-store'})).text();setState(ws&&ws.readyState===1?'live':'poll');
  if(sig!==null&&v!==sig)await refresh();sig=v}catch(e){setState('off')}busy=false}
function startPoll(){if(poll)return;tick();poll=setInterval(tick,(+S('live','3'))*1000)}
function stopPoll(){if(poll){clearInterval(poll);poll=null}}
window.unoLiveArm=function(){if(poll){stopPoll();startPoll()}};
function retry(){setTimeout(connect,backoff*1000);backoff=Math.min(backoff*2,30)}
function connect(){try{ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws')}catch(e){ws=null;startPoll();retry();return}
 ws.onopen=function(){backoff=1;fresh=true;stopPoll();setState('live')};
 ws.onmessage=function(e){try{var m=JSON.parse(e.data);apply(m);first=false;sig=m.sig}catch(x){}};
 ws.onclose=function(){ws=null;if(lf.dataset.state!=='off')setState('poll');startPoll();retry()}}
setState('poll');connect()})();
"#;
