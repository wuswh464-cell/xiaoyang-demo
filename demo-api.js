// Static demonstration adapter. Only the public rules JSON is fetched over HTTP.
// No user File is inspected, transmitted, or persisted.
const originalFetch=window.fetch.bind(window);
const base=new URL('.',location.href);
const loadRules=()=>originalFetch(new URL('source/规则库/V1.1.1/原子规则.json',base)).then(r=>{if(!r.ok)throw Error('规则库加载失败');return r.json()}).then(d=>d.rules);
const reply=(x,status=200)=>Promise.resolve(new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json;charset=utf-8'}}));
const fields=['page.widthMm','page.heightMm','page.marginTopMm','page.marginBottomMm'];
const demoValues=[210,297,30,25], names=['页宽','页高','上边距','下边距'];
const clauses=names.map((n,i)=>({line:i+1,text:'合成标准：'+n+'为 '+demoValues[i]+' 毫米。'}));
const rows=r=>r.map(x=>({id:x.id,criterion:x.criterion,scope:x.applies,level:x.level,source:x.source,basis:x.excerpt,status:'待核'}));
window.fetch=async (path,options={})=>{
 const url=String(path);
 if(url==='/health')return reply({version:'V2.0 候选版 · 公开演示',service:'synthetic-demo'});
 if(url==='/api/standards/bundled')return reply({school:'广西民族师范学院',college:'艺术学院',major:'产品设计',cohort:'2027届',ruleCount:742});
 if(url==='/rules')return reply(rows(await loadRules()));
 if(url==='/api/standards/inspect')return reply({sha256:'synthetic-standard',name:'合成标准.docx',candidateClauses:clauses,cached:false});
 if(url==='/api/audits/custom'){
   try{
    const encoded=options.headers['X-Rule-Package'];const pack=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))));
    const result=[];const values1=[210,297,30,25], values2=[210,297,35,25];
    for(const rule of pack.rules){const idx=fields.indexOf(rule.property);if(idx<0||rule.source.sha256!=='synthetic-standard'||clauses[idx].line!==rule.source.line||rule.expected!==demoValues[idx])return reply({error:'请核对合成标准原文与已确认属性及数值。'},422);
     [values1[idx],values2[idx]].forEach((actual,i)=>result.push({ruleId:rule.id,section:i+1,property:rule.property,actualMm:actual,expectedMm:rule.expected,status:Math.abs(actual-rule.expected)<=.2?'PASS':'FAIL',source:rule.source}));
    }
    return reply({kind:'custom-page-audit',scope:'公开演示：两个合成分节，仅演示四类页面属性，非真实文档审核。',packageHash:'synthetic-rule-package',inputHash:'synthetic-sample',findings:result});
   }catch(error){return reply({error:'公开演示规则包无效'},422)}
 }
 if(url==='/audit'){
   const items=rows(await loadRules());return reply({version:'2.0 静态演示',rule_hash:'public-synthetic',inputs:{'.docx':'synthetic','.pdf':''},counts:{'待核':742},alerts:[{title:'公开演示不运行真实Word审核',where:'合成示例',why:'可阅读742条真实规则并参看人工复核流程。当前只模拟报告界面，未核验项均标为待核。请用官方标准入口体验合成分节比较。'}],items,options:[],footers:[],toc:[],styles:{},groups:{},notes:{}});
 }
 return reply({error:'公开静态演示不处理真实文件或调用本地Word。'},422);
};
// Reject any real file picker or drop; simulated file buttons are explicitly handled by public-app.js.
document.addEventListener('click',e=>{if(e.target?.tagName==='INPUT'&&e.target.type==='file')e.preventDefault()},true);
