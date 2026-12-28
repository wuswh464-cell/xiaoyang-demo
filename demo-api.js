// Browser-only DOCX page audit and synthetic example adapter.
// The only network fetch loads the published rules JSON; selected documents stay in memory.
const originalFetch=window.fetch.bind(window);
const base=new URL('.',location.href);
const loadRules=()=>originalFetch(new URL('source/规则库/V1.1.1/原子规则.json',base)).then(r=>{if(!r.ok)throw Error('规则库加载失败');return r.json()}).then(d=>d.rules);
const reply=(x,status=200)=>Promise.resolve(new Response(JSON.stringify(x),{status,headers:{'Content-Type':'application/json;charset=utf-8'}}));
const fields=['page.widthMm','page.heightMm','page.marginTopMm','page.marginBottomMm'];
const demoValues=[210,297,30,25], names=['页宽','页高','上边距','下边距'];
const clauses=names.map((n,i)=>({line:i+1,text:'合成标准：'+n+'为 '+demoValues[i]+' 毫米。',property:fields[i],number:demoValues[i]}));
const rows=r=>r.map(x=>({id:x.id,criterion:x.criterion,scope:x.applies,level:x.level,source:x.source,basis:x.excerpt,status:'待核'}));
const sourceMap=new Map([['synthetic-standard',clauses]]);
const ns="http://schemas.openxmlformats.org/wordprocessingml/2006/main";
async function docxXML(file) {
 if(!file||file.size<20||file.size>50*1024*1024)throw Error('请选择50MB以内的有效DOCX文件。');
 const bytes=new Uint8Array(await file.arrayBuffer()), d=new DataView(bytes.buffer);
 let e=-1;for(let i=bytes.length-22;i>=Math.max(0,bytes.length-65557);i--){if(d.getUint32(i,true)===0x06054b50){e=i;break}}
 if(e<0)throw Error('未识别为DOCX格式。');
 let offset=d.getUint32(e+16,true),count=d.getUint16(e+10,true);
 if(count>5000)throw Error('文档部件过多。');
 for(let j=0;j<count;j++){
  if(offset+46>bytes.length||d.getUint32(offset,true)!==0x02014b50)throw Error('ZIP目录异常。');
  const method=d.getUint16(offset+10,true),compressed=d.getUint32(offset+20,true),uncompressed=d.getUint32(offset+24,true),n=d.getUint16(offset+28,true),extra=d.getUint16(offset+30,true),comment=d.getUint16(offset+32,true),local=d.getUint32(offset+42,true);
  const name=new TextDecoder().decode(bytes.slice(offset+46,offset+46+n));
  if(name==='word/document.xml'){
   if(uncompressed>20*1024*1024||local+30>bytes.length||d.getUint32(local,true)!==0x04034b50)throw Error('文档结构异常或过大。');
   const start=local+30+d.getUint16(local+26,true)+d.getUint16(local+28,true);
   if(start+compressed>bytes.length)throw Error('文档结构异常。');
   let data;
   if(method===0)data=bytes.slice(start,start+compressed);
   else if(method===8){
    const rdr=new Blob([bytes.slice(start,start+compressed)]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();let total=0,chunks=[];
    try{for(;;){const {done,value}=await rdr.read();if(done)break;total+=value.byteLength;if(total>20*1024*1024)throw Error('文档解压过大。');chunks.push(value)}}finally{await rdr.cancel().catch(()=>{})}
    data=new Uint8Array(await new Blob(chunks).arrayBuffer());
   }else throw Error('不支持的压缩方式。');
   const xml=new TextDecoder().decode(data);if(/<!DOCTYPE|<!ENTITY/i.test(xml))throw Error('不处理不安全XML声明。');
   const doc=new DOMParser().parseFromString(xml,'application/xml');if(doc.querySelector('parsererror'))throw Error('无法解析Word结构。');return doc;
  }
  offset+=46+n+extra+comment;
 }
 throw Error('找不到Word文档正文。');
}
function getSections(doc){
 const nodes=Array.from(doc.getElementsByTagNameNS(ns,'sectPr'));
 if(!nodes.length) return [[null,null,null,null]];
 return nodes.map(s=>{
  const size=s.getElementsByTagNameNS(ns,'pgSz')[0],margin=s.getElementsByTagNameNS(ns,'pgMar')[0];
  const mm=(el,k)=>{const a=el?.getAttributeNS(ns,k);if(a===null||a===undefined||a==='')return null;const n=Number(a);return Number.isFinite(n)?Math.round(n*25.4/1440*100)/100:null};
  return [mm(size,'w'),mm(size,'h'),mm(margin,'top'),mm(margin,'bottom')];
 })
}
async function isSample(file){return file?.size===14 && await file.text()==='SYNTHETIC ONLY'}
async function detectStandards(file){
 const doc=await docxXML(file);
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer()))).map(x=>x.toString(16).padStart(2,'0')).join('');
 const ps=Array.from(doc.getElementsByTagNameNS(ns,'p')).map(p=>Array.from(p.getElementsByTagNameNS(ns,'t')).map(t=>t.textContent).join(''));
 const rules=[];const pattern=[/(?:页[面]?宽|纸[张]?宽(?:度)?)/,/(?:页[面]?高|纸[张]?高(?:度)?)/,/上边距/,/下边距/];
 ps.forEach((t,i)=>{for(let k=0;k<4;k++){const re=new RegExp(pattern[k].source+'[^；。;，,\\d]{0,24}(\\d+(?:\\.\\d+)?)\\s*(毫米|mm|厘米|cm)','i');const m=t.match(re);if(m)rules.push({line:i+1,text:t.slice(0,500),property:fields[k],number:Number(m[1])*(/厘米|cm/i.test(m[2])?10:1)})}});
 sourceMap.set(hash,rules);
 return {sha256:hash,name:file.name,candidateClauses:rules,cached:false};
}
window.fetch=async(path,options={})=>{
 const url=String(path);
 if(url==='/health')return reply({version:'V2.0 在线版',service:'browser-local-page-audit'});
 if(url==='/api/standards/bundled')return reply({school:'广西民族师范学院',college:'艺术学院',major:'产品设计',cohort:'2027届',ruleCount:742});
 if(url==='/rules')return reply(rows(await loadRules()));
 if(url==='/api/standards/inspect'){
  try{if(await isSample(options.body))return reply({sha256:'synthetic-standard',name:'自定义规则示例.docx',candidateClauses:clauses,cached:false});
    if(!/\.docx$/i.test(options.body?.name||''))return reply({error:'在线版支持DOCX规范解析。PDF请使用本地版。'},422)
    const record=await detectStandards(options.body);
    if(!record.candidateClauses.length)return reply({error:'已读取规范，但未发现明确的页宽、页高、上边距或下边距数值。请使用内置标准或本地完整程序。'},422)
    return reply(record);
   }catch(e){return reply({error:e.message},422)}
 }
 if(url==='/api/audits/custom'){
   try{
    const encoded=options.headers['X-Rule-Package'];const pack=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))));
    const sample=await isSample(options.body),sections=sample?[[210,297,30,25],[210,297,35,25]]:getSections(await docxXML(options.body));
    const result=[];
    for(const rule of pack.rules){const idx=fields.indexOf(rule.property),allowed=(sourceMap.get(rule.source.sha256)||[]).find(c=>c.line===rule.source.line&&c.text===rule.source.text&&c.property===rule.property&&Math.abs(c.number-rule.expected)<.001);if(idx<0||!allowed)return reply({error:'请核对标准原文与确认的属性及数值。'},422);
     sections.forEach((section,i)=>{let actual=section[idx];result.push({ruleId:rule.id,section:i+1,property:rule.property,actualMm:actual,expectedMm:rule.expected,status:actual===null?'REVIEW':Math.abs(actual-rule.expected)<=.2?'PASS':'FAIL',source:rule.source})});
    }
    return reply({kind:'custom-page-audit',scope:(sample?'合成示例':'本机浏览器检测')+'：仅核验四类页面属性，不能据此确认整篇论文合规。',packageHash:'browser-session-rules',inputHash:sample?'synthetic-input':'local-input',findings:result});
   }catch(e){return reply({error:e.message},422)}
 }
 if(url==='/audit'){
   try{
    const sample=await isSample(options.body),sections=sample?[[210,297,30,25],[210,297,35,25]]:getSections(await docxXML(options.body));
    const items=rows(await loadRules()),alerts=[],counts={'通过':0,'不通过':0,'待核':0,'不适用':0};
    for(const row of items){
     const fn={'F02-03':s=>s[0]===null||s[1]===null?null:Math.abs(s[0]-210)<=.2&&Math.abs(s[1]-297)<=.2,'F03-01':s=>s[2]===null?null:Math.abs(s[2]-25)<=.2,'F03-02':s=>s[3]===null?null:Math.abs(s[3]-25)<=.2}[row.id];
     if(fn){const tests=sections.map(fn);row.status=tests.includes(false)?'不通过':tests.includes(null)?'待核':'通过';row.evidence={sections,scope:'在线本机页面属性检测'};if(row.status==='不通过')alerts.push({title:row.criterion,where:'分节页面设置',why:'至少一个分节的页面值与要求不符。'})}
     counts[row.status]=(counts[row.status]||0)+1;
    }
    alerts.push({title:'部分页面参数检测',where:sample?'合成示例':'本机浏览器',why:'在线版仅检测A4纸张和上下边距三条规则；其余条目待核。完整Word/PDF审核及修订需本地版。'});
    return reply({version:'2.0 在线版',rule_hash:'browser-legacy-742',inputs:{'.docx':sample?'synthetic':'local-session','.pdf':''},counts,alerts,items,options:[],footers:[],toc:[],styles:{},groups:{},notes:{}});
   }catch(e){return reply({error:e.message},422)}
 }
 return reply({error:'此项需通过完整本地Word/PDF服务处理。'},422);
};
